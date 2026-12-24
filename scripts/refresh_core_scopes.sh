#!/usr/bin/env bash
# Refresh the snapshot of Core's scope table that tests/unit/test_core_scopes.py reads.
set -euo pipefail
core="${RESANA_CORE:-/home/user/resana-core}"
dest="$(dirname "$0")/../apps/api/tests/data/core_scopes.py"
{
  printf '%s\n' "# A snapshot of resana_core/scopes.py (Resana Core v2, the stdlib-only table of the scopes every" \
    "# Platform API route needs). tests/unit/test_core_scopes.py holds this product's manifest to it;" \
    "# refresh with scripts/refresh_core_scopes.sh when Core changes."
  cat "$core/src/resana_core/scopes.py"
} > "$dest"
echo "refreshed from $(git -C "$core" rev-parse --short HEAD 2>/dev/null || echo unknown)"
