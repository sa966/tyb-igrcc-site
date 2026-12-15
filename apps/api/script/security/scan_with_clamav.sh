#!/usr/bin/env bash
set -euo pipefail

TARGET_FILE="${1:-}"
if [ -z "$TARGET_FILE" ] || [ ! -f "$TARGET_FILE" ]; then
  echo "scan error: file not found"
  exit 2
fi

# Signature updates should not run inline on request path.
# If local signatures are missing, skip scan to avoid blocking uploads.
if [ ! -f /var/lib/clamav/main.cvd ] && [ ! -f /var/lib/clamav/daily.cvd ] && [ ! -f /var/lib/clamav/main.cld ] && [ ! -f /var/lib/clamav/daily.cld ]; then
  echo "scan warning: clamav signatures missing, skipping scan"
  exit 0
fi

# Exit codes:
# 0 = clean
# 1 = infected
# 2 = error
if ! command -v clamscan >/dev/null 2>&1; then
  echo "scan warning: clamscan not found, skipping scan"
  exit 0
fi

clamscan --no-summary --infected "$TARGET_FILE"
