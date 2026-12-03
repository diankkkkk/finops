#!/usr/bin/env bash
# D11 gate — run every phase's story checks + the consolidated assertions and
# tally PASS/FAIL. Exit non-zero if anything fails. One command = demo-readiness.
set -uo pipefail
cd "$(dirname "$0")/.."
PASS=0; FAIL=0
for f in d1_story_checks d2_story_checks d3_story_checks d4_story_checks \
         d5_story_checks d6_story_checks d7_story_checks d8_story_checks \
         d9_story_checks d10_story_checks story_assertions; do
  OUT=$(python3 data/run_sql.py "data/sql/$f.sql" 2>&1)
  P=$(echo "$OUT" | grep -c "PASS"); F=$(echo "$OUT" | grep -c "FAIL")
  PASS=$((PASS+P)); FAIL=$((FAIL+F))
  printf "%-22s %3d PASS  %d FAIL\n" "$f" "$P" "$F"
done
echo "────────────────────────────────────────"
printf "TOTAL: %d PASS / %d FAIL\n" "$PASS" "$FAIL"
[ "$FAIL" -eq 0 ] && echo "✅ DEMO-READY" || { echo "❌ FAILURES PRESENT"; exit 1; }
