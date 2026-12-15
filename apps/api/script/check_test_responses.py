#!/usr/bin/env python3
"""Script to check test response files for 2XX and 5XX codes."""
import json
from pathlib import Path
from collections import defaultdict

def check_module_responses(module_name):
    """Check response files for a module."""
    test_dir = Path(f"tests/{module_name}")
    if not test_dir.exists():
        return None
    
    status_codes = defaultdict(list)
    
    # Find all response JSON files
    for response_file in test_dir.rglob("response/*.json"):
        status_code = response_file.stem
        try:
            code = int(status_code)
            status_codes[code].append(str(response_file.relative_to(test_dir)))
        except ValueError:
            continue
    
    return status_codes

def main():
    """Main function."""
    modules = [
        "messaging", "tee_box", "websocket", "collection", "media",
        "payment", "round", "scorecard", "tee_time", "tournament",
        "account", "authentication", "dashboard", "membership"
    ]
    
    print("=" * 80)
    print("TEST RESPONSE FILE ANALYSIS")
    print("=" * 80)
    
    for module in modules:
        print(f"\n📦 Module: {module}")
        print("-" * 80)
        
        status_codes = check_module_responses(module)
        if status_codes is None:
            print("  ⚠️  No test directory found")
            continue
        
        if not status_codes:
            print("  ⚠️  No response files found")
            continue
        
        # Check for 2XX
        success_codes = [code for code in status_codes.keys() if 200 <= code < 300]
        error_codes = [code for code in status_codes.keys() if 500 <= code < 600]
        
        print(f"  ✅ 2XX responses: {len(success_codes)} ({', '.join(map(str, sorted(success_codes)))})")
        if error_codes:
            print(f"  ❌ 5XX responses: {len(error_codes)} ({', '.join(map(str, sorted(error_codes)))})")
            for code in sorted(error_codes):
                print(f"     Files with {code}:")
                for file in status_codes[code][:5]:  # Show first 5
                    print(f"       - {file}")
                if len(status_codes[code]) > 5:
                    print(f"       ... and {len(status_codes[code]) - 5} more")
        else:
            print(f"  ✅ No 5XX responses found")
        
        # Show all status codes
        all_codes = sorted(status_codes.keys())
        print(f"  📊 All status codes: {', '.join(map(str, all_codes))}")

if __name__ == "__main__":
    main()



