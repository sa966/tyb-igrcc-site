#!/usr/bin/env python3
"""
Build curated review files from staging-to-prod migration reports.

This is an offline step: it reads CSVs emitted by staging_to_prod_report.py and
classifies rows into actions that can later be consumed by an apply script.
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
from pathlib import Path
from typing import Any


NOISE_EMAIL_EXACT = {
    "test@example.com",
    "test@gmail.com",
}

NOISE_EMAIL_DOMAINS = {
    "tybgolf.local",
    "cloudtestlabaccounts.com",
    "example.com",
}

NOISE_NAME_PREFIXES = (
    "guest player",
    "test ",
    "tester ",
    "net tester",
    "net177",
    "participant",
    "player 1",
    "player 2",
)

SUSPECT_NAME_PARTS = (
    " player",
    "guest",
    "marshal",
    "testy",
    " t bag",
    "net ",
    "hordun",
)


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def email_domain(email: str) -> str:
    if "@" not in email:
        return ""
    return email.rsplit("@", 1)[1].lower()


def is_obvious_noise(row: dict[str, str]) -> tuple[bool, str]:
    email = (row.get("staging_email") or "").strip().lower()
    name = " ".join((row.get("staging_name") or "").lower().split())
    tybid = (row.get("staging_tybid") or "").strip().lower()

    if email in NOISE_EMAIL_EXACT:
        return True, "known_test_email"
    if email_domain(email) in NOISE_EMAIL_DOMAINS:
        return True, f"noise_email_domain_{email_domain(email)}"
    if tybid.startswith("dg/"):
        return True, "dev_guest_tybid"
    if any(name.startswith(prefix) for prefix in NOISE_NAME_PREFIXES):
        return True, "noise_name_prefix"
    if email.startswith(("test", "tester")):
        return True, "noise_email_prefix"
    return False, ""


def has_contact(row: dict[str, str]) -> bool:
    return bool((row.get("staging_email") or "").strip() or (row.get("staging_phone") or "").strip())


def parse_dt(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def is_suspect_new_account(row: dict[str, str]) -> tuple[bool, str]:
    email = (row.get("staging_email") or "").strip().lower()
    name = " ".join((row.get("staging_name") or "").lower().split())
    if any(part in f" {name}" for part in SUSPECT_NAME_PARTS):
        return True, "suspect_generic_test_or_guest_name"
    if "+" in email and ("test" in email or "peteradeshina" in email):
        return True, "suspect_plus_address_test_account"
    return False, ""


def account_action(row: dict[str, str], review_since: datetime | None = None) -> tuple[str, str]:
    is_noise, noise_reason = is_obvious_noise(row)
    if is_noise:
        return "skip", noise_reason

    status = row.get("match_status")
    confidence = row.get("confidence")
    if status == "matched" and row.get("prod_account_id"):
        return "map_existing", f"{row.get('match_reason')}_{confidence}"
    if status == "ambiguous":
        return "review", row.get("match_reason") or "ambiguous_match"
    if status == "new_account":
        created_at = parse_dt(row.get("staging_created_at") or "")
        if review_since and created_at and created_at < review_since:
            return "review", "new_account_created_before_review_cutoff"
        is_suspect, suspect_reason = is_suspect_new_account(row)
        if is_suspect:
            return "review", suspect_reason
        if has_contact(row):
            return "create_new", "new_account_has_email_or_phone"
        return "review", "new_account_without_email_or_phone"
    return "review", "unclassified_account"


def build_account_review(source: Path, output: Path, review_since: datetime | None = None) -> None:
    rows = read_csv(source)
    output_rows: list[dict[str, Any]] = []
    for row in rows:
        action, reason = account_action(row, review_since)
        output_rows.append(
            {
                **row,
                "recommended_action": action,
                "recommended_reason": reason,
                "approved_action": action if action in {"skip", "map_existing"} else "",
                "approved_prod_account_id": row.get("prod_account_id") if action == "map_existing" else "",
                "review_note": "",
            }
        )

    fields = [
        "recommended_action",
        "recommended_reason",
        "approved_action",
        "approved_prod_account_id",
        "review_note",
        "staging_account_id",
        "prod_account_id",
        "match_status",
        "match_reason",
        "confidence",
        "staging_name",
        "prod_name",
        "staging_email",
        "prod_email",
        "staging_phone",
        "prod_phone",
        "staging_tybid",
        "prod_tybid",
        "staging_created_at",
        "staging_updated_at",
    ]
    write_csv(output, output_rows, fields)


def payment_action(row: dict[str, str]) -> tuple[str, str]:
    decision = row.get("decision")
    reason = row.get("reason") or ""
    status = (row.get("status") or "").lower()
    if decision == "skip_non_success":
        return "skip", "not_successful_payment"
    if reason == "paystack_verify_inconclusive_http_400" and status == "success":
        return "skip", "not_found_with_prod_paystack_key_likely_test"
    if decision == "migrate":
        return "migrate", reason
    return "review", reason or "unclassified_payment"


def build_payment_review(source: Path, output: Path) -> None:
    rows = read_csv(source)
    output_rows: list[dict[str, Any]] = []
    for row in rows:
        action, reason = payment_action(row)
        output_rows.append(
            {
                **row,
                "recommended_action": action,
                "recommended_reason": reason,
                "approved_action": action if action == "skip" else "",
                "review_note": "",
            }
        )

    fields = [
        "recommended_action",
        "recommended_reason",
        "approved_action",
        "review_note",
        "staging_payment_id",
        "reference",
        "decision",
        "reason",
        "amount",
        "currency",
        "status",
        "gateway_name",
        "payment_type_code",
        "gateway_domain",
        "gateway_status",
        "verified_domain",
        "verified_status",
        "created_by",
        "paid_at",
        "created_at",
    ]
    write_csv(output, output_rows, fields)


def summarize(path: Path, action_field: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in read_csv(path):
        action = row.get(action_field) or "(blank)"
        counts[action] = counts.get(action, 0) + 1
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description="Build migration review CSVs")
    parser.add_argument("--report-dir", default="reports/migration-paystack")
    parser.add_argument("--out-dir", default="reports/migration-review")
    parser.add_argument("--since", default="2026-05-22T00:00:00+00:00")
    args = parser.parse_args()

    report_dir = Path(args.report_dir)
    out_dir = Path(args.out_dir)
    account_out = out_dir / "account_review.csv"
    payment_out = out_dir / "payment_review.csv"

    review_since = parse_dt(args.since)
    build_account_review(report_dir / "account_matches.csv", account_out, review_since)
    build_payment_review(report_dir / "payment_decisions.csv", payment_out)

    print(f"Wrote: {account_out}")
    print(f"Wrote: {payment_out}")
    print(f"Account recommended actions: {summarize(account_out, 'recommended_action')}")
    print(f"Payment recommended actions: {summarize(payment_out, 'recommended_action')}")


if __name__ == "__main__":
    main()
