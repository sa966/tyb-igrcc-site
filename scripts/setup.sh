#!/usr/bin/env bash
set -euo pipefail

echo "==> TYB monorepo setup"

# 1. Install JS workspace deps + build internal packages
if command -v pnpm >/dev/null 2>&1; then
  echo "==> pnpm install"
  pnpm install
else
  echo "!! pnpm not found — install it first: https://pnpm.io/installation"
  exit 1
fi

# 2. Backend: create Python virtualenv + install with poetry
if command -v poetry >/dev/null 2>&1; then
  echo "==> Backend setup (apps/api)"
  (cd apps/api && poetry env use python3 && poetry install)
else
  echo "!! poetry not found — the API in apps/api needs poetry. Install: https://python-poetry.org/"
  echo "   (Or run apps/api via docker compose as documented in apps/api/README.md)"
fi

echo "==> Done. See README.md for the full quick-start."
