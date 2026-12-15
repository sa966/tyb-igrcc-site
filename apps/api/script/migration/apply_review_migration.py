#!/usr/bin/env python3
"""
Apply approved staging-to-prod migration decisions.

Default mode is dry-run. Use --apply to write production data.

The script only inserts or maps data. It does not delete rows, and it does not
overwrite existing prod account/profile fields for mapped accounts.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import asyncpg


STAGING_BASE_URL = "https://staging.tybigrcc.ng"
PROD_BASE_URL = "https://api.tybigrcc.ng"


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


def qident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def rewrite_url(value: Any) -> Any:
    if isinstance(value, str):
        return value.replace(STAGING_BASE_URL, PROD_BASE_URL)
    return value


def normalize_scalar(value: Any) -> Any:
    if isinstance(value, Decimal):
        return value
    return value


class Migrator:
    def __init__(self, staging: asyncpg.Connection, prod: asyncpg.Connection, apply: bool, cutoff: datetime):
        self.staging = staging
        self.prod = prod
        self.apply = apply
        self.cutoff = cutoff
        self.account_map: dict[str, str] = {}
        self.tee_time_map: dict[str, str] = {}
        self.round_map: dict[str, str] = {}
        self.tournament_map: dict[str, str] = {}
        self.team_map: dict[str, str] = {}
        self.reference_map: dict[tuple[str, str], str] = {}
        self.counts: Counter[str] = Counter()

    async def setup_log_tables(self) -> None:
        if not self.apply:
            return
        await self.prod.execute(
            """
            CREATE TABLE IF NOT EXISTS migration_account_map (
                staging_account_id uuid PRIMARY KEY,
                prod_account_id uuid NOT NULL,
                action text NOT NULL,
                reason text,
                created_at timestamptz DEFAULT now()
            )
            """
        )
        await self.prod.execute(
            """
            CREATE TABLE IF NOT EXISTS migration_apply_log (
                id bigserial PRIMARY KEY,
                table_name text NOT NULL,
                staging_id text,
                prod_id text,
                action text NOT NULL,
                reason text,
                created_at timestamptz DEFAULT now()
            )
            """
        )

    async def log(self, table: str, staging_id: Any, prod_id: Any, action: str, reason: str = "") -> None:
        self.counts[f"{table}.{action}"] += 1
        if not self.apply:
            return
        await self.prod.execute(
            """
            INSERT INTO migration_apply_log(table_name, staging_id, prod_id, action, reason)
            VALUES ($1, $2, $3, $4, $5)
            """,
            table,
            str(staging_id) if staging_id is not None else None,
            str(prod_id) if prod_id is not None else None,
            action,
            reason,
        )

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
        return bool(await self.prod.fetchval(f"SELECT EXISTS (SELECT 1 FROM {qident(table)} WHERE id = $1)", row_id))

    async def insert_row(
        self,
        table: str,
        row: dict[str, Any],
        *,
        preserve_id: bool = True,
        overrides: dict[str, Any] | None = None,
        drop_cols: set[str] | None = None,
    ) -> Any | None:
        overrides = overrides or {}
        drop_cols = drop_cols or set()
        prod_cols = set(await self.columns(self.prod, table))
        data = dict(row)
        data.update(overrides)
        if not preserve_id:
            data.pop("id", None)
        for col in list(data):
            if col not in prod_cols or col in drop_cols:
                data.pop(col, None)
        if not data:
            return None

        cols = list(data)
        values = [normalize_scalar(data[col]) for col in cols]
        placeholders = ", ".join(f"${idx}" for idx in range(1, len(values) + 1))
        column_sql = ", ".join(qident(col) for col in cols)
        returning = " RETURNING id" if "id" in prod_cols else ""
        query = f"INSERT INTO {qident(table)} ({column_sql}) VALUES ({placeholders}){returning}"
        if not self.apply:
            return row.get("id")
        try:
            inserted = await self.prod.fetchrow(query, *values)
            return inserted["id"] if inserted and "id" in inserted else row.get("id")
        except asyncpg.UniqueViolationError:
            return None

    async def load_rows_by_ids(self, table: str, ids: list[str]) -> list[dict[str, Any]]:
        if not ids:
            return []
        rows = await self.staging.fetch(f"SELECT * FROM {qident(table)} WHERE id = ANY($1::uuid[])", ids)
        return [dict(row) for row in rows]

    async def load_review(self, path: Path) -> tuple[list[str], list[str], dict[str, dict[str, str]]]:
        rows = read_csv(path)
        create_ids: list[str] = []
        map_ids: list[str] = []
        decisions: dict[str, dict[str, str]] = {}
        for row in rows:
            action = row.get("final_action") or row.get("approved_action")
            sid = row.get("staging_account_id")
            if not sid:
                continue
            decisions[sid] = row
            if action == "create_new":
                create_ids.append(sid)
            elif action == "map_existing" and row.get("final_prod_account_id"):
                self.account_map[sid] = row["final_prod_account_id"]
                map_ids.append(sid)
        return create_ids, map_ids, decisions

    async def apply_accounts(self, review_path: Path) -> None:
        create_ids, _map_ids, decisions = await self.load_review(review_path)
        await self.setup_log_tables()

        for sid, pid in self.account_map.items():
            reason = decisions.get(sid, {}).get("final_reason", "map_existing")
            if self.apply:
                await self.prod.execute(
                    """
                    INSERT INTO migration_account_map(staging_account_id, prod_account_id, action, reason)
                    VALUES ($1, $2, 'map_existing', $3)
                    ON CONFLICT (staging_account_id) DO UPDATE
                    SET prod_account_id = EXCLUDED.prod_account_id,
                        action = EXCLUDED.action,
                        reason = EXCLUDED.reason
                    """,
                    sid,
                    pid,
                    reason,
                )
            await self.log("accounts", sid, pid, "map_existing", reason)

        staging_accounts = await self.load_rows_by_ids("accounts", create_ids)
        for account in staging_accounts:
            sid = str(account["id"])
            existing = None
            if account.get("email"):
                existing = await self.prod.fetchval("SELECT id FROM accounts WHERE lower(email) = lower($1)", account["email"])
            if not existing and account.get("phone_number"):
                existing = await self.prod.fetchval("SELECT id FROM accounts WHERE phone_number = $1", account["phone_number"])
            if existing:
                self.account_map[sid] = str(existing)
                await self.log("accounts", sid, existing, "map_existing_on_conflict", "email_or_phone_exists_in_prod")
                continue

            row = dict(account)
            # Avoid tybid/username conflicts. Prod can assign/repair tybid later if needed.
            if row.get("tybid") and await self.prod.fetchval("SELECT EXISTS (SELECT 1 FROM accounts WHERE tybid = $1)", row["tybid"]):
                row["tybid"] = None
            if row.get("username") and await self.prod.fetchval("SELECT EXISTS (SELECT 1 FROM accounts WHERE username = $1)", row["username"]):
                row["username"] = None

            prod_id = await self.insert_row("accounts", row, preserve_id=False)
            if prod_id:
                self.account_map[sid] = str(prod_id)
                if self.apply:
                    await self.prod.execute(
                        """
                        INSERT INTO migration_account_map(staging_account_id, prod_account_id, action, reason)
                        VALUES ($1, $2, 'create_new', $3)
                        ON CONFLICT (staging_account_id) DO UPDATE
                        SET prod_account_id = EXCLUDED.prod_account_id,
                            action = EXCLUDED.action,
                            reason = EXCLUDED.reason
                        """,
                        sid,
                        prod_id,
                        decisions.get(sid, {}).get("final_reason", "create_new"),
                    )
                await self.log("accounts", sid, prod_id, "create_new", decisions.get(sid, {}).get("final_reason", "create_new"))
            else:
                await self.log("accounts", sid, None, "skip", "insert_conflict")

    async def migrate_golfers(self) -> None:
        rows = await self.staging.fetch(
            "SELECT * FROM golfers WHERE account_id = ANY($1::uuid[])",
            list(self.account_map),
        )
        for row in rows:
            data = dict(row)
            sid = str(data["account_id"])
            pid = self.account_map[sid]
            if await self.prod.fetchval("SELECT EXISTS (SELECT 1 FROM golfers WHERE account_id = $1)", pid):
                await self.log("golfers", data["id"], None, "skip", "prod_golfer_exists")
                continue
            inserted = await self.insert_row("golfers", data, preserve_id=False, overrides={"account_id": pid})
            await self.log("golfers", data["id"], inserted, "insert" if inserted else "skip", "mapped_account")

    async def migrate_media(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT *
            FROM media
            WHERE uploaded_by = ANY($1::uuid[])
              AND (created_at >= $2 OR updated_at >= $2 OR uploaded_at >= $2)
            """,
            list(self.account_map),
            self.cutoff,
        )
        for row in rows:
            data = dict(row)
            if await self.exists_by_id("media", data["id"]):
                await self.log("media", data["id"], data["id"], "skip", "exists")
                continue
            sid = str(data.get("uploaded_by")) if data.get("uploaded_by") else None
            overrides = {
                "uploaded_by": self.account_map.get(sid) if sid else None,
                "file_url": rewrite_url(data.get("file_url")),
                "thumbnail_url": rewrite_url(data.get("thumbnail_url")),
            }
            inserted = await self.insert_row("media", data, preserve_id=True, overrides=overrides)
            await self.log("media", data["id"], inserted, "insert" if inserted else "skip", "url_rewritten")

        gallery_rows = await self.staging.fetch(
            """
            SELECT ag.*
            FROM account_gallery ag
            JOIN media m ON m.id = ag.media_id
            WHERE ag.account_id = ANY($1::uuid[])
               OR m.uploaded_by = ANY($1::uuid[])
            """,
            list(self.account_map),
        )
        for row in gallery_rows:
            data = dict(row)
            if await self.exists_by_id("account_gallery", data["id"]):
                await self.log("account_gallery", data["id"], data["id"], "skip", "exists")
                continue
            sid = str(data["account_id"])
            if sid not in self.account_map:
                await self.log("account_gallery", data["id"], None, "skip", "account_not_mapped")
                continue
            inserted = await self.insert_row("account_gallery", data, preserve_id=True, overrides={"account_id": self.account_map[sid]})
            await self.log("account_gallery", data["id"], inserted, "insert" if inserted else "skip", "mapped_account")

    async def migrate_account_connections(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT *
            FROM account_connections
            WHERE account_id = ANY($1::uuid[])
              AND friend_id = ANY($1::uuid[])
            """,
            list(self.account_map),
        )
        for row in rows:
            data = dict(row)
            account_id = self.account_map.get(str(data["account_id"]))
            friend_id = self.account_map.get(str(data["friend_id"]))
            if not account_id or not friend_id:
                await self.log("account_connections", data["id"], None, "skip", "unmapped_side")
                continue
            exists = await self.prod.fetchval(
                "SELECT EXISTS (SELECT 1 FROM account_connections WHERE account_id = $1 AND friend_id = $2)",
                account_id,
                friend_id,
            )
            if exists:
                await self.log("account_connections", data["id"], None, "skip", "connection_exists")
                continue
            inserted = await self.insert_row(
                "account_connections",
                data,
                preserve_id=True,
                overrides={"account_id": account_id, "friend_id": friend_id},
            )
            await self.log("account_connections", data["id"], inserted, "insert" if inserted else "skip", "mapped_both_accounts")

    async def ensure_tee_time(self, tee_time_id: Any) -> str | None:
        sid = str(tee_time_id)
        if sid in self.tee_time_map:
            return self.tee_time_map[sid]
        row = await self.staging.fetchrow("SELECT * FROM tee_times WHERE id = $1", tee_time_id)
        if not row:
            return None
        data = dict(row)
        existing = await self.prod.fetchval(
            "SELECT id FROM tee_times WHERE tee_date = $1 AND tee_time = $2",
            data["tee_date"],
            data["tee_time"],
        )
        if existing:
            self.tee_time_map[sid] = str(existing)
            return str(existing)
        inserted = await self.insert_row("tee_times", data, preserve_id=True)
        if inserted:
            self.tee_time_map[sid] = str(inserted)
            await self.log("tee_times", tee_time_id, inserted, "insert", "needed_for_booking")
            return str(inserted)
        await self.log("tee_times", tee_time_id, None, "skip", "insert_conflict")
        return None

    async def ensure_reference(
        self,
        table: str,
        ref_id: Any,
        *,
        unique_col: str | None = None,
        overrides: dict[str, Any] | None = None,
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
            await self.log(table, ref_id, None, "skip", "reference_missing_in_staging")
            return None
        data = dict(row)
        if unique_col and data.get(unique_col):
            existing = await self.prod.fetchval(
                f"SELECT id FROM {qident(table)} WHERE {qident(unique_col)} = $1",
                data[unique_col],
            )
            if existing:
                self.reference_map[key] = str(existing)
                await self.log(table, ref_id, existing, "map_existing", f"{unique_col}_exists")
                return str(existing)
        merged_overrides = dict(overrides or {})
        if "created_by" in data and data.get("created_by"):
            merged_overrides["created_by"] = self.account_map.get(str(data["created_by"]))
        inserted = await self.insert_row(table, data, preserve_id=True, overrides=merged_overrides)
        if inserted:
            self.reference_map[key] = str(inserted)
            await self.log(table, ref_id, inserted, "insert", "needed_reference")
            return str(inserted)
        await self.log(table, ref_id, None, "skip", "reference_insert_conflict")
        return None

    async def migrate_tee_time_bookings(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT *
            FROM tee_time_bookings
            WHERE account_id = ANY($1::uuid[])
              AND (created_at >= $2 OR updated_at >= $2 OR booking_date >= $2)
            """,
            list(self.account_map),
            self.cutoff,
        )
        for row in rows:
            data = dict(row)
            if await self.exists_by_id("tee_time_bookings", data["id"]):
                await self.log("tee_time_bookings", data["id"], data["id"], "skip", "exists")
                continue
            if data.get("booking_reference") and await self.prod.fetchval(
                "SELECT EXISTS (SELECT 1 FROM tee_time_bookings WHERE booking_reference = $1)",
                data["booking_reference"],
            ):
                await self.log("tee_time_bookings", data["id"], None, "skip", "booking_reference_exists")
                continue
            prod_tee_time_id = await self.ensure_tee_time(data["tee_time_id"])
            prod_account_id = self.account_map.get(str(data["account_id"]))
            if not prod_tee_time_id or not prod_account_id:
                await self.log("tee_time_bookings", data["id"], None, "skip", "missing_parent")
                continue
            inserted = await self.insert_row(
                "tee_time_bookings",
                data,
                preserve_id=True,
                overrides={
                    "tee_time_id": prod_tee_time_id,
                    "account_id": prod_account_id,
                    "payment_id": None,
                },
            )
            reason = "mapped_account_payment_nullified" if data.get("payment_id") else "mapped_account"
            await self.log("tee_time_bookings", data["id"], inserted, "insert" if inserted else "skip", reason)

    async def migrate_memberships(self) -> None:
        rows = await self.staging.fetch(
            """
            SELECT *
            FROM account_memberships
            WHERE account_id = ANY($1::uuid[])
              AND (created_at >= $2 OR updated_at >= $2)
            """,
            list(self.account_map),
            self.cutoff,
        )
        for row in rows:
            data = dict(row)
            if data.get("payment_id"):
                await self.log("account_memberships", data["id"], None, "skip", "payment_not_migrated")
                continue
            prod_account_id = self.account_map.get(str(data["account_id"]))
            membership_plan_id = await self.ensure_reference(
                "membership_plans",
                data.get("membership_plan_id"),
                unique_col="plan_name",
            )
            if not membership_plan_id:
                await self.log("account_memberships", data["id"], None, "skip", "membership_plan_missing")
                continue
            exists = await self.prod.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM account_memberships
                    WHERE account_id = $1
                      AND membership_plan_id = $2
                      AND start_date = $3
                      AND end_date = $4
                )
                """,
                prod_account_id,
                membership_plan_id,
                data["start_date"],
                data["end_date"],
            )
            if exists:
                await self.log("account_memberships", data["id"], None, "skip", "membership_exists")
                continue
            inserted = await self.insert_row(
                "account_memberships",
                data,
                preserve_id=True,
                overrides={
                    "account_id": prod_account_id,
                    "membership_plan_id": membership_plan_id,
                    "payment_id": None,
                },
            )
            await self.log("account_memberships", data["id"], inserted, "insert" if inserted else "skip", "no_payment")

    async def ensure_round(self, round_id: Any) -> str | None:
        sid = str(round_id)
        if sid in self.round_map:
            return self.round_map[sid]
        row = await self.staging.fetchrow("SELECT * FROM rounds WHERE id = $1", round_id)
        if not row:
            return None
        data = dict(row)
        if await self.exists_by_id("rounds", data["id"]):
            self.round_map[sid] = sid
            return sid
        game_format_id = await self.ensure_reference("game_formats", data.get("game_format_id"), unique_col="name")
        scorecard_id = await self.ensure_reference("scorecards", data.get("scorecard_id"), unique_col="name")
        if not game_format_id or not scorecard_id:
            await self.log("rounds", round_id, None, "skip", "missing_game_format_or_scorecard")
            return None
        created_by = self.account_map.get(str(data["created_by"])) if data.get("created_by") else None
        inserted = await self.insert_row(
            "rounds",
            data,
            preserve_id=True,
            overrides={
                "created_by": created_by,
                "game_format_id": game_format_id,
                "scorecard_id": scorecard_id,
            },
        )
        if inserted:
            self.round_map[sid] = str(inserted)
            await self.log("rounds", round_id, inserted, "insert", "needed_for_round_data")
            return str(inserted)
        await self.log("rounds", round_id, None, "skip", "insert_conflict_or_missing_reference")
        return None

    async def migrate_round_data(self) -> None:
        participant_rows = await self.staging.fetch(
            """
            SELECT *
            FROM round_participants
            WHERE account_id = ANY($1::uuid[])
              AND (created_at >= $2 OR updated_at >= $2 OR joined_at >= $2)
            """,
            list(self.account_map),
            self.cutoff,
        )
        for row in participant_rows:
            data = dict(row)
            prod_round_id = await self.ensure_round(data["round_id"])
            prod_account_id = self.account_map.get(str(data["account_id"]))
            tee_box_id = await self.ensure_reference("tee_boxes", data.get("tee_box_id"), unique_col="name") if data.get("tee_box_id") else None
            if not prod_round_id or not prod_account_id:
                await self.log("round_participants", data["id"], None, "skip", "missing_parent")
                continue
            exists = await self.prod.fetchval(
                "SELECT EXISTS (SELECT 1 FROM round_participants WHERE round_id = $1 AND account_id = $2)",
                prod_round_id,
                prod_account_id,
            )
            if exists:
                await self.log("round_participants", data["id"], None, "skip", "participant_exists")
                continue
            inserted = await self.insert_row(
                "round_participants",
                data,
                preserve_id=True,
                overrides={
                    "round_id": prod_round_id,
                    "account_id": prod_account_id,
                    "tee_box_id": tee_box_id,
                    "payment_id": None,
                },
            )
            await self.log("round_participants", data["id"], inserted, "insert" if inserted else "skip", "mapped_account_payment_nullified")

        score_rows = await self.staging.fetch(
            """
            SELECT *
            FROM round_scores
            WHERE account_id = ANY($1::uuid[])
              AND (created_at >= $2 OR updated_at >= $2)
            """,
            list(self.account_map),
            self.cutoff,
        )
        for row in score_rows:
            data = dict(row)
            prod_round_id = await self.ensure_round(data["round_id"])
            prod_account_id = self.account_map.get(str(data["account_id"]))
            entered_by = self.account_map.get(str(data["entered_by"])) if data.get("entered_by") else None
            tee_box_id = await self.ensure_reference("tee_boxes", data.get("tee_box_id"), unique_col="name") if data.get("tee_box_id") else None
            if not prod_round_id or not prod_account_id:
                await self.log("round_scores", data["id"], None, "skip", "missing_parent")
                continue
            exists = await self.prod.fetchval(
                """
                SELECT EXISTS (
                    SELECT 1 FROM round_scores
                    WHERE round_id = $1 AND account_id = $2 AND hole_number = $3
                )
                """,
                prod_round_id,
                prod_account_id,
                data["hole_number"],
            )
            if exists:
                await self.log("round_scores", data["id"], None, "skip", "score_exists")
                continue
            inserted = await self.insert_row(
                "round_scores",
                data,
                preserve_id=True,
                overrides={
                    "round_id": prod_round_id,
                    "account_id": prod_account_id,
                    "entered_by": entered_by,
                    "tee_box_id": tee_box_id,
                },
            )
            await self.log("round_scores", data["id"], inserted, "insert" if inserted else "skip", "mapped_account")

    async def migrate_all(self, review_path: Path) -> None:
        await self.apply_accounts(review_path)
        await self.migrate_golfers()
        await self.migrate_media()
        await self.migrate_account_connections()
        await self.migrate_tee_time_bookings()
        await self.migrate_memberships()
        await self.migrate_round_data()


async def run(args: argparse.Namespace) -> None:
    cutoff = datetime.fromisoformat(args.cutoff)
    staging_env = load_env_file(Path(args.staging_db_env))
    prod_env = load_env_file(Path(args.prod_db_env))
    staging = await connect(database_dsn(staging_env, args.db_host))
    prod = await connect(database_dsn(prod_env, args.db_host))
    migrator = Migrator(staging, prod, args.apply, cutoff)
    try:
        if args.apply:
            async with prod.transaction():
                await migrator.migrate_all(Path(args.review_file))
        else:
            await migrator.migrate_all(Path(args.review_file))
    finally:
        await staging.close()
        await prod.close()

    print("Mode:", "APPLY" if args.apply else "DRY-RUN")
    for key, value in sorted(migrator.counts.items()):
        print(f"{key}: {value}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Apply reviewed staging-to-prod migration")
    parser.add_argument("--review-file", default="reports/migration-review/account_review_final.csv")
    parser.add_argument("--staging-db-env", default=".envs/staging/.env.database")
    parser.add_argument("--prod-db-env", default=".envs/prod/.env.database")
    parser.add_argument("--db-host", default="127.0.0.1")
    parser.add_argument("--cutoff", default="2026-05-22T00:00:00+00:00")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
