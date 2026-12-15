#!/usr/bin/env python3
"""
Enhance migration account review decisions with live DB evidence.

This script reads reports/migration-review/account_review.csv, queries staging
and prod for related activity, and produces account_review_enhanced.csv with a
more deterministic approved_action where the evidence is strong.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import re
from collections import Counter, defaultdict
from datetime import datetime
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
    await conn.set_type_codec(
        "json",
        schema="pg_catalog",
        encoder=json.dumps,
        decoder=json.loads,
        format="text",
    )
    await conn.set_type_codec(
        "jsonb",
        schema="pg_catalog",
        encoder=json.dumps,
        decoder=json.loads,
        format="text",
    )
    return conn


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]]) -> None:
    fields: list[str] = []
    for row in rows:
        for key in row:
            if key not in fields:
                fields.append(key)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def norm(value: str | None) -> str:
    return " ".join((value or "").strip().lower().split())


def norm_phone(value: str | None) -> str:
    digits = re.sub(r"\D+", "", value or "")
    if digits.startswith("234") and len(digits) == 13:
        return "0" + digits[3:]
    return digits


def email_domain(email: str) -> str:
    if "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].lower()


def parse_dt(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except Exception:
        return None


async def fetch_account_context(conn: asyncpg.Connection, ids: list[str]) -> dict[str, dict[str, Any]]:
    if not ids:
        return {}
    rows = await conn.fetch(
        """
        SELECT
            a.id,
            a.email,
            a.phone_number,
            a.first_name,
            a.middle_name,
            a.last_name,
            a.account_type,
            a.is_guest,
            a.created_at,
            a.updated_at,
            COALESCE(g.count, 0) AS golfer_rows,
            COALESCE(am.count, 0) AS membership_rows,
            COALESCE(rp.count, 0) AS round_participant_rows,
            COALESCE(rs.count, 0) AS round_score_rows,
            COALESCE(tb.count, 0) AS tee_time_booking_rows,
            COALESCE(tr.count, 0) AS tournament_registration_rows,
            COALESCE(m.count, 0) AS media_rows,
            COALESCE(dt.count, 0) AS device_token_rows,
            COALESCE(s.count, 0) AS session_rows
        FROM accounts a
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM golfers WHERE account_id = a.id) g ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM account_memberships WHERE account_id = a.id) am ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM round_participants WHERE account_id = a.id) rp ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM round_scores WHERE account_id = a.id) rs ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM tee_time_bookings WHERE account_id = a.id) tb ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM tournament_registrations WHERE account_id = a.id) tr ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM media WHERE uploaded_by = a.id) m ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM device_tokens WHERE account_id = a.id) dt ON true
        LEFT JOIN LATERAL (SELECT COUNT(*) FROM sessions WHERE account_id = a.id) s ON true
        WHERE a.id = ANY($1::uuid[])
        """,
        ids,
    )
    return {str(row["id"]): dict(row) for row in rows}


async def fetch_prod_indexes(conn: asyncpg.Connection) -> dict[str, dict[str, list[dict[str, Any]]]]:
    rows = [dict(row) for row in await conn.fetch("SELECT * FROM accounts")]
    indexes: dict[str, dict[str, list[dict[str, Any]]]] = {
        "email": defaultdict(list),
        "phone": defaultdict(list),
        "first_last": defaultdict(list),
        "full_name": defaultdict(list),
    }
    for row in rows:
        email = norm(row.get("email"))
        phone = norm_phone(row.get("phone_number"))
        first_last = norm(f"{row.get('first_name') or ''} {row.get('last_name') or ''}")
        full_name = norm(
            f"{row.get('first_name') or ''} {row.get('middle_name') or ''} {row.get('last_name') or ''}"
        )
        if email:
            indexes["email"][email].append(row)
        if phone:
            indexes["phone"][phone].append(row)
        if first_last:
            indexes["first_last"][first_last].append(row)
        if full_name:
            indexes["full_name"][full_name].append(row)
    return indexes


def looks_test_or_bulk(row: dict[str, str], ctx: dict[str, Any]) -> tuple[bool, str]:
    email = norm(row.get("staging_email"))
    name = norm(row.get("staging_name"))
    phone = norm_phone(row.get("staging_phone"))
    created = row.get("staging_created_at", "")

    if email_domain(email) in {"tybgolf.local", "cloudtestlabaccounts.com", "example.com"}:
        return True, "test_domain"
    if email.startswith(("test", "tester", "netmidgame")):
        return True, "test_email_prefix"
    if name.startswith(("test ", "tester ", "guest player", "participant")):
        return True, "test_name_prefix"
    if " player" in f" {name}" and email.endswith("@gmail.com") and not phone:
        return True, "generic_player_name_without_phone"
    if created.startswith("2026-05-22T18:52:") or created.startswith("2026-05-22T20:38:"):
        if not email and not phone:
            return True, "bulk_import_no_contact"
    if created.startswith("2026-05-21T03:45:"):
        return True, "known_dev_guest_batch"
    if ctx.get("is_guest") and not email and not phone:
        return True, "guest_without_contact"
    return False, ""


def activity_score(ctx: dict[str, Any]) -> int:
    return (
        int(ctx.get("golfer_rows") or 0)
        + int(ctx.get("membership_rows") or 0) * 3
        + int(ctx.get("round_participant_rows") or 0)
        + min(int(ctx.get("round_score_rows") or 0), 20)
        + int(ctx.get("tee_time_booking_rows") or 0) * 2
        + int(ctx.get("tournament_registration_rows") or 0) * 2
        + int(ctx.get("media_rows") or 0) * 2
        + int(ctx.get("device_token_rows") or 0)
        + int(ctx.get("session_rows") or 0)
    )


def decide(
    row: dict[str, str],
    staging_ctx: dict[str, Any],
    prod_indexes: dict[str, dict[str, list[dict[str, Any]]]],
) -> tuple[str, str, str]:
    current = row.get("recommended_action", "")
    if current in {"map_existing", "skip"}:
        return current, row.get("approved_prod_account_id", ""), "kept_prefilled_decision"

    is_noise, noise_reason = looks_test_or_bulk(row, staging_ctx)
    if is_noise:
        return "skip", "", noise_reason

    email = norm(row.get("staging_email"))
    phone = norm_phone(row.get("staging_phone"))
    first_last = norm(row.get("staging_name"))
    score = activity_score(staging_ctx)

    if email:
        matches = prod_indexes["email"].get(email, [])
        if len(matches) == 1:
            return "map_existing", str(matches[0]["id"]), "email_exact_from_prod_index"
    if phone and len(phone) >= 10:
        matches = prod_indexes["phone"].get(phone, [])
        if len(matches) == 1:
            return "map_existing", str(matches[0]["id"]), "phone_exact_from_prod_index"

    if current == "create_new":
        if email and email_domain(email) not in {"gmail.com", "yahoo.com", "yahoo.co.uk", "hotmail.com", "icloud.com", "me.com", "privaterelay.appleid.com"}:
            # Non-common domains are still valid, but keep odd temporary domains manual.
            if email_domain(email) in {"gg.com"}:
                return "review", "", "suspicious_email_domain"
        return "create_new", "", f"contact_present_activity_score_{score}"

    if not email and not phone:
        if score <= 2:
            return "skip", "", f"no_contact_low_activity_score_{score}"
        return "review", "", f"no_contact_activity_score_{score}"

    if score >= 3 and (email or phone):
        return "create_new", "", f"contact_present_activity_score_{score}"

    return "review", "", f"insufficient_evidence_activity_score_{score}"


async def run(args: argparse.Namespace) -> None:
    review_path = Path(args.review_file)
    rows = read_csv(review_path)
    staging_ids = [row["staging_account_id"] for row in rows if row.get("staging_account_id")]

    staging_env = load_env_file(Path(args.staging_db_env))
    prod_env = load_env_file(Path(args.prod_db_env))
    staging = await connect(database_dsn(staging_env, args.db_host))
    prod = await connect(database_dsn(prod_env, args.db_host))
    try:
        staging_context = await fetch_account_context(staging, staging_ids)
        prod_indexes = await fetch_prod_indexes(prod)
    finally:
        await staging.close()
        await prod.close()

    output_rows: list[dict[str, Any]] = []
    for row in rows:
        ctx = staging_context.get(row["staging_account_id"], {})
        enhanced_action, enhanced_prod_id, enhanced_reason = decide(row, ctx, prod_indexes)
        output_rows.append(
            {
                **row,
                "activity_score": activity_score(ctx),
                "golfer_rows": ctx.get("golfer_rows", 0),
                "membership_rows": ctx.get("membership_rows", 0),
                "round_participant_rows": ctx.get("round_participant_rows", 0),
                "round_score_rows": ctx.get("round_score_rows", 0),
                "tee_time_booking_rows": ctx.get("tee_time_booking_rows", 0),
                "tournament_registration_rows": ctx.get("tournament_registration_rows", 0),
                "media_rows": ctx.get("media_rows", 0),
                "device_token_rows": ctx.get("device_token_rows", 0),
                "session_rows": ctx.get("session_rows", 0),
                "enhanced_action": enhanced_action,
                "enhanced_prod_account_id": enhanced_prod_id,
                "enhanced_reason": enhanced_reason,
                "approved_action": enhanced_action,
                "approved_prod_account_id": enhanced_prod_id,
            }
        )

    out_path = Path(args.out_file)
    write_csv(out_path, output_rows)
    print(f"Wrote: {out_path}")
    print(f"Enhanced actions: {dict(Counter(row['enhanced_action'] for row in output_rows))}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Enhance migration account review decisions")
    parser.add_argument("--review-file", default="reports/migration-review/account_review.csv")
    parser.add_argument("--out-file", default="reports/migration-review/account_review_enhanced.csv")
    parser.add_argument("--staging-db-env", default=".envs/staging/.env.database")
    parser.add_argument("--prod-db-env", default=".envs/prod/.env.database")
    parser.add_argument("--db-host", default="127.0.0.1")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
