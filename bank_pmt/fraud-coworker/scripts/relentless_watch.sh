#!/usr/bin/env bash
# Keeps the gate 1 relentless loop moving without a person restarting it after every long job.
# Restarts relentless (-c) only when nothing is running: no relentless, no local gate pytest or
# bundle run, and no active workspace job run. Stops (and says why) on: STATUS COMPLETE, a Claude API
# 403/IP-ACL error, a real blocker in the state file, or MAX restarts. Every line on stdout is an event.
set -u
REPO="$HOME/fraud-false-decline-demo"
PRD="./docs/build-history/prd_gate1.md"
PROFILE="fraud-demo"
MAX=${MAX:-12}
PROMPT=${PROMPT:-"Resume gate 1 from the state file and the parent notes in prd_gate1.md. Work the next unblocked AC in PRD order, plant before pass. T4 stays escalated until the parent posts the knob result. If a job runs longer than 15 minutes, record its run id and end the session. Commit each AC as it passes."}
n=0
cd "$REPO" || exit 1
echo "watch: started (max $MAX restarts)"
while :; do
  if pgrep -f "relentless.*prd_gate1.md" >/dev/null || pgrep -f "pytest tests/gates" >/dev/null || pgrep -f "bundle (run|deploy) .*fraud-demo" >/dev/null; then
    sleep 30; continue
  fi
  active=$(databricks jobs list-runs --profile "$PROFILE" --active-only -o json 2>/dev/null | python3 -c "import json,sys;d=json.load(sys.stdin);rs=d if isinstance(d,list) else d.get('runs',[]);print(len([r for r in rs if 'fraud-demo' in (r.get('run_name') or '')]))" 2>/dev/null || echo 0)
  if [ "${active:-0}" != "0" ]; then sleep 60; continue; fi
  if grep -q "^STATUS: COMPLETE" docs/build-history/_relentless_state.md 2>/dev/null; then echo "watch: STOP gate 1 state is COMPLETE"; exit 0; fi
  if tail -n 80 relentless_gate1.log 2>/dev/null | grep -q -E "API Error: 403|blocked by Databricks IP ACL"; then echo "watch: STOP Claude API 403/IP-ACL in the last session"; exit 2; fi
  # Only explicit blocks stop the loop; informational notes filed under Blockers do not (two false stops on 10/21).
  blockers=$(sed -n '/^## Blockers/,/^## /p' docs/build-history/_relentless_state.md | grep -E "^- " | grep -v -i "resolved" | grep -E "BLOCKED|ESCALATION|Needs Spencer|needs the parent" | head -3)
  if [ -n "$blockers" ]; then echo "watch: STOP real blocker in state: $blockers"; exit 3; fi
  if [ "$n" -ge "$MAX" ]; then echo "watch: STOP reached $MAX restarts"; exit 4; fi
  # stale stuck-detector header from the last exit
  python3 - <<'EOF'
p='docs/build-history/_relentless_state.md'; s=open(p).read(); lines=s.split('\n')
i=next((k for k,l in enumerate(lines) if l.startswith('STATUS:')),0); open(p,'w').write('\n'.join(lines[i:]))
EOF
  n=$((n+1))
  last=$(grep -E "^\[STEP\]" docs/build-history/_relentless_state.md | tail -1 | cut -c1-160)
  echo "watch: restart $n/$MAX after: $last"
  env -u CLAUDECODE -u CLAUDE_CODE_ENTRYPOINT relentless -c -f "$PRD" -d "$REPO" -t 60 --stuck-threshold 3 -v "$PROMPT" > ./relentless_gate1.log 2>&1
  echo "watch: session ended (exit $?)"
done
