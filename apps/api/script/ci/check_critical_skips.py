#!/usr/bin/env python3
from __future__ import annotations

import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path


DEFAULT_CRITICAL_PATTERNS = [
    "tests.payment.webhook.",
    "tests.websocket.",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--junit", required=True, help="Path to junit xml report")
    parser.add_argument(
        "--critical-pattern",
        action="append",
        dest="patterns",
        default=[],
        help="Critical path substring; fail when skipped test case matches",
    )
    args = parser.parse_args()

    report = Path(args.junit)
    if not report.exists():
        print(f"❌ JUnit report not found: {report}")
        return 2

    patterns = args.patterns or DEFAULT_CRITICAL_PATTERNS

    tree = ET.parse(report)
    root = tree.getroot()
    skipped_critical: list[str] = []

    for tc in root.iter("testcase"):
        has_skipped = tc.find("skipped") is not None
        if not has_skipped:
            continue
        classname = tc.attrib.get("classname", "")
        name = tc.attrib.get("name", "")
        skipped_node = tc.find("skipped")
        skipped_text = (skipped_node.text or "") if skipped_node is not None else ""
        marker = f"{classname}::{name}::{skipped_text}"
        if any(p in marker for p in patterns):
            skipped_critical.append(marker)

    if skipped_critical:
        print("❌ Critical test suites contain skipped tests:")
        for item in skipped_critical:
            print(f" - {item}")
        return 1

    print("✅ No skipped tests in critical suites")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
