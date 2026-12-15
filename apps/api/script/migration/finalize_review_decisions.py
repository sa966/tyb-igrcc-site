#!/usr/bin/env python3
"""
Finalize enhanced account review decisions into an apply-ready CSV.

This applies conservative incident-specific rules:
- keep exact/proposed prod mappings
- keep skips
- do not create staging-only accounts created before the incident cutoff
- create post-cutoff accounts with contact details
- create post-cutoff no-contact accounts only when there is meaningful related activity
- skip remaining low-evidence/suspicious rows
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any


def parse_dt(value: str) -> datetime | None:
    try:
        return datetime.fromisoformat(value)
    except Exception:
        return None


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


def has_contact(row: dict[str, str]) -> bool:
    return bool((row.get("staging_email") or "").strip() or (row.get("staging_phone") or "").strip())


def final_decision(row: dict[str, str], cutoff: datetime) -> tuple[str, str, str]:
    enhanced = row.get("enhanced_action") or row.get("recommended_action")
    enhanced_prod_id = row.get("enhanced_prod_account_id") or row.get("approved_prod_account_id")
    enhanced_reason = row.get("enhanced_reason") or row.get("recommended_reason") or ""
    recommended_reason = row.get("recommended_reason") or ""
    created_at = parse_dt(row.get("staging_created_at", ""))
    score = int(row.get("activity_score") or 0)

    if enhanced == "map_existing" and enhanced_prod_id:
        return "map_existing", enhanced_prod_id, f"final_keep_mapping:{enhanced_reason}"
    if enhanced == "skip":
        return "skip", "", f"final_keep_skip:{enhanced_reason}"
    if created_at and created_at < cutoff:
        return "skip", "", "final_skip_staging_only_before_incident_cutoff"

    combined_reason = f"{enhanced_reason} {recommended_reason}"
    if enhanced_reason in {"suspicious_email_domain", "test_domain", "test_email_prefix", "test_name_prefix"}:
        return "skip", "", f"final_skip_suspicious:{enhanced_reason}"
    if "suspect" in combined_reason or "generic" in combined_reason:
        return "skip", "", f"final_skip_suspect:{combined_reason.strip()}"

    if has_contact(row):
        if score >= 1:
            return "create_new", "", f"final_create_contact_present_score_{score}"
        return "skip", "", "final_skip_contact_present_but_no_activity"

    if score >= 4:
        return "create_new", "", f"final_create_no_contact_but_activity_score_{score}"

    return "skip", "", f"final_skip_low_evidence_score_{score}"


def main() -> None:
    parser = argparse.ArgumentParser(description="Finalize migration account review decisions")
    parser.add_argument("--input", default="reports/migration-review/account_review_enhanced.csv")
    parser.add_argument("--output", default="reports/migration-review/account_review_final.csv")
    parser.add_argument("--cutoff", default="2026-05-22T00:00:00+00:00")
    args = parser.parse_args()

    cutoff = parse_dt(args.cutoff)
    if cutoff is None:
        raise ValueError(f"Invalid cutoff: {args.cutoff}")

    rows = read_csv(Path(args.input))
    output_rows: list[dict[str, Any]] = []
    for row in rows:
        action, prod_id, reason = final_decision(row, cutoff)
        output_rows.append(
            {
                **row,
                "final_action": action,
                "final_prod_account_id": prod_id,
                "final_reason": reason,
                "approved_action": action,
                "approved_prod_account_id": prod_id,
            }
        )

    write_csv(Path(args.output), output_rows)
    print(f"Wrote: {args.output}")
    print(f"Final actions: {dict(Counter(row['final_action'] for row in output_rows))}")


if __name__ == "__main__":
    main()
