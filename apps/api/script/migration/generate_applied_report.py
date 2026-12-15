#!/usr/bin/env python3
"""Generate CSV reports for the completed staging-to-prod migration."""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from collections import Counter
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


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        fields = []
        for row in rows:
            for key in row:
                if key not in fields:
                    fields.append(key)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


async def run(args: argparse.Namespace) -> None:
    out_dir = Path(args.out_dir)
    account_review = read_csv(Path(args.account_review))
    payment_review = read_csv(Path(args.payment_review))
    prod_env = load_env_file(Path(args.prod_db_env))
    prod = await connect(database_dsn(prod_env, args.db_host))
    try:
        account_map_rows = [
            dict(row)
            for row in await prod.fetch(
                """
                SELECT
                    mam.staging_account_id::text,
                    mam.prod_account_id::text,
                    mam.action,
                    mam.reason,
                    a.first_name,
                    a.middle_name,
                    a.last_name,
                    a.email,
                    a.phone_number,
                    a.tybid,
                    a.account_type,
                    a.created_at
                FROM migration_account_map mam
                JOIN accounts a ON a.id = mam.prod_account_id
                ORDER BY mam.action, a.created_at, a.id
                """
            )
        ]
        account_map = {row["staging_account_id"]: row for row in account_map_rows}
        apply_log = [dict(row) for row in await prod.fetch("SELECT table_name, staging_id, prod_id, action, reason, created_at FROM migration_apply_log ORDER BY id")]
        memberships = [
            dict(row)
            for row in await prod.fetch(
                """
                SELECT
                    mal.staging_id,
                    mal.prod_id,
                    am.membership_number,
                    am.status,
                    am.start_date,
                    am.end_date,
                    am.payment_id,
                    a.id::text AS account_id,
                    a.first_name,
                    a.middle_name,
                    a.last_name,
                    a.email,
                    a.phone_number,
                    mp.plan_name,
                    mp.membership_type,
                    mp.final_price
                FROM migration_apply_log mal
                JOIN account_memberships am ON am.id::text = mal.prod_id
                JOIN accounts a ON a.id = am.account_id
                JOIN membership_plans mp ON mp.id = am.membership_plan_id
                WHERE mal.table_name = 'account_memberships'
                  AND mal.action = 'insert'
                ORDER BY mal.id
                """
            )
        ]
    finally:
        await prod.close()

    account_output: list[dict[str, Any]] = []
    for row in account_review:
        action = row.get("final_action")
        if action not in {"create_new", "map_existing"}:
            continue
        mapped = account_map.get(row["staging_account_id"], {})
        has_contact = bool((row.get("staging_email") or "").strip() or (row.get("staging_phone") or "").strip())
        has_session = int(row.get("session_rows") or 0) > 0
        has_device = int(row.get("device_token_rows") or 0) > 0
        likely_app_signup = action == "create_new" and (has_contact or has_session or has_device)
        account_output.append(
            {
                "final_action": action,
                "staging_account_id": row.get("staging_account_id"),
                "prod_account_id": mapped.get("prod_account_id") or row.get("final_prod_account_id"),
                "staging_name": row.get("staging_name"),
                "prod_name": " ".join(
                    part for part in [
                        mapped.get("first_name"),
                        mapped.get("middle_name"),
                        mapped.get("last_name"),
                    ]
                    if part
                ),
                "staging_email": row.get("staging_email"),
                "prod_email": mapped.get("email"),
                "staging_phone": row.get("staging_phone"),
                "prod_phone": mapped.get("phone_number"),
                "prod_tybid": mapped.get("tybid"),
                "activity_score": row.get("activity_score"),
                "session_rows": row.get("session_rows"),
                "device_token_rows": row.get("device_token_rows"),
                "tee_time_booking_rows": row.get("tee_time_booking_rows"),
                "round_participant_rows": row.get("round_participant_rows"),
                "round_score_rows": row.get("round_score_rows"),
                "media_rows": row.get("media_rows"),
                "likely_app_signup": "yes" if likely_app_signup else "no",
                "final_reason": row.get("final_reason"),
            }
        )

    log_counts = Counter((row["table_name"], row["action"]) for row in apply_log)
    created_accounts = [row for row in account_output if row["final_action"] == "create_new"]
    likely_signups = [row for row in created_accounts if row["likely_app_signup"] == "yes"]
    summary_rows = [
        {"category": "accounts", "action": "created", "count": len(created_accounts), "notes": "New prod accounts created from approved staging accounts"},
        {"category": "accounts", "action": "mapped_existing", "count": sum(1 for row in account_output if row["final_action"] == "map_existing"), "notes": "Staging accounts attached to existing prod users"},
        {"category": "accounts", "action": "likely_app_signups_created", "count": len(likely_signups), "notes": "Created accounts with contact/session/device evidence"},
        {"category": "payments", "action": "migrated", "count": 0, "notes": "All staging payments skipped; none verified with prod Paystack key"},
        {"category": "payments", "action": "skipped", "count": sum(1 for row in payment_review if (row.get("approved_action") or row.get("recommended_action")) == "skip"), "notes": "Non-success or staging/test Paystack references"},
    ]
    for (table_name, action), count in sorted(log_counts.items()):
        summary_rows.append({"category": table_name, "action": action, "count": count, "notes": ""})

    write_csv(out_dir / "migration_update_summary.csv", summary_rows, ["category", "action", "count", "notes"])
    write_csv(out_dir / "migration_applied_accounts.csv", account_output)
    write_csv(out_dir / "migration_apply_log.csv", apply_log)
    write_csv(out_dir / "migration_inserted_memberships.csv", memberships)

    print(f"Wrote: {out_dir / 'migration_update_summary.csv'}")
    print(f"Wrote: {out_dir / 'migration_applied_accounts.csv'}")
    print(f"Wrote: {out_dir / 'migration_apply_log.csv'}")
    print(f"Wrote: {out_dir / 'migration_inserted_memberships.csv'}")
    print(f"Created accounts: {len(created_accounts)}")
    print(f"Likely app signups among created accounts: {len(likely_signups)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate applied migration CSV reports")
    parser.add_argument("--account-review", default="reports/migration-review/account_review_final.csv")
    parser.add_argument("--payment-review", default="reports/migration-review/payment_review.csv")
    parser.add_argument("--prod-db-env", default=".envs/prod/.env.database")
    parser.add_argument("--db-host", default="127.0.0.1")
    parser.add_argument("--out-dir", default="reports/migration-applied")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
