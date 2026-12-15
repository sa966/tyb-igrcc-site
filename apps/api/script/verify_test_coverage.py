#!/usr/bin/env python3
"""Script to verify test coverage for all endpoints."""
import re
from pathlib import Path
from collections import defaultdict

# Map of module names to their router files
MODULE_ROUTERS = {
    "messaging": "src/modules/messaging/router.py",
    "tee_box": "src/modules/tee_box/router.py",
    "websocket": "src/modules/websocket/router.py",
    "collection": "src/modules/collection/router.py",
    "media": "src/modules/media/router.py",
    "payment": "src/modules/payment/router.py",
    "round": "src/modules/round/router.py",
    "scorecard": "src/modules/scorecard/router.py",
    "tee_time": "src/modules/tee_time/router.py",
    "tournament": "src/modules/tournament/router.py",
    "account": "src/modules/account/router.py",
    "authentication": "src/modules/authentication/router.py",
    "dashboard": "src/modules/dashboard/router.py",
    "membership": "src/modules/membership/router.py",
}

def extract_endpoints(router_file):
    """Extract endpoints from router file."""
    path = Path(router_file)
    if not path.exists():
        return []
    
    endpoints = []
    content = path.read_text()
    
    # Match @router.method("path")
    pattern = r'@\w+\.(get|post|put|delete|patch|websocket)\("([^"]+)"'
    matches = re.findall(pattern, content)
    
    for method, path_pattern in matches:
        # Clean up path pattern
        path_pattern = path_pattern.rstrip('/')
        endpoints.append((method.upper(), path_pattern))
    
    return endpoints

def find_test_files(module_name):
    """Find test files for a module."""
    test_dir = Path(f"tests/{module_name}")
    if not test_dir.exists():
        return []
    
    test_files = []
    for test_file in test_dir.rglob("test_*.py"):
        test_files.append(test_file)
    
    return test_files

def main():
    """Main function to verify coverage."""
    print("=" * 80)
    print("TEST COVERAGE VERIFICATION")
    print("=" * 80)
    
    for module_name, router_file in MODULE_ROUTERS.items():
        print(f"\n📦 Module: {module_name}")
        print("-" * 80)
        
        endpoints = extract_endpoints(router_file)
        test_files = find_test_files(module_name)
        
        print(f"  Endpoints found: {len(endpoints)}")
        print(f"  Test files found: {len(test_files)}")
        
        if endpoints:
            print("\n  Endpoints:")
            for method, path in endpoints:
                print(f"    {method:6} {path}")
        
        if test_files:
            print("\n  Test files:")
            for test_file in test_files:
                print(f"    {test_file.relative_to('tests')}")

if __name__ == "__main__":
    main()



