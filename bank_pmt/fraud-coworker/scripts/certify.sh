#!/usr/bin/env bash
# One command from a clean checkout to a certified deploy (2026-11-03): deploy HEAD, restart the app, every gate with
# its plants at that one SHA, reset, preflight, kit certification. "Certified" means the deployed SHA passed this.
# Usage: scripts/certify.sh [-t governed] [-p fins-demo]
# Order (the lessons of 11/02): T4, then segment_metrics_eval (T4L traces the champion T4 run), then a reset (the
# proposal drafts from it), then T4L T4P T2 T5 T1, and T7 last (it scans what the others wrote). Each plant must fail
# before its real run counts. T1 is a recorded trade-off on this workspace: its real run is reported, not required,
# and a kit failure is accepted only when it is that trade-off alone (scripts/kit_tradeoff_only.py).
set -uo pipefail
TARGET=governed; PROFILE=fins-demo
while [ $# -gt 0 ]; do case $1 in -t) TARGET=$2; shift 2 ;; -p) PROFILE=$2; shift 2 ;; *) echo "usage: $0 [-t T] [-p P]" >&2; exit 2 ;; esac; done
cd "$(dirname "$0")/.."
[ -z "$(git status --porcelain --untracked-files=no)" ] || { echo "certify: commit first (the evidence names one SHA)" >&2; exit 2; }
SHA=$(git rev-parse HEAD); LOG=/tmp/certify-$TARGET-${SHA:0:7}; mkdir -p "$LOG"
PY=${PYTHON:-.venv/bin/python}
B() { databricks bundle "$@" -t "$TARGET" -p "$PROFILE"; }
step() { echo "== $*"; }
fail=0

step "deploy ${SHA:0:7}"
B deploy >"$LOG/deploy.log" 2>&1 || { echo "deploy failed: $LOG/deploy.log"; exit 1; }
git checkout -- app/package.json app/bun.lock 2>/dev/null  # apx build bumps them; never part of the evidence
B run demo_app >"$LOG/app.log" 2>&1 || { echo "app start failed: $LOG/app.log"; exit 1; }
CAT=$(databricks bundle validate -t "$TARGET" -p "$PROFILE" -o json 2>/dev/null | python3 -c 'import json,sys; print(json.load(sys.stdin)["variables"]["catalog"]["value"])')
$PY src/genie/apply_space.py --profile "$PROFILE" --catalog "$CAT" --catalog-guard "$CAT" >"$LOG/genie.log" 2>&1  # the space equals the file
$PY src/genie/apply_space.py --profile "$PROFILE" --catalog "$CAT" --catalog-guard "$CAT" --check >>"$LOG/genie.log" 2>&1 \
  || { echo "   Genie space differs from src/genie/space.json: $LOG/genie.log"; fail=1; }

gate() {  # gate JOB PLANT...: each plant must fail, then the real run must pass
  local job=$1; shift
  for p in "$@"; do
    if B run "$job" --params "plant=$p" >"$LOG/$job-$p.log" 2>&1; then echo "   $job plant=$p PASSED: no teeth"; fail=1
    else echo "   $job plant=$p failed, as a plant must"; fi
  done
  if B run "$job" --params plant=none >"$LOG/$job-none.log" 2>&1; then echo "   $job PASS"
  elif [ "$job" = gate_t1 ]; then echo "   gate_t1 FAIL (recorded trade-off: $(grep -m1 -o "{'p50'[^}]*}" "$LOG/$job-none.log"))"
  else echo "   $job FAIL: $LOG/$job-none.log"; fail=1; fi
}
step gates
gate gate_t4 swap_scores inhouse_shuffled
B run segment_metrics_eval >"$LOG/segment_metrics_eval.log" 2>&1 || { echo "   segment_metrics_eval FAIL"; fail=1; }
B run demo_reset >"$LOG/demo_reset.log" 2>&1 || { echo "   demo_reset FAIL"; fail=1; }
gate gate_t4_live shift_window
gate gate_t4_parity non_champion
gate gate_t2 drop_reasons
gate gate_t5 broker_permissive uc_grant_open lakebase_grant_open orphan_row
gate gate_t1 delay_60ms
gate gate_runs regrant_group auditor_writes quorum_one  # run isolation, hats and quorum hold or not regardless of the flag
gate gate_t7 pan_row

step "reset + preflight"
B run demo_reset >"$LOG/demo_reset2.log" 2>&1 || { echo "   demo_reset FAIL"; fail=1; }
for i in 1 2 3 4 5 6; do  # the feed needs a few minutes after a reset before preflight's streaming check
  PYTHON=$PY scripts/preflight.sh >"$LOG/preflight.log" 2>&1 && break
  sleep 60
done
tail -1 "$LOG/preflight.log"; grep -q "13 PASS, 0 FAIL" "$LOG/preflight.log" || fail=1

step "kit certification"
if scripts/kit_live.sh "$SHA" >"$LOG/kit_live.log" 2>&1; then echo "   kit PASS"
else
  EVIDENCE=$(ls -d docs/coworker/evidence/live-${SHA:0:7}-* 2>/dev/null | tail -1)
  grep -E "Level reached|Failed checks" "$EVIDENCE/README.md" 2>/dev/null | tail -2
  "$PY" scripts/kit_tradeoff_only.py "$EVIDENCE" | sed 's/^/   /'; [ "${PIPESTATUS[0]}" = 0 ] || fail=1
fi
echo "CERTIFY ${SHA:0:7} $([ $fail = 0 ] && echo PASS || echo FAIL) (logs: $LOG)"
exit $fail
