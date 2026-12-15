#!/usr/bin/env python3
"""
Targeted staging-to-prod migration for one tournament.

Default mode is dry-run. Use --apply to write production data.
The script preserves tournament/round/team/score IDs where possible and maps
accounts deterministically by previous migration map, email, phone, then exact
normalized full name. Ambiguous name matches block apply.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any

import asyncpg


def load_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        env[key.strip()] = value.strip().strip('"').strip("'")
    return env


def database_dsn(env: dict[str, str], host: str = "127.0.0.1") -> str:
    user = env.get("POSTGRES_USER") or env.get("DB_USER")
    password = env.get("POSTGRES_PASSWORD") or env.get("DB_PASSWORD")
    db_name = env.get("POSTGRES_DB") or env.get("DB_NAME")
    port = env.get("POSTGRES_PORT") or env.get("DB_PORT")
    password_part = f":{password}" if password else ""
    return f"postgresql://{user}{password_part}@{host}:{port}/{db_name}"


async def connect(dsn: str) -> asyncpg.Connection:
    conn = await asyncpg.connect(dsn=dsn)
    await conn.execute("SET timezone = 'UTC'")
    for typ in ("json", "jsonb"):
        await conn.set_type_codec(
            typ,
            schema="pg_catalog",
            encoder=json.dumps,
            decoder=json.loads,
            format="text",
        )
    return conn


def qident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "").strip()).lower()


def full_name(row: dict[str, Any]) -> str:
    return " ".join(
        part
        for part in [
            str(row.get("first_name") or "").strip(),
            str(row.get("middle_name") or "").strip(),
            str(row.get("last_name") or "").strip(),
        ]
        if part
    )


def normalize_phone(value: Any) -> str:
    digits = re.sub(r"\D+", "", str(value or ""))
    if digits.startswith("234") and len(digits) == 13:
        return "0" + digits[3:]
    return digits


def csv_value(value: Any) -> Any:
    if isinstance(value, (datetime, Decimal)):
        return str(value)
    if isinstance(value, dict):
        return json.dumps(value, sort_keys=True)
    return value


class TournamentMigrator:
    def __init__(
        self,
        staging: asyncpg.Connection,
        prod: asyncpg.Connection,
        *,
        tournament_name: str,
        out_dir: Path,
        apply: bool,
        account_overrides: dict[str, str] | None = None,
    ):
        self.staging = staging
        self.prod = prod
        self.tournament_name = tournament_name
        self.out_dir = out_dir
        self.apply = apply
        self.account_overrides = account_overrides or {}
        self.counts: Counter[str] = Counter()
        self.account_map: dict[str, str] = {}
        self.account_decisions: list[dict[str, Any]] = []
        self.handicap_decisions: list[dict[str, Any]] = []
        self.table_counts: list[dict[str, Any]] = []
        self.tournament_id: str = ""
        self.prod_tournament_id: str = ""
        self.team_map: dict[str, str] = {}
        self.round_map: dict[str, str] = {}
        self.registration_map: dict[str, str] = {}
        self.reference_map: dict[tuple[str, str], str] = {}

    async def columns(self, conn: asyncpg.Connection, table: str) -> list[str]:
        rows = await conn.fetch(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = $1
            ORDER BY ordinal_position
            """,
            table,
        )
        return [row["column_name"] for row in rows]

    async def exists_by_id(self, table: str, row_id: Any) -> bool:
        return bool(
            await self.prod.fetchval(
                f"SELECT EXISTS (SELECT 1 FROM {qident(table)} WHERE id = $1)",
                row_id,
            )
        )

    async def insert_row(
        self,
        table: str,
        row: dict[str, Any],
        *,
        overrides: dict[str, Any] | None = None,
        drop_cols: set[str] | None = None,
        preserve_id: bool = True,
    ) -> Any | None:
        data = dict(row)
        data.update(overrides or {})
        if not preserve_id:
            data.pop("id", None)
        for col in drop_cols or set():
            data.pop(col, None)

        prod_cols = set(await self.columns(self.prod, table))
        data = {key: value for key, value in data.items() if key in prod_cols}
        if not data:
            return None

        cols = list(data)
        placeholders = [f"${i}" for i in range(1, len(cols) + 1)]
        query = (
            f"INSERT INTO {qident(table)} ({', '.join(qident(c) for c in cols)}) "
            f"VALUES ({', '.join(placeholders)}) "
            "ON CONFLICT DO NOTHING RETURNING id"
        )
        if not self.apply:
            return data.get("id")
        return await self.prod.fetchval(query, *[data[col] for col in cols])

    async def update_row(self, table: str, row_id: Any, updates: dict[str, Any]) -> None:
        if not self.apply or not updates:
            return
        cols = list(updates)
        assignments = ", ".join(f"{qident(col)} = ${i + 2}" for i, col in enumerate(cols))
        await self.prod.execute(
            f"UPDATE {qident(table)} SET {assignments} WHERE id = $1",
            row_id,
            *[updates[col] for col in cols],
        )

    async def ensure_reference(
        self,
        table: str,
        ref_id: Any,
        *,
        unique_col: str | None = None,
        account_cols: tuple[str, ...] = ("created_by",),
    ) -> str | None:
        if not ref_id:
            return None
        key = (table, str(ref_id))
        if key in self.reference_map:
            return self.reference_map[key]
        if await self.exists_by_id(table, ref_id):
            self.reference_map[key] = str(ref_id)
            return str(ref_id)

        row = await self.staging.fetchrow(f"SELECT * FROM {qident(table)} WHERE id = $1", ref_id)
        if not row:
            self.counts[f"{table}.missing_reference"] += 1
            return None
        data = dict(row)

        if unique_col and data.get(unique_col):
            existing = await self.prod.fetchval(
                f"SELECT id FROM {qident(table)} WHERE {qident(unique_col)} = $1",
                data[unique_col],
            )
            if existing:
                self.reference_map[key] = str(existing)
                self.counts[f"{table}.map_existing"] += 1
                return str(existing)

        overrides = {}
        for col in account_cols:
            if data.get(col):
                overrides[col] = self.account_map.get(str(data[col]))
        inserted = await self.insert_row(table, data, overrides=overrides)
        if inserted:
            self.reference_map[key] = str(inserted)
            self.counts[f"{table}.insert"] += 1
            return str(inserted)
        self.counts[f"{table}.skip"] += 1
        return None

    async def load_tournament(self) -> dict[str, Any]:
        rows = await self.staging.fetch(
            """
            SELECT *
            FROM tournaments
            WHERE lower(name) = lower($1)
            ORDER BY created_at DESC
            """,
            self.tournament_name,
        )
        if not rows:
            raise RuntimeError(f"Staging tournament not found: {self.tournament_name}")
        if len(rows) > 1:
            raise RuntimeError(f"Multiple staging tournaments matched: {self.tournament_name}")
        tournament = dict(rows[0])
        self.tournament_id = str(tournament["id"])
        existing = await self.prod.fetchrow(
            """
            SELECT *
            FROM tournaments
            WHERE id = $1 OR lower(name) = lower($2) OR tournament_code = $3
            LIMIT 1
            """,
            tournament["id"],
            tournament["name"],
            tournament.get("tournament_code"),
        )
        self.prod_tournament_id = str(existing["id"]) if existing else self.tournament_id
        return tournament

    async def tournament_account_ids(self) -> set[str]:
        rows = await self.staging.fetch(
            """
            WITH tid AS (SELECT $1::uuid id),
            teams AS (
                SELECT id FROM tournament_teams WHERE tournament_id = (SELECT id FROM tid)
            ),
            tournament_round_ids AS (
                SELECT round_id FROM tournament_rounds WHERE tournament_id = (SELECT id FROM tid)
            ),
            ids AS (
                SELECT account_id FROM tournament_registrations WHERE tournament_id = (SELECT id FROM tid)
                UNION SELECT account_id FROM tournament_registration_roles WHERE tournament_id = (SELECT id FROM tid)
                UNION SELECT account_id FROM tournament_scorer_permissions WHERE tournament_id = (SELECT id FROM tid)
                UNION SELECT player_account_id FROM tournament_scorer_permissions WHERE tournament_id = (SELECT id FROM tid) AND player_account_id IS NOT NULL
                UNION SELECT account_id FROM tournament_team_members WHERE team_id IN (SELECT id FROM teams)
                UNION SELECT account_id FROM round_participants WHERE round_id IN (SELECT round_id FROM tournament_round_ids)
                UNION SELECT account_id FROM round_scores WHERE round_id IN (SELECT round_id FROM tournament_round_ids)
                UNION SELECT entered_by FROM round_scores WHERE round_id IN (SELECT round_id FROM tournament_round_ids)
                UNION SELECT actor_account_id FROM tournament_score_events WHERE tournament_id = (SELECT id FROM tid) AND actor_account_id IS NOT NULL
                UNION SELECT account_id FROM tournament_score_audit_logs WHERE tournament_id = (SELECT id FROM tid)
                UNION SELECT actor_account_id FROM tournament_score_audit_logs WHERE tournament_id = (SELECT id FROM tid) AND actor_account_id IS NOT NULL
                UNION SELECT created_by FROM tournaments WHERE id = (SELECT id FROM tid) AND created_by IS NOT NULL
                UNION SELECT r.created_by FROM rounds r JOIN tournament_rounds tr ON tr.round_id = r.id WHERE tr.tournament_id = (SELECT id FROM tid) AND r.created_by IS NOT NULL
            )
            SELECT DISTINCT account_id
            FROM ids
            WHERE account_id IS NOT NULL
            """,
            self.tournament_id,
        )
        return {str(row["account_id"]) for row in rows}

    async def map_accounts(self) -> None:
        account_ids = await self.tournament_account_ids()
        staging_rows = await self.staging.fetch(
            """
            SELECT a.*, g.id AS golfer_id, g.handicap, g.playing_hcp, g.club_id
            FROM accounts a
            LEFT JOIN golfers g ON g.account_id = a.id
            WHERE a.id = ANY($1::uuid[])
            ORDER BY a.first_name, a.last_name
            """,
            list(account_ids),
        )

        prod_accounts = [dict(row) for row in await self.prod.fetch("SELECT * FROM accounts")]
        by_email: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_phone: dict[str, list[dict[str, Any]]] = defaultdict(list)
        by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
        for account in prod_accounts:
            if account.get("email"):
                by_email[clean_text(account["email"])].append(account)
            phone = normalize_phone(account.get("phone_number"))
            if phone:
                by_phone[phone].append(account)
            name_key = clean_text(full_name(account))
            if name_key:
                by_name[name_key].append(account)

        existing_map_rows = await self.prod.fetch(
            "SELECT staging_account_id, prod_account_id, action FROM migration_account_map"
        )
        previous_map = {
            str(row["staging_account_id"]): str(row["prod_account_id"])
            for row in existing_map_rows
        }

        for row in staging_rows:
            account = dict(row)
            sid = str(account["id"])
            action = "create_new"
            reason = "no_prod_match"
            prod_id: str | None = None
            candidates: list[dict[str, Any]] = []

            if sid in self.account_overrides and await self.exists_by_id("accounts", self.account_overrides[sid]):
                prod_id = self.account_overrides[sid]
                action = "map_existing"
                reason = "explicit_override"
            elif sid in previous_map and await self.exists_by_id("accounts", previous_map[sid]):
                prod_id = previous_map[sid]
                action = "map_existing"
                reason = "previous_migration_account_map"
            elif account.get("email") and len(by_email[clean_text(account["email"])]) == 1:
                prod_id = str(by_email[clean_text(account["email"])][0]["id"])
                action = "map_existing"
                reason = "email_exact"
            elif account.get("email") and len(by_email[clean_text(account["email"])]) > 1:
                candidates = by_email[clean_text(account["email"])]
                action = "review"
                reason = "ambiguous_email"
            else:
                phone = normalize_phone(account.get("phone_number"))
                if phone and len(by_phone[phone]) == 1:
                    prod_id = str(by_phone[phone][0]["id"])
                    action = "map_existing"
                    reason = "phone_exact"
                elif phone and len(by_phone[phone]) > 1:
                    candidates = by_phone[phone]
                    action = "review"
                    reason = "ambiguous_phone"
                else:
                    name_key = clean_text(full_name(account))
                    if name_key and len(by_name[name_key]) == 1:
                        prod_id = str(by_name[name_key][0]["id"])
                        action = "map_existing"
                        reason = "full_name_exact"
                    elif name_key and len(by_name[name_key]) > 1:
                        candidates = by_name[name_key]
                        action = "review"
                        reason = "ambiguous_full_name"

            if action == "create_new":
                prod_id = sid
            if action == "review":
                prod_id = None

            if prod_id:
                self.account_map[sid] = prod_id

            self.account_decisions.append(
                {
                    "staging_account_id": sid,
                    "prod_account_id": prod_id or "",
                    "action": action,
                    "reason": reason,
                    "staging_name": full_name(account),
                    "email": account.get("email") or "",
                    "phone_number": account.get("phone_number") or "",
                    "account_type": account.get("account_type") or "",
                    "is_guest": account.get("is_guest"),
                    "handicap": account.get("handicap"),
                    "playing_hcp": account.get("playing_hcp"),
                    "candidate_prod_ids": ",".join(str(c["id"]) for c in candidates),
                    "candidate_names": " | ".join(full_name(c) for c in candidates),
                }
            )

        missing = account_ids - set(self.account_map)
        if missing:
            self.counts["accounts.unmapped"] += len(missing)

    async def apply_accounts_and_handicaps(self) -> None:
        for decision in self.account_decisions:
            if decision["action"] == "review":
                continue
            sid = decision["staging_account_id"]
            prod_id = decision["prod_account_id"]
            source = dict(await self.staging.fetchrow("SELECT * FROM accounts WHERE id = $1", sid))
            if decision["action"] == "create_new":
                if not await self.exists_by_id("accounts", prod_id):
                    await self.sanitize_new_account_unique_fields(source)
                    inserted = await self.insert_row("accounts", source)
                    if not inserted:
                        raise RuntimeError(
                            f"Failed to insert account {sid} ({decision['staging_name']}); "
                            "check unique email/phone/username/tybid conflicts"
                        )
                    self.counts["accounts.insert"] += 1
                else:
                    self.counts["accounts.exists"] += 1
            else:
                self.counts["accounts.map_existing"] += 1

            golfer = await self.staging.fetchrow("SELECT * FROM golfers WHERE account_id = $1", sid)
            if not golfer:
                continue
            prod_golfer = await self.prod.fetchrow("SELECT * FROM golfers WHERE account_id = $1", prod_id)
            updates = {}
            for col in ("handicap", "playing_hcp"):
                if golfer[col] is None:
                    continue
                if Decimal(str(golfer[col])) == Decimal("0") and prod_golfer and prod_golfer[col] is not None:
                    continue
                if not prod_golfer or prod_golfer[col] != golfer[col]:
                    updates[col] = golfer[col]
            if prod_golfer:
                if updates:
                    updates["updated_at"] = datetime.now(timezone.utc)
                    await self.update_row("golfers", prod_golfer["id"], updates)
                    action = "update"
                else:
                    action = "no_change"
            else:
                data = dict(golfer)
                data["account_id"] = prod_id
                await self.insert_row("golfers", data)
                action = "insert"

            self.handicap_decisions.append(
                {
                    "staging_account_id": sid,
                    "prod_account_id": prod_id,
                    "action": action,
                    "staging_handicap": golfer["handicap"],
                    "staging_playing_hcp": golfer["playing_hcp"],
                    "prod_previous_handicap": prod_golfer["handicap"] if prod_golfer else "",
                    "prod_previous_playing_hcp": prod_golfer["playing_hcp"] if prod_golfer else "",
                    "name": decision["staging_name"],
                }
            )

    async def sanitize_new_account_unique_fields(self, account: dict[str, Any]) -> None:
        for col in ("email", "username", "phone_number", "tybid"):
            value = account.get(col)
            if value is None or str(value).strip() == "":
                account[col] = None
                continue
            exists = await self.prod.fetchval(
                f"SELECT EXISTS (SELECT 1 FROM accounts WHERE {qident(col)} = $1)",
                value,
            )
            if exists:
                account[col] = None

    async def migrate_tournament_core(self, tournament: dict[str, Any]) -> None:
        created_by = self.account_map.get(str(tournament.get("created_by"))) if tournament.get("created_by") else None
        if await self.exists_by_id("tournaments", self.prod_tournament_id):
            self.counts["tournaments.exists"] += 1
            return
        inserted = await self.insert_row(
            "tournaments",
            tournament,
            overrides={"created_by": created_by},
        )
        self.counts["tournaments.insert"] += 1 if inserted else 0

    async def migrate_teams(self) -> None:
        rows = await self.staging.fetch(
            "SELECT * FROM tournament_teams WHERE tournament_id = $1 ORDER BY created_at, team_name",
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            sid = str(data["id"])
            existing = await self.prod.fetchval(
                """
                SELECT id FROM tournament_teams
                WHERE tournament_id = $1 AND team_name IS NOT DISTINCT FROM $2
                """,
                self.prod_tournament_id,
                data.get("team_name"),
            )
            if existing:
                self.team_map[sid] = str(existing)
                self.counts["tournament_teams.map_existing"] += 1
                continue
            inserted = await self.insert_row(
                "tournament_teams",
                data,
                overrides={"tournament_id": self.prod_tournament_id},
            )
            if inserted:
                self.team_map[sid] = str(inserted)
                self.counts["tournament_teams.insert"] += 1

    async def migrate_rounds(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT r.*, tr.id AS tournament_round_id, tr.round_number, tr.round_date,
                   tr.tee_time_start, tr.is_final_round, tr.created_at AS tr_created_at,
                   tr.updated_at AS tr_updated_at
            FROM tournament_rounds tr
            JOIN rounds r ON r.id = tr.round_id
            WHERE tr.tournament_id = $1
            ORDER BY tr.round_number
            """,
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            round_data = {k: data[k] for k in await self.columns(self.staging, "rounds") if k in data}
            game_format_id = await self.ensure_reference("game_formats", round_data.get("game_format_id"), unique_col="name")
            scorecard_id = await self.ensure_reference("scorecards", round_data.get("scorecard_id"), unique_col="name")
            created_by = self.account_map.get(str(round_data["created_by"])) if round_data.get("created_by") else None
            if not await self.exists_by_id("rounds", round_data["id"]):
                inserted = await self.insert_row(
                    "rounds",
                    round_data,
                    overrides={
                        "game_format_id": game_format_id,
                        "scorecard_id": scorecard_id,
                        "created_by": created_by,
                    },
                )
                self.counts["rounds.insert"] += 1 if inserted else 0
            else:
                self.counts["rounds.exists"] += 1
            self.round_map[str(round_data["id"])] = str(round_data["id"])

            tr_data = {
                "id": data["tournament_round_id"],
                "tournament_id": self.prod_tournament_id,
                "round_id": round_data["id"],
                "round_number": data["round_number"],
                "round_date": data["round_date"],
                "tee_time_start": data["tee_time_start"],
                "is_final_round": data["is_final_round"],
                "created_at": data["tr_created_at"],
                "updated_at": data["tr_updated_at"],
            }
            if not await self.exists_by_id("tournament_rounds", tr_data["id"]):
                inserted = await self.insert_row("tournament_rounds", tr_data)
                self.counts["tournament_rounds.insert"] += 1 if inserted else 0
            else:
                self.counts["tournament_rounds.exists"] += 1

    async def migrate_table_rows(self) -> None:
        await self.migrate_simple_account_table(
            "tournament_registrations",
            "SELECT * FROM tournament_registrations WHERE tournament_id = $1 ORDER BY registered_at",
            account_cols=("account_id",),
            extra_overrides={"tournament_id": self.prod_tournament_id, "payment_id": None},
            map_key="registration_map",
        )
        await self.migrate_simple_account_table(
            "tournament_registration_roles",
            "SELECT * FROM tournament_registration_roles WHERE tournament_id = $1 ORDER BY created_at",
            account_cols=("account_id",),
            extra_overrides={"tournament_id": self.prod_tournament_id},
        )
        await self.migrate_team_members()
        await self.migrate_scorer_permissions()
        await self.migrate_round_participants()
        await self.migrate_round_scores()
        await self.migrate_tournament_results()
        await self.migrate_score_events()
        await self.migrate_score_audit_logs()

    async def migrate_simple_account_table(
        self,
        table: str,
        query: str,
        *,
        account_cols: tuple[str, ...],
        extra_overrides: dict[str, Any],
        map_key: str | None = None,
    ) -> None:
        rows = await self.staging.fetch(query, self.tournament_id)
        for row in rows:
            data = dict(row)
            if await self.exists_by_id(table, data["id"]):
                self.counts[f"{table}.exists"] += 1
                if map_key:
                    getattr(self, map_key)[str(data["id"])] = str(data["id"])
                continue
            overrides = dict(extra_overrides)
            missing = False
            for col in account_cols:
                if data.get(col):
                    mapped = self.account_map.get(str(data[col]))
                    if not mapped:
                        missing = True
                    overrides[col] = mapped
            if data.get("registration_id"):
                overrides["registration_id"] = self.registration_map.get(str(data["registration_id"]), data["registration_id"])
            if missing:
                self.counts[f"{table}.skip_missing_account"] += 1
                continue
            if table == "tournament_registrations":
                existing_registration = await self.prod.fetchval(
                    """
                    SELECT id
                    FROM tournament_registrations
                    WHERE tournament_id = $1 AND account_id = $2
                    """,
                    overrides["tournament_id"],
                    overrides["account_id"],
                )
                if existing_registration:
                    self.registration_map[str(data["id"])] = str(existing_registration)
                    self.counts["tournament_registrations.map_existing"] += 1
                    continue
            inserted = await self.insert_row(table, data, overrides=overrides)
            if inserted and map_key:
                getattr(self, map_key)[str(data["id"])] = str(inserted)
            if inserted:
                self.counts[f"{table}.insert"] += 1
            elif table == "tournament_registrations":
                existing_registration = await self.prod.fetchval(
                    """
                    SELECT id
                    FROM tournament_registrations
                    WHERE tournament_id = $1 AND account_id = $2
                    """,
                    overrides["tournament_id"],
                    overrides["account_id"],
                )
                if existing_registration:
                    self.registration_map[str(data["id"])] = str(existing_registration)
                    self.counts["tournament_registrations.map_existing"] += 1

    async def migrate_team_members(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT ttm.*
            FROM tournament_team_members ttm
            JOIN tournament_teams tt ON tt.id = ttm.team_id
            WHERE tt.tournament_id = $1
            ORDER BY ttm.joined_at
            """,
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            team_id = self.team_map.get(str(data["team_id"]))
            account_id = self.account_map.get(str(data["account_id"]))
            if not team_id or not account_id:
                self.counts["tournament_team_members.skip_missing_parent"] += 1
                continue
            exists = await self.prod.fetchval(
                "SELECT EXISTS (SELECT 1 FROM tournament_team_members WHERE team_id = $1 AND account_id = $2)",
                team_id,
                account_id,
            )
            if exists:
                self.counts["tournament_team_members.exists"] += 1
                continue
            inserted = await self.insert_row(
                "tournament_team_members",
                data,
                overrides={"team_id": team_id, "account_id": account_id},
            )
            self.counts["tournament_team_members.insert"] += 1 if inserted else 0

    async def migrate_scorer_permissions(self) -> None:
        rows = await self.staging.fetch(
            "SELECT * FROM tournament_scorer_permissions WHERE tournament_id = $1 ORDER BY created_at",
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            overrides = {"tournament_id": self.prod_tournament_id}
            for col in ("account_id", "player_account_id", "approved_by"):
                overrides[col] = self.account_map.get(str(data[col])) if data.get(col) else None
            overrides["team_id"] = self.team_map.get(str(data["team_id"])) if data.get("team_id") else None
            overrides["registration_id"] = self.registration_map.get(str(data["registration_id"])) if data.get("registration_id") else None
            if not overrides.get("account_id"):
                self.counts["tournament_scorer_permissions.skip_missing_account"] += 1
                continue
            inserted = await self.insert_row("tournament_scorer_permissions", data, overrides=overrides)
            self.counts["tournament_scorer_permissions.insert"] += 1 if inserted else 0

    async def migrate_round_participants(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT rp.*
            FROM round_participants rp
            JOIN tournament_rounds tr ON tr.round_id = rp.round_id
            WHERE tr.tournament_id = $1
            ORDER BY rp.created_at
            """,
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            account_id = self.account_map.get(str(data["account_id"]))
            tee_box_id = await self.ensure_reference("tee_boxes", data.get("tee_box_id"), unique_col="name") if data.get("tee_box_id") else None
            if not account_id:
                self.counts["round_participants.skip_missing_account"] += 1
                continue
            exists = await self.prod.fetchval(
                "SELECT EXISTS (SELECT 1 FROM round_participants WHERE round_id = $1 AND account_id = $2)",
                data["round_id"],
                account_id,
            )
            if exists:
                self.counts["round_participants.exists"] += 1
                continue
            inserted = await self.insert_row(
                "round_participants",
                data,
                overrides={"account_id": account_id, "tee_box_id": tee_box_id, "payment_id": None},
            )
            self.counts["round_participants.insert"] += 1 if inserted else 0

    async def migrate_round_scores(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT rs.*
            FROM round_scores rs
            JOIN tournament_rounds tr ON tr.round_id = rs.round_id
            WHERE tr.tournament_id = $1
            ORDER BY rs.created_at, rs.hole_number
            """,
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            account_id = self.account_map.get(str(data["account_id"]))
            entered_by = self.account_map.get(str(data["entered_by"]))
            tee_box_id = await self.ensure_reference("tee_boxes", data.get("tee_box_id"), unique_col="name") if data.get("tee_box_id") else None
            if not account_id or not entered_by:
                self.counts["round_scores.skip_missing_account"] += 1
                continue
            exists = await self.prod.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM round_scores
                    WHERE round_id = $1 AND account_id = $2 AND hole_number = $3
                )
                """,
                data["round_id"],
                account_id,
                data["hole_number"],
            )
            if exists:
                self.counts["round_scores.exists"] += 1
                continue
            inserted = await self.insert_row(
                "round_scores",
                data,
                overrides={"account_id": account_id, "entered_by": entered_by, "tee_box_id": tee_box_id},
            )
            self.counts["round_scores.insert"] += 1 if inserted else 0

    async def migrate_tournament_results(self) -> None:
        rows = await self.staging.fetch(
            "SELECT * FROM tournament_results WHERE tournament_id = $1 ORDER BY position NULLS LAST",
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            inserted = await self.insert_row(
                "tournament_results",
                data,
                overrides={
                    "tournament_id": self.prod_tournament_id,
                    "team_id": self.team_map.get(str(data["team_id"])) if data.get("team_id") else None,
                },
            )
            self.counts["tournament_results.insert"] += 1 if inserted else 0

    async def migrate_score_events(self) -> None:
        rows = await self.staging.fetch(
            "SELECT * FROM tournament_score_events WHERE tournament_id = $1 ORDER BY sequence",
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            payload = self.remap_payload(data.get("payload"))
            inserted = await self.insert_row(
                "tournament_score_events",
                data,
                overrides={
                    "tournament_id": self.prod_tournament_id,
                    "actor_account_id": self.account_map.get(str(data["actor_account_id"])) if data.get("actor_account_id") else None,
                    "payload": payload,
                },
            )
            self.counts["tournament_score_events.insert"] += 1 if inserted else 0

    async def migrate_score_audit_logs(self) -> None:
        rows = await self.staging.fetch(
            "SELECT * FROM tournament_score_audit_logs WHERE tournament_id = $1 ORDER BY created_at",
            self.tournament_id,
        )
        for row in rows:
            data = dict(row)
            inserted = await self.insert_row(
                "tournament_score_audit_logs",
                data,
                overrides={
                    "tournament_id": self.prod_tournament_id,
                    "account_id": self.account_map.get(str(data["account_id"])),
                    "actor_account_id": self.account_map.get(str(data["actor_account_id"])) if data.get("actor_account_id") else None,
                    "metadata": self.remap_payload(data.get("metadata")),
                },
            )
            self.counts["tournament_score_audit_logs.insert"] += 1 if inserted else 0

    def remap_payload(self, payload: Any) -> Any:
        if isinstance(payload, dict):
            remapped = {}
            for key, value in payload.items():
                if key in {"account_id", "accountId", "player_account_id", "playerAccountId", "entered_by", "enteredBy", "actor_account_id", "actorAccountId"} and value:
                    remapped[key] = self.account_map.get(str(value), value)
                elif key in {"tournament_id", "tournamentId"} and value:
                    remapped[key] = self.prod_tournament_id
                elif isinstance(value, (dict, list)):
                    remapped[key] = self.remap_payload(value)
                else:
                    remapped[key] = value
            return remapped
        if isinstance(payload, list):
            return [self.remap_payload(item) for item in payload]
        return payload

    async def count_related_rows(self) -> None:
        rows = await self.staging.fetch(
            """
            WITH tid AS (SELECT $1::uuid id),
            rids AS (SELECT round_id FROM tournament_rounds WHERE tournament_id = (SELECT id FROM tid)),
            teams AS (SELECT id FROM tournament_teams WHERE tournament_id = (SELECT id FROM tid))
            SELECT 'tournament_registrations' table_name, count(*)::int count FROM tournament_registrations WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'tournament_registration_roles', count(*)::int FROM tournament_registration_roles WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'tournament_scorer_permissions', count(*)::int FROM tournament_scorer_permissions WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'tournament_teams', count(*)::int FROM tournament_teams WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'tournament_team_members', count(*)::int FROM tournament_team_members WHERE team_id IN (SELECT id FROM teams)
            UNION ALL SELECT 'tournament_rounds', count(*)::int FROM tournament_rounds WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'rounds', count(*)::int FROM rounds WHERE id IN (SELECT round_id FROM rids)
            UNION ALL SELECT 'round_participants', count(*)::int FROM round_participants WHERE round_id IN (SELECT round_id FROM rids)
            UNION ALL SELECT 'round_scores', count(*)::int FROM round_scores WHERE round_id IN (SELECT round_id FROM rids)
            UNION ALL SELECT 'tournament_results', count(*)::int FROM tournament_results WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'tournament_score_events', count(*)::int FROM tournament_score_events WHERE tournament_id = (SELECT id FROM tid)
            UNION ALL SELECT 'tournament_score_audit_logs', count(*)::int FROM tournament_score_audit_logs WHERE tournament_id = (SELECT id FROM tid)
            """,
            self.tournament_id,
        )
        self.table_counts = [dict(row) for row in rows]

    def write_csv(self, name: str, rows: list[dict[str, Any]]) -> None:
        path = self.out_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        if not rows:
            path.write_text("")
            return
        with path.open("w", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
            writer.writeheader()
            for row in rows:
                writer.writerow({key: csv_value(value) for key, value in row.items()})
        print(f"Wrote: {path}")

    async def run(self) -> None:
        tournament = await self.load_tournament()
        await self.count_related_rows()
        await self.map_accounts()

        review_count = sum(1 for row in self.account_decisions if row["action"] == "review")
        if self.apply and review_count:
            raise RuntimeError(f"Refusing apply: {review_count} ambiguous account mappings need review")

        if self.apply:
            async with self.prod.transaction():
                await self.apply_accounts_and_handicaps()
                await self.migrate_tournament_core(tournament)
                await self.migrate_teams()
                await self.migrate_rounds()
                await self.migrate_table_rows()
        else:
            await self.apply_accounts_and_handicaps()
            await self.migrate_tournament_core(tournament)
            await self.migrate_teams()
            await self.migrate_rounds()
            await self.migrate_table_rows()

        self.write_csv("account_mapping.csv", self.account_decisions)
        self.write_csv("handicap_updates.csv", self.handicap_decisions)
        self.write_csv("staging_table_counts.csv", self.table_counts)
        self.write_csv(
            "migration_summary.csv",
            [{"metric": key, "count": count} for key, count in sorted(self.counts.items())],
        )
        print("Mode:", "APPLY" if self.apply else "DRY-RUN")


async def run(args: argparse.Namespace) -> None:
    staging_env = load_env_file(Path(args.staging_db_env))
    prod_env = load_env_file(Path(args.prod_db_env))
    staging = await connect(database_dsn(staging_env, args.db_host))
    prod = await connect(database_dsn(prod_env, args.db_host))
    migrator = TournamentMigrator(
        staging,
        prod,
        tournament_name=args.tournament_name,
        out_dir=Path(args.out_dir),
        apply=args.apply,
        account_overrides=parse_account_overrides(args.account_override),
    )
    try:
        await migrator.run()
    finally:
        await staging.close()
        await prod.close()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--tournament-name", required=True)
    parser.add_argument("--out-dir", default="reports/migration-tournament-captains-final-day")
    parser.add_argument("--staging-db-env", default=".envs/staging/.env.database")
    parser.add_argument("--prod-db-env", default=".envs/prod/.env.database")
    parser.add_argument("--db-host", default="127.0.0.1")
    parser.add_argument(
        "--account-override",
        action="append",
        default=[],
        help="Explicit staging=prod account mapping. Can be passed multiple times.",
    )
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args))


def parse_account_overrides(values: list[str]) -> dict[str, str]:
    overrides: dict[str, str] = {}
    for value in values:
        if "=" not in value:
            raise ValueError(f"Invalid --account-override value: {value}")
        staging_id, prod_id = value.split("=", 1)
        overrides[staging_id.strip()] = prod_id.strip()
    return overrides


if __name__ == "__main__":
    main()
