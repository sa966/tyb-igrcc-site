#!/usr/bin/env python3
"""
Mark annual subscriptions as paid from a club payment list.

Input: a JSON file ({"entries": [{"name", "amount", "years", ...}]}) parsed
from the club's "Payment of <year> Annual subscription" list. For each entry
the script matches an existing account by name and, per covered year, sets the
year's membership row(s) to status 'paid', inserting the year's row when the
member has none. It NEVER creates accounts: unmatched and ambiguous names are
only reported.

Default mode is dry-run. Use --apply to write. A JSON report (actions taken,
before-state of every touched row, unmatched/ambiguous names) is always
written next to the input file.

Run inside the API container (docker exec, ENV=prod) or anywhere the DB_*
decouple config resolves.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import re
import unicodedata
from collections import defaultdict
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional

import asyncpg
from decouple import UndefinedValueError, config

FINAL_STATUS = "paid"
# Rows in these states are left alone (cancelled) or already correct (paid).
SKIP_UPDATE_STATUSES = {"paid", "cancelled"}


def database_dsn() -> str:
    try:
        return config("DATABASE_URL")
    except UndefinedValueError:
        password = config("DB_PASSWORD")
        password_part = f":{password}" if password else ""
        return (
            f"postgresql://{config('DB_USER')}{password_part}"
            f"@{config('DB_HOST')}:{config('DB_PORT')}/{config('DB_NAME')}"
        )


ALIASES = {
    "mohd": "mohammed",
    "muhammed": "mohammed",
    "mohammad": "mohammed",
    "muhammad": "mohammed",
}
HONORIFICS = {
    "chief", "alhaji", "alhaja", "otumba", "justice", "sheikh", "shiekh",
    "dr", "engr", "barr", "hon", "rev", "pastor", "elder", "sir", "lady",
    "prof", "gen", "col", "capt", "amb",
}
SUFFIXES = {"ii", "iii", "jr", "jnr", "snr", "sr"}


def letters(token: str) -> str:
    token = unicodedata.normalize("NFKD", token)
    return re.sub(r"[^a-z]", "", token.lower())


def canon(token: str) -> str:
    return ALIASES.get(token, token)


def levenshtein(a: str, b: str, cap: int = 2) -> int:
    if abs(len(a) - len(b)) > cap:
        return cap + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1,
                           prev[j - 1] + (ca != cb)))
        if min(cur) > cap:
            return cap + 1
        prev = cur
    return prev[-1]


def fuzzy_eq(a: str, b: str, relaxed: bool = False) -> bool:
    a, b = canon(a), canon(b)
    if a == b:
        return True
    if min(len(a), len(b)) < (4 if relaxed else 5):
        return False
    allowed = 2 if max(len(a), len(b)) >= 8 and not relaxed else 1
    return levenshtein(a, b, allowed) <= allowed


def words_fit(
    words: list[str], tokens: list[str], fuzzy: bool, relaxed: bool = False
) -> Optional[list[str]]:
    """Assign every word to a distinct account token (exact, then fuzzy).
    Returns the leftover tokens, or None if any word has no home."""
    pool = list(tokens)
    for word in sorted(words, key=len, reverse=True):
        hit = next((i for i, t in enumerate(pool) if canon(t) == canon(word)), None)
        if hit is None and fuzzy:
            hit = next(
                (i for i, t in enumerate(pool) if fuzzy_eq(t, word, relaxed)),
                None,
            )
        if hit is None:
            return None
        pool.pop(hit)
    return pool


def name_tokens(name: str) -> list[str]:
    return [t for t in (letters(p) for p in re.split(r"[\s\-]+", name)) if t]


def split_entry_name(raw: str) -> tuple[list[str], list[str]]:
    """Words vs initials. A part is an initial when it is 1 letter, or 2-3
    letters written in ALL CAPS in the source list (AM, DI, USA, TOB...).
    Suffixes like II / Jr are dropped."""
    words, initials = [], []
    for part in re.split(r"[\s\-]+", raw):
        clean = letters(part)
        if not clean or clean in SUFFIXES:
            continue
        stripped = re.sub(r"[^A-Za-z]", "", part)
        if len(clean) == 1 or (len(clean) <= 3 and stripped.isupper()):
            initials.append(clean)
        else:
            words.append(clean)
    return words, initials


def initials_fit(initial_groups: list[str], free_tokens: list[str]) -> bool:
    """Every initial letter must be the first letter of some unused token."""
    pool = list(free_tokens)
    for group in initial_groups:
        for ch in group:
            for i, tok in enumerate(pool):
                if tok.startswith(ch):
                    pool.pop(i)
                    break
            else:
                return False
    return True


class Matcher:
    def __init__(self, accounts: list[dict[str, Any]]):
        self.accounts = []
        for acc in accounts:
            toks = name_tokens(
                " ".join(
                    str(acc.get(k) or "")
                    for k in ("first_name", "middle_name", "last_name")
                )
            )
            if toks:
                self.accounts.append({**acc, "tokens": toks})

    def _tiers(self, words: list[str], initials: list[str]):
        entry_all = sorted(canon(t) for t in words + initials)

        # Tier 1: exact token multiset (initials treated as words too,
        # so "Ali Peters" or even "USA Sadiq" can match verbatim records).
        exact = [
            a
            for a in self.accounts
            if sorted(canon(t) for t in a["tokens"]) == entry_all
        ]
        if exact:
            return "exact", exact

        if not words:
            return "none", []

        # Tier 2: every entry word maps onto a distinct account token
        # (exact), initials fit the leftover tokens; or the account's full
        # name is contained in the entry.
        # Tier 3: the same with typo tolerance (edit distance 1-2).
        loose = []
        for tier, fuzzy in (("subset", False), ("fuzzy", True)):
            full = []
            for a in self.accounts:
                if len(words) >= 2 or initials:
                    left = words_fit(words, a["tokens"], fuzzy)
                    if left is not None and (
                        not initials or initials_fit(initials, left)
                    ):
                        full.append(a)
                        continue
                if (
                    not fuzzy
                    and len({canon(t) for t in a["tokens"]}) >= 2
                    and {canon(t) for t in a["tokens"]}
                    <= {canon(w) for w in words}
                ):
                    # The account's whole (distinct) name is inside the
                    # entry, but an entry word or initial went unconsumed
                    # (a middle name the record lacks). Weaker: a full match
                    # in any tier wins over these.
                    loose.append(a)
            if full:
                return tier, full
        if loose:
            return "subset-loose", loose

        # Tier 4: three or more words, one of them unknown to the account
        # (a middle name the club wrote but the record lacks, or vice versa).
        if len(words) >= 3:
            found = []
            for a in self.accounts:
                for drop in range(len(words)):
                    rest = words[:drop] + words[drop + 1:]
                    left = words_fit(rest, a["tokens"], True)
                    if left is not None and (
                        not initials or initials_fit(initials, left)
                    ):
                        found.append(a)
                        break
            if found:
                return "partial", found

        return "none", []

    def match(self, raw_name: str) -> tuple[str, list[dict[str, Any]]]:
        words, initials = split_entry_name(raw_name)
        tier, found = self._tiers(words, initials)
        if not found and words:
            # Fallback: drop a leading honorific (Chief, Shiekh, Otumba...).
            if words[0] in HONORIFICS and (len(words) >= 2 or initials):
                tier2, found2 = self._tiers(words[1:], initials)
                if found2:
                    tier, found = f"{tier2}-sans-title", found2
        if len(found) > 1:
            tier, found = self._tie_break(raw_name, words, initials, tier, found)
        return tier, found

    @staticmethod
    def _tie_break(raw_name, words, initials, tier, found):
        # Prefer the account whose name is letter-for-letter the entry
        # ("JK Gadzama" over "Joe-Kyari Gadzama" when "J K Gadzama" exists).
        target = letters(raw_name)
        verbatim = [a for a in found if "".join(a["tokens"]) == target]
        if len(verbatim) == 1:
            return f"{tier}-verbatim", verbatim
        # Initials abbreviate given names in order: prefer accounts whose
        # leading tokens start with the initial letters ("N Ashinze" means
        # Nicholas Ashinze, not Rebecca Nwakego Ashinze).
        if initials:
            flat = "".join(initials)
            ordered = [
                a
                for a in found
                if len(a["tokens"]) >= len(flat)
                and all(
                    a["tokens"][i].startswith(ch) for i, ch in enumerate(flat)
                )
            ]
            if len(ordered) == 1:
                return f"{tier}-initials-order", ordered
        # Prefer the candidate whose name covers every entry word even at
        # a slightly relaxed edit distance ("Adams Wakili El" is Adam
        # Wakili El-Yakub, not Yakubu Wakili El-Yakub).
        close = [
            a
            for a in found
            if (left := words_fit(words, a["tokens"], True, relaxed=True))
            is not None
            and (not initials or initials_fit(initials, left))
        ]
        if len(close) == 1:
            return f"{tier}-close", close
        return tier, found


async def load_accounts(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """
        SELECT id, first_name, middle_name, last_name, tybid
        FROM accounts
        WHERE tybid IS NOT NULL
        """
    )
    return [dict(r) for r in rows]


async def year_rows(
    conn: asyncpg.Connection, account_id: Any, year: int
) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """
        SELECT id, status, start_date, end_date, membership_plan_id
        FROM account_memberships
        WHERE account_id = $1 AND EXTRACT(YEAR FROM start_date)::int = $2
        """,
        account_id,
        year,
    )
    return [dict(r) for r in rows]


async def latest_plan_id(conn: asyncpg.Connection, account_id: Any) -> Optional[Any]:
    return await conn.fetchval(
        """
        SELECT membership_plan_id FROM account_memberships
        WHERE account_id = $1 AND membership_plan_id IS NOT NULL
        ORDER BY start_date DESC LIMIT 1
        """,
        account_id,
    )


def jsonable(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    return str(value) if value is not None and not isinstance(
        value, (str, int, float, bool)
    ) else value


async def run(list_path: Path, apply: bool) -> None:
    data = json.loads(list_path.read_text())
    entries = data["entries"]

    conn = await asyncpg.connect(dsn=database_dsn())
    await conn.execute("SET timezone = 'UTC'")
    try:
        accounts = await load_accounts(conn)
        matcher = Matcher(accounts)

        matched: dict[Any, dict[str, Any]] = {}
        unmatched, ambiguous_raw = [], []

        def take(acc: dict[str, Any], entry: dict[str, Any], tier: str) -> None:
            slot = matched.setdefault(
                acc["id"],
                {"account": acc, "entries": [], "years": set()},
            )
            slot["entries"].append({**entry, "match_tier": tier})
            slot["years"].update(entry["years"])

        for entry in entries:
            tier, candidates = matcher.match(entry["name"])
            if len(candidates) == 1:
                take(candidates[0], entry, tier)
            elif len(candidates) > 1:
                ambiguous_raw.append((entry, tier, candidates))
            else:
                unmatched.append(entry)

        # Exclusion pass: an account already claimed by another entry can't
        # be the answer to an ambiguous one. "Eghonghon Akpomon Daniel"
        # claims the Eghonghon account, which leaves "Daniel Akpomon" with
        # exactly one candidate. Iterate until stable.
        changed = True
        while changed:
            changed = False
            still = []
            for entry, tier, candidates in ambiguous_raw:
                free = [a for a in candidates if a["id"] not in matched]
                if len(free) == 1:
                    take(free[0], entry, f"{tier}-by-exclusion")
                    changed = True
                elif not free:
                    # every candidate is taken; fold into the best? No -
                    # report it, a human should look.
                    still.append((entry, tier, candidates))
                else:
                    still.append((entry, tier, free))
            ambiguous_raw = still

        # When N entries tie over the same N accounts with the same years
        # (e.g. the list has both "Musa Usman" and "Usman Musa" and both
        # accounts exist), the assignment doesn't matter: pair them off.
        groups: dict[Any, list] = defaultdict(list)
        for entry, tier, candidates in ambiguous_raw:
            key = frozenset(str(a["id"]) for a in candidates)
            groups[key].append((entry, tier, candidates))
        ambiguous = []
        for group in groups.values():
            candidates = group[0][2]
            years = {tuple(sorted(e["years"])) for e, _, _ in group}
            if len(group) == len(candidates) and len(years) == 1:
                for (entry, tier, _), acc in zip(group, candidates):
                    take(acc, entry, f"{tier}-paired")
                continue
            for entry, tier, candidates in group:
                ambiguous.append(
                    {
                        "entry": entry,
                        "tier": tier,
                        "candidates": [
                            {
                                "id": str(a["id"]),
                                "name": " ".join(
                                    filter(
                                        None,
                                        [
                                            a.get("first_name"),
                                            a.get("middle_name"),
                                            a.get("last_name"),
                                        ],
                                    )
                                ),
                                "tybid": a.get("tybid"),
                            }
                            for a in candidates
                        ],
                    }
                )

        actions, skipped = [], []
        async with conn.transaction():
            for slot in matched.values():
                acc = slot["account"]
                for year in sorted(slot["years"]):
                    rows = await year_rows(conn, acc["id"], year)
                    live = [
                        r
                        for r in rows
                        if (r["status"] or "").lower() != "cancelled"
                    ]
                    if live:
                        for row in live:
                            status = (row["status"] or "").lower()
                            if status in SKIP_UPDATE_STATUSES:
                                actions.append(
                                    {
                                        "action": "noop",
                                        "account_id": str(acc["id"]),
                                        "tybid": acc["tybid"],
                                        "year": year,
                                        "row_id": str(row["id"]),
                                        "status": row["status"],
                                    }
                                )
                                continue
                            actions.append(
                                {
                                    "action": "update",
                                    "account_id": str(acc["id"]),
                                    "tybid": acc["tybid"],
                                    "year": year,
                                    "row_id": str(row["id"]),
                                    "before": {
                                        k: jsonable(v) for k, v in row.items()
                                    },
                                    "after_status": FINAL_STATUS,
                                }
                            )
                            if apply:
                                await conn.execute(
                                    """
                                    UPDATE account_memberships
                                    SET status = $2,
                                        updated_at = CURRENT_TIMESTAMP
                                    WHERE id = $1
                                    """,
                                    row["id"],
                                    FINAL_STATUS,
                                )
                    else:
                        plan_id = await latest_plan_id(conn, acc["id"])
                        if plan_id is None:
                            skipped.append(
                                {
                                    "reason": "no plan on account",
                                    "account_id": str(acc["id"]),
                                    "tybid": acc["tybid"],
                                    "year": year,
                                    "entries": [
                                        e["raw"] for e in slot["entries"]
                                    ],
                                }
                            )
                            continue
                        actions.append(
                            {
                                "action": "insert",
                                "account_id": str(acc["id"]),
                                "tybid": acc["tybid"],
                                "year": year,
                                "plan_id": str(plan_id),
                                "status": FINAL_STATUS,
                            }
                        )
                        if apply:
                            await conn.execute(
                                """
                                INSERT INTO account_memberships
                                    (account_id, membership_plan_id,
                                     membership_number, status,
                                     start_date, end_date)
                                VALUES ($1, $2, '', $3, $4, $5)
                                ON CONFLICT DO NOTHING
                                """,
                                acc["id"],
                                plan_id,
                                FINAL_STATUS,
                                date(year, 1, 1),
                                date(year, 12, 31),
                            )
    finally:
        await conn.close()

    counts = defaultdict(int)
    for a in actions:
        counts[a["action"]] += 1
    report = {
        "mode": "apply" if apply else "dry-run",
        "ran_at": datetime.now(timezone.utc).isoformat(),
        "list_file": str(list_path),
        "entries_in_list": len(entries),
        "accounts_matched": len(matched),
        "action_counts": dict(counts),
        "matches": [
            {
                "account": " ".join(
                    filter(
                        None,
                        [
                            slot["account"].get("first_name"),
                            slot["account"].get("middle_name"),
                            slot["account"].get("last_name"),
                        ],
                    )
                ),
                "tybid": slot["account"].get("tybid"),
                "years": sorted(slot["years"]),
                "entries": [
                    {"raw": e["raw"], "tier": e["match_tier"]}
                    for e in slot["entries"]
                ],
            }
            for slot in matched.values()
        ],
        "actions": actions,
        "skipped": skipped,
        "ambiguous": ambiguous,
        "unmatched": [e["raw"] for e in unmatched],
    }
    suffix = "apply" if apply else "dry-run"
    out = list_path.with_name(
        f"{list_path.stem}.report-{suffix}.json"
    )
    out.write_text(json.dumps(report, indent=2))

    print(f"mode: {report['mode']}")
    print(f"entries in list: {len(entries)}")
    print(f"accounts matched: {len(matched)}")
    print(f"actions: {dict(counts)}")
    print(f"skipped (no plan): {len(skipped)}")
    print(f"ambiguous names: {len(ambiguous)}")
    print(f"unmatched names: {len(unmatched)}")
    print(f"report: {out}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("list_file", help="parsed payment list JSON")
    parser.add_argument(
        "--apply", action="store_true", help="write changes (default: dry-run)"
    )
    args = parser.parse_args()
    asyncio.run(run(Path(args.list_file), args.apply))


if __name__ == "__main__":
    main()
