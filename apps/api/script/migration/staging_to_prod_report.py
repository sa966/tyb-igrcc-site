#!/usr/bin/env python3
"""
Dry-run reporting for staging-to-prod data recovery.

This script does not write to either database. It compares staging rows changed
since a cutoff date against prod and emits CSVs for review before any merge
script is allowed to write production data.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import os
from collections import Counter, defaultdict
from datetime import datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import asyncpg
import httpx


SUCCESS_PAYMENT_STATUSES = {"success", "completed", "paid"}
NON_EMPTY = object()

ACCOUNT_REF_SOURCES = [
    ("golfers", ["account_id"], ["created_at", "updated_at"]),
    ("payments", ["created_by"], ["created_at", "updated_at", "paid_at"]),
    ("media", ["uploaded_by"], ["created_at", "updated_at", "uploaded_at"]),
    ("rounds", ["created_by"], ["created_at", "updated_at"]),
    ("round_participants", ["account_id"], ["created_at", "updated_at", "joined_at"]),
    ("round_scores", ["account_id", "entered_by"], ["created_at", "updated_at"]),
    ("round_score_events", ["actor_account_id"], ["created_at"]),
    ("round_score_audit_logs", ["account_id", "actor_account_id"], ["created_at"]),
    ("tee_time_bookings", ["account_id"], ["created_at", "updated_at", "booking_date"]),
    ("account_memberships", ["account_id"], ["created_at", "updated_at"]),
    ("tournaments", ["created_by"], ["created_at", "updated_at"]),
    ("tournament_registrations", ["account_id", "approved_by"], ["created_at", "updated_at", "registered_at"]),
    ("tournament_registration_roles", ["account_id"], ["created_at", "updated_at"]),
    ("tournament_team_members", ["account_id"], ["joined_at"]),
    ("tournament_scorer_permissions", ["account_id", "player_account_id"], ["created_at", "updated_at"]),
    ("tournament_score_events", ["actor_account_id"], ["created_at"]),
    ("tournament_score_audit_logs", ["account_id", "actor_account_id"], ["created_at"]),
    ("equipment", ["account_id"], ["created_at", "updated_at"]),
    ("notifications", ["user_id"], ["created_at", "updated_at"]),
    ("device_tokens", ["account_id"], ["created_at", "updated_at", "last_used_at"]),
    ("sessions", ["account_id"], ["created_at", "updated_at", "last_seen_at"]),
    ("membership_sync_requests", ["requester_account_id", "target_account_id", "reviewed_by", "merged_account_id"], ["created_at", "updated_at"]),
    ("conversations", ["created_by"], ["created_at", "updated_at"]),
    ("conversation_participants", ["user_id"], ["created_at", "updated_at", "joined_at"]),
    ("messages", ["sender_id"], ["created_at", "updated_at"]),
]


def load_env_file(path: Path) -> dict[str, str]:
    env: dict[str, str] = {}
    if not path.exists():
        raise FileNotFoundError(f"Env file not found: {path}")

    for raw_line in path.read_text().splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        env[key.strip()] = value
    return env


def database_dsn(env: dict[str, str], host: str | None = None) -> str:
    user = env.get("POSTGRES_USER") or env.get("DB_USER")
    password = env.get("POSTGRES_PASSWORD") or env.get("DB_PASSWORD")
    db_name = env.get("POSTGRES_DB") or env.get("DB_NAME")
    port = env.get("POSTGRES_PORT") or env.get("DB_PORT")
    db_host = host or env.get("POSTGRES_HOST") or env.get("DB_HOST") or "127.0.0.1"
    if host is None and db_host == "database":
        db_host = "127.0.0.1"
    if not all([user, db_name, port]):
        raise ValueError("Database env must include user, database name, and port")
    password_part = f":{password}" if password else ""
    return f"postgresql://{user}{password_part}@{db_host}:{port}/{db_name}"


def parse_since(value: str, timezone: str) -> datetime:
    parsed = datetime.fromisoformat(value)
    if parsed.tzinfo is None:
        parsed = datetime.combine(parsed.date(), time.min, tzinfo=ZoneInfo(timezone))
    return parsed.astimezone(ZoneInfo("UTC"))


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


def clean_text(value: Any) -> str:
    if value is None:
        return ""
    return " ".join(str(value).strip().lower().split())


def account_full_name(row: dict[str, Any]) -> str:
    return clean_text(
        " ".join(
            part
            for part in [
                row.get("first_name"),
                row.get("middle_name"),
                row.get("last_name"),
            ]
            if part
        )
    )


def account_first_last(row: dict[str, Any]) -> str:
    return clean_text(f"{row.get('first_name') or ''} {row.get('last_name') or ''}")


def csv_safe(value: Any) -> Any:
    if isinstance(value, (dict, list)):
        return json.dumps(value, default=str, sort_keys=True)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat()
    return value


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str] | None = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fields is None:
        field_set: list[str] = []
        for row in rows:
            for key in row:
                if key not in field_set:
                    field_set.append(key)
        fields = field_set or ["message"]

    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({key: csv_safe(row.get(key)) for key in fields})


async def table_exists(conn: asyncpg.Connection, table_name: str) -> bool:
    return bool(
        await conn.fetchval(
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = 'public'
                  AND table_name = $1
            )
            """,
            table_name,
        )
    )


async def table_columns(conn: asyncpg.Connection, table_name: str) -> set[str]:
    rows = await conn.fetch(
        """
        SELECT column_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND table_name = $1
        """,
        table_name,
    )
    return {row["column_name"] for row in rows}


async def changed_table_counts(conn: asyncpg.Connection, since: datetime) -> list[dict[str, Any]]:
    rows = await conn.fetch(
        """
        SELECT table_name
        FROM information_schema.columns
        WHERE table_schema = 'public'
          AND column_name IN ('created_at', 'updated_at', 'uploaded_at', 'paid_at', 'registered_at', 'booking_date')
        GROUP BY table_name
        ORDER BY table_name
        """
    )
    results: list[dict[str, Any]] = []
    for row in rows:
        table = row["table_name"]
        cols = await conn.fetch(
            """
            SELECT column_name
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = $1
              AND column_name IN ('created_at', 'updated_at', 'uploaded_at', 'paid_at', 'registered_at', 'booking_date')
            """,
            table,
        )
        predicates = [f"{col['column_name']} >= $1" for col in cols]
        if not predicates:
            continue
        count = await conn.fetchval(
            f"SELECT COUNT(*) FROM {quote_ident(table)} WHERE {' OR '.join(predicates)}",
            since,
        )
        results.append({"table": table, "changed_since_cutoff": count})
    return results


def quote_ident(identifier: str) -> str:
    return '"' + identifier.replace('"', '""') + '"'


async def candidate_staging_accounts(conn: asyncpg.Connection, since: datetime) -> list[dict[str, Any]]:
    referenced_ids: set[Any] = set()
    for table, account_cols, time_cols in ACCOUNT_REF_SOURCES:
        columns = await table_columns(conn, table)
        if not columns:
            continue
        available_time_cols = [col for col in time_cols if col in columns]
        if not available_time_cols:
            continue
        time_predicate = " OR ".join(f"t.{quote_ident(col)} >= $1" for col in available_time_cols)
        for account_col in account_cols:
            if account_col not in columns:
                continue
            rows = await conn.fetch(
                f"""
                SELECT DISTINCT t.{quote_ident(account_col)} AS account_id
                FROM {quote_ident(table)} t
                WHERE ({time_predicate})
                  AND t.{quote_ident(account_col)} IS NOT NULL
                """,
                since,
            )
            referenced_ids.update(row["account_id"] for row in rows)

    query = """
    SELECT DISTINCT a.*
    FROM accounts a
    WHERE a.created_at >= $1
       OR a.updated_at >= $1
       OR a.id = ANY($2::uuid[])
    ORDER BY a.created_at, a.id
    """
    return [dict(row) for row in await conn.fetch(query, since, list(referenced_ids))]


async def load_prod_accounts(conn: asyncpg.Connection) -> list[dict[str, Any]]:
    return [dict(row) for row in await conn.fetch("SELECT * FROM accounts ORDER BY created_at, id")]


def index_accounts(accounts: list[dict[str, Any]]) -> dict[str, dict[str, list[dict[str, Any]]]]:
    indexes: dict[str, dict[str, list[dict[str, Any]]]] = {
        "email": defaultdict(list),
        "phone": defaultdict(list),
        "full_name": defaultdict(list),
        "first_last": defaultdict(list),
        "full_name_dob": defaultdict(list),
    }
    for account in accounts:
        email = clean_text(account.get("email"))
        phone = clean_text(account.get("phone_number"))
        full_name = account_full_name(account)
        first_last = account_first_last(account)
        dob = str(account.get("date_of_birth") or "")
        if email:
            indexes["email"][email].append(account)
        if phone:
            indexes["phone"][phone].append(account)
        if full_name:
            indexes["full_name"][full_name].append(account)
        if first_last:
            indexes["first_last"][first_last].append(account)
        if full_name and dob:
            indexes["full_name_dob"][f"{full_name}|{dob}"].append(account)
    return indexes


def build_account_matches(
    staging_accounts: list[dict[str, Any]],
    prod_accounts: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    prod_indexes = index_accounts(prod_accounts)
    staging_name_counts = Counter(account_full_name(row) for row in staging_accounts if account_full_name(row))
    staging_first_last_counts = Counter(account_first_last(row) for row in staging_accounts if account_first_last(row))
    matches: list[dict[str, Any]] = []

    for source in staging_accounts:
        email = clean_text(source.get("email"))
        phone = clean_text(source.get("phone_number"))
        full_name = account_full_name(source)
        first_last = account_first_last(source)
        dob = str(source.get("date_of_birth") or "")
        match = None
        status = "new_account"
        reason = "no prod match on email, phone, exact name, or dob"
        confidence = "none"

        checks = [
            ("email_exact", "email", email, "high"),
            ("phone_exact", "phone", phone, "high"),
            ("full_name_dob_exact", "full_name_dob", f"{full_name}|{dob}" if full_name and dob else "", "high"),
        ]
        for reason_name, index_name, key, level in checks:
            if not key:
                continue
            candidates = prod_indexes[index_name].get(key, [])
            if len(candidates) == 1:
                match = candidates[0]
                status = "matched"
                reason = reason_name
                confidence = level
                break
            if len(candidates) > 1:
                status = "ambiguous"
                reason = f"{reason_name}_multiple_prod_matches"
                confidence = "review"
                break

        if status == "new_account" and full_name:
            candidates = prod_indexes["full_name"].get(full_name, [])
            if len(candidates) == 1 and staging_name_counts[full_name] == 1:
                match = candidates[0]
                status = "matched"
                reason = "unique_full_name_exact"
                confidence = "medium"
            elif len(candidates) > 0:
                status = "ambiguous"
                reason = "full_name_matches_need_review"
                confidence = "review"

        if status == "new_account" and first_last:
            candidates = prod_indexes["first_last"].get(first_last, [])
            if len(candidates) == 1 and staging_first_last_counts[first_last] == 1:
                match = candidates[0]
                status = "matched"
                reason = "unique_first_last_exact"
                confidence = "medium"
            elif len(candidates) > 0:
                status = "ambiguous"
                reason = "first_last_matches_need_review"
                confidence = "review"

        matches.append(
            {
                "staging_account_id": str(source.get("id")),
                "prod_account_id": str(match.get("id")) if match else "",
                "match_status": status,
                "match_reason": reason,
                "confidence": confidence,
                "staging_name": full_name,
                "prod_name": account_full_name(match) if match else "",
                "staging_email": source.get("email") or "",
                "prod_email": match.get("email") if match else "",
                "staging_phone": source.get("phone_number") or "",
                "prod_phone": match.get("phone_number") if match else "",
                "staging_tybid": source.get("tybid") or "",
                "prod_tybid": match.get("tybid") if match else "",
                "staging_created_at": source.get("created_at"),
                "staging_updated_at": source.get("updated_at"),
            }
        )
    return matches


def find_nested_value(value: Any, key: str) -> Any:
    if isinstance(value, dict):
        if key in value:
            return value[key]
        for child in value.values():
            found = find_nested_value(child, key)
            if found is not None:
                return found
    if isinstance(value, list):
        for child in value:
            found = find_nested_value(child, key)
            if found is not None:
                return found
    return None


async def load_payments(
    conn: asyncpg.Connection,
    since: datetime,
    env_name: str,
) -> list[dict[str, Any]]:
    query = """
    SELECT
        p.*,
        pg.name AS gateway_name,
        pt.code AS payment_type_code
    FROM payments p
    LEFT JOIN payment_gateways pg ON pg.id = p.gateway_id
    LEFT JOIN payment_types pt ON pt.id = p.payment_type_id
    WHERE p.created_at >= $1
       OR p.updated_at >= $1
       OR p.paid_at >= $1
    ORDER BY p.created_at, p.id
    """
    rows = [dict(row) for row in await conn.fetch(query, since)]
    for row in rows:
        row["source_env"] = env_name
    return rows


async def prod_payment_references(conn: asyncpg.Connection) -> set[str]:
    rows = await conn.fetch("SELECT reference FROM payments WHERE reference IS NOT NULL")
    return {row["reference"] for row in rows}


async def verify_paystack_reference(reference: str, secret_key: str) -> dict[str, Any]:
    url = f"https://api.paystack.co/transaction/verify/{reference}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.get(url, headers={"Authorization": f"Bearer {secret_key}"})
    except httpx.HTTPError as exc:
        return {
            "status": False,
            "message": str(exc),
            "_http_status": "",
            "_error": exc.__class__.__name__,
        }
    try:
        payload = response.json()
    except Exception:
        payload = {"raw": response.text}
    payload["_http_status"] = response.status_code
    return payload


async def classify_payments(
    staging_payments: list[dict[str, Any]],
    existing_prod_references: set[str],
    verify_paystack: bool,
    paystack_secret_key: str | None,
) -> list[dict[str, Any]]:
    decisions: list[dict[str, Any]] = []
    for payment in staging_payments:
        response = payment.get("gateway_response") or {}
        domain = clean_text(find_nested_value(response, "domain"))
        gateway_status = clean_text(find_nested_value(response, "status"))
        status = clean_text(payment.get("status"))
        reference = payment.get("reference") or ""
        is_success = status in SUCCESS_PAYMENT_STATUSES or gateway_status in SUCCESS_PAYMENT_STATUSES
        decision = "review"
        reason = "payment_status_or_domain_needs_review"
        verified_domain = ""
        verified_status = ""

        if reference in existing_prod_references:
            decision = "skip_existing_prod"
            reason = "reference_already_exists_in_prod"
        elif domain == "test":
            decision = "skip_test"
            reason = "gateway_response_domain_test"
        elif not is_success:
            decision = "skip_non_success"
            reason = f"status_{status or gateway_status or 'unknown'}"
        elif domain == "live":
            decision = "migrate"
            reason = "gateway_response_domain_live_success"
        elif payment.get("is_manual"):
            decision = "review"
            reason = "manual_payment_requires_review"

        if (
            verify_paystack
            and reference
            and decision in {"review", "migrate"}
            and paystack_secret_key
            and clean_text(payment.get("gateway_name")) == "paystack"
        ):
            verification = await verify_paystack_reference(reference, paystack_secret_key)
            data = verification.get("data") or {}
            verified_domain = clean_text(data.get("domain"))
            verified_status = clean_text(data.get("status"))
            if verification.get("status") is True and verified_domain == "live" and verified_status == "success":
                decision = "migrate"
                reason = "paystack_prod_verify_live_success"
            elif verified_domain == "test":
                decision = "skip_test"
                reason = "paystack_prod_verify_test_domain"
            elif verification.get("_error"):
                decision = "review"
                reason = f"paystack_verify_error_{verification.get('_error')}"
            else:
                decision = "review"
                reason = f"paystack_verify_inconclusive_http_{verification.get('_http_status')}"

        decisions.append(
            {
                "staging_payment_id": str(payment.get("id")),
                "reference": reference,
                "decision": decision,
                "reason": reason,
                "amount": payment.get("amount"),
                "currency": payment.get("currency"),
                "status": payment.get("status"),
                "gateway_name": payment.get("gateway_name"),
                "payment_type_code": payment.get("payment_type_code"),
                "gateway_domain": domain,
                "gateway_status": gateway_status,
                "verified_domain": verified_domain,
                "verified_status": verified_status,
                "created_by": str(payment.get("created_by") or ""),
                "paid_at": payment.get("paid_at"),
                "created_at": payment.get("created_at"),
            }
        )
    return decisions


async def media_report(conn: asyncpg.Connection, since: datetime) -> list[dict[str, Any]]:
    if not await table_exists(conn, "media"):
        return []
    rows = await conn.fetch(
        """
        SELECT
            id,
            file_url,
            thumbnail_url,
            storage_provider,
            uploaded_by,
            uploaded_at,
            created_at,
            updated_at
        FROM media
        WHERE created_at >= $1
           OR updated_at >= $1
           OR uploaded_at >= $1
        ORDER BY created_at, id
        """,
        since,
    )
    return [dict(row) for row in rows]


def summarize(
    account_matches: list[dict[str, Any]],
    payment_decisions: list[dict[str, Any]],
    counts: list[dict[str, Any]],
    media_rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for status, count in Counter(row["match_status"] for row in account_matches).items():
        rows.append({"section": "accounts", "metric": status, "count": count})
    for decision, count in Counter(row["decision"] for row in payment_decisions).items():
        rows.append({"section": "payments", "metric": decision, "count": count})
    rows.append({"section": "media", "metric": "changed_rows", "count": len(media_rows)})
    for row in counts:
        rows.append({"section": "changed_tables", "metric": row["table"], "count": row["changed_since_cutoff"]})
    return rows


async def run(args: argparse.Namespace) -> None:
    since = parse_since(args.since, args.timezone)
    out_dir = Path(args.out_dir)

    staging_env = load_env_file(Path(args.staging_db_env))
    prod_env = load_env_file(Path(args.prod_db_env))
    staging_dsn = database_dsn(staging_env, args.db_host)
    prod_dsn = database_dsn(prod_env, args.db_host)

    paystack_secret_key = None
    if args.verify_paystack:
        prod_app_env = load_env_file(Path(args.prod_app_env))
        paystack_secret_key = prod_app_env.get("PAYSTACK_SECRET_KEY")
        if not paystack_secret_key:
            raise ValueError("PAYSTACK_SECRET_KEY missing from prod app env")

    staging = await connect(staging_dsn)
    prod = await connect(prod_dsn)
    try:
        staging_accounts = await candidate_staging_accounts(staging, since)
        prod_accounts = await load_prod_accounts(prod)
        account_matches = build_account_matches(staging_accounts, prod_accounts)

        staging_payments = await load_payments(staging, since, "staging")
        existing_refs = await prod_payment_references(prod)
        payment_decisions = await classify_payments(
            staging_payments,
            existing_refs,
            args.verify_paystack,
            paystack_secret_key,
        )

        counts = await changed_table_counts(staging, since)
        media_rows = await media_report(staging, since)
        summary = summarize(account_matches, payment_decisions, counts, media_rows)

        write_csv(out_dir / "account_matches.csv", account_matches)
        write_csv(out_dir / "payment_decisions.csv", payment_decisions)
        write_csv(out_dir / "changed_table_counts.csv", counts)
        write_csv(out_dir / "media_rows.csv", media_rows)
        write_csv(out_dir / "summary.csv", summary, ["section", "metric", "count"])

        print(f"Cutoff UTC: {since.isoformat()}")
        print(f"Wrote: {out_dir / 'summary.csv'}")
        print(f"Wrote: {out_dir / 'account_matches.csv'}")
        print(f"Wrote: {out_dir / 'payment_decisions.csv'}")
        print(f"Wrote: {out_dir / 'changed_table_counts.csv'}")
        print(f"Wrote: {out_dir / 'media_rows.csv'}")
    finally:
        await staging.close()
        await prod.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Dry-run staging-to-prod migration report")
    parser.add_argument("--since", default="2026-04-22", help="Cutoff date/time, default: 2026-04-22")
    parser.add_argument("--timezone", default="Africa/Lagos", help="Timezone for date-only cutoff")
    parser.add_argument("--db-host", default="127.0.0.1", help="Host for exposed Postgres ports")
    parser.add_argument("--staging-db-env", default=".envs/staging/.env.database")
    parser.add_argument("--prod-db-env", default=".envs/prod/.env.database")
    parser.add_argument("--prod-app-env", default=".envs/prod/.env.app")
    parser.add_argument("--out-dir", default="reports/migration")
    parser.add_argument(
        "--verify-paystack",
        action="store_true",
        help="Verify candidate Paystack references against the prod Paystack API",
    )
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
