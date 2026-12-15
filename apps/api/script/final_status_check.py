#!/usr/bin/env python3
"""Final status check for all test modules."""
import json
from pathlib import Path
from collections import defaultdict

def check_module_status(module_name):
    """Check status for a module."""
    test_dir = Path(f"tests/{module_name}")
    if not test_dir.exists():
        return None

    status_codes = defaultdict(list)
    total_files = 0

    # Find all response JSON files
    for response_file in test_dir.rglob("response/*.json"):
        total_files += 1
        status_code = response_file.stem
        try:
            code = int(status_code)
            status_codes[code].append(str(response_file.relative_to(test_dir)))
        except ValueError:
            continue

    # Check for 2XX and 5XX
    success_codes = [code for code in status_codes.keys() if 200 <= code < 300]
    error_codes = [code for code in status_codes.keys() if 500 <= code < 600]

    return {
        'total_files': total_files,
        'success_count': len(success_codes),
        'error_count': len(error_codes),
        'has_2xx': len(success_codes) > 0,
        'has_5xx': len(error_codes) > 0
    }

def main():
    """Main function."""
    modules = [
        "account", "authentication", "dashboard", "payment", "round", "scorecard",
        "tournament", "membership", "tee_time", "tee_box", "messaging", "websocket",
        "collection", "media"
    ]

    print("=" * 80)
    print("FINAL TEST STATUS SUMMARY")
    print("=" * 80)

    total_modules = len(modules)
    modules_with_2xx = 0
    modules_with_5xx = 0
    modules_with_response_files = 0

    for module in modules:
        status = check_module_status(module)
        if status is None:
            print(f"❌ {module:15} No test directory")
            continue

        modules_with_response_files += 1

        if status['has_2xx']:
            modules_with_2xx += 1
            status_icon = "✅"
        else:
            status_icon = "❌"

        if status['has_5xx']:
            modules_with_5xx += 1
            status_icon = "❌"
            error_note = f" (HAS {status['error_count']} 5XX ERRORS)"
        else:
            error_note = ""

        print(f"{status_icon} {module:15} {status['total_files']:2} files | {status['success_count']} 2XX | {status['error_count']} 5XX{error_note}")

    print("-" * 80)
    print(f"📊 Summary: {modules_with_2xx}/{total_modules} modules have 2XX responses")
    print(f"❌ Issues: {modules_with_5xx} modules have 5XX errors")
    print(f"📁 Coverage: {modules_with_response_files}/{total_modules} modules have response files")

if __name__ == "__main__":
    main()



