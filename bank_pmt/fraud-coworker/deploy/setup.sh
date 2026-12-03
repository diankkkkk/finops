#!/usr/bin/env bash
# Builds the demo from zero, safe to re-run. Every step is a bundle job or a one-off CLI call that this script
# names. DDL is CREATE ... IF NOT EXISTS / OR REPLACE, history writes are overwrites, and the model jobs
# re-register a version and repoint an alias.
# Usage: deploy/setup.sh -t TARGET [-p PROFILE] [--from STEP] [--scoring-version N]
#   TARGET is a bundle target from databricks.yml:
#     demo      the retiring classic-compute workspace: Ray training in build_features_and_train.
#     disputes  the live home (fevm-disputes-demo), serverless and AI Runtime.
#     dev       a fresh serverless workspace; fill its REPLACE-* variables first (see README "Install").
#   --from STEP          resume at STEP after a manual step. The script prints the name when it stops.
#   --scoring-version N  pass scoring_service_version to the deploy (after the serving model is registered).
# The target is required: each target owns its own UC objects, so an implicit default would deploy somewhere
# by accident.
set -euo pipefail
TARGET=""; PROFILE=""; FROM=""; SCORING=""
while [ $# -gt 0 ]; do
  case $1 in
    -t) TARGET=$2; shift 2 ;;
    -p) PROFILE=$2; shift 2 ;;
    --from) FROM=$2; shift 2 ;;
    --scoring-version) SCORING=$2; shift 2 ;;
    *) echo "usage: $0 -t TARGET [-p PROFILE] [--from STEP] [--scoring-version N]" >&2; exit 2 ;;
  esac
done
[ -n "$TARGET" ] || { echo "usage: $0 -t TARGET [-p PROFILE] [--from STEP] [--scoring-version N]  (demo, disputes or dev)" >&2; exit 2; }
PROFILE_ARGS=(); [ -n "$PROFILE" ] && PROFILE_ARGS=(-p "$PROFILE")
DEPLOY_VARS=(); [ -n "$SCORING" ] && DEPLOY_VARS=(--var "scoring_service_version=$SCORING")
cd "$(dirname "$0")/.."
run() { echo "== $*"; databricks bundle "$@" -t "$TARGET" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"}; }
cli() { databricks "$@" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"}; }
job() { run run "$1"; }

if [ "$TARGET" = demo ]; then
  # Classic compute: Ray training (build_features_and_train, targets.demo in databricks.yml).
  [ -z "$FROM" ] || { echo "--from is for the serverless targets (disputes, dev)" >&2; exit 2; }
  run validate
  run deploy ${DEPLOY_VARS[@]+"${DEPLOY_VARS[@]}"}
  for job in create_tables generate_history build_features_and_train seed_online_store; do
    job "$job"
  done
  echo "== done. Redeploy with --var scoring_service_version=<new version> if log_scoring_model registered a new one."
  exit 0
fi

# Serverless sequence (disputes, dev). Order, from the job task code and the 10/21 to 10/23 history (STATUS.md):
#   lakebase_host           a fresh catalog: the first deploy creates the Lakebase project, so its host is known only now
#   create_tables           DDL for every table, incl. fraud_ml.candidate_score_event (src/schema/create_tables.py)
#   governance_ddl          src/schema/ddl/gate2_governance.sql on the warehouse: fraud_ops.demo_reset_request must exist
#                           before the demo_reset job (its table trigger) and the app that references it can be created
#   generate_history        writes transaction.*, cardholder.*, fraud.score_event, fraud.rule_version, fraud_ml.account_vendor_inputs
#   derive_chargebacks      reads transaction.authorization and dispute.dispute_case; writes the chargeback labels
#   seed_online_store       reads cardholder and vendor tables; writes the Lakebase online store (needs the role)
#   build_training_features reads the history and chargebacks; writes fraud_ml.auth_features (label_mode chargeback)
#   sync_replay_features    reads fraud_ml.auth_features (test window); writes the Lakebase replay table
#   lakebase_roles          a Postgres role per service principal (scoring, agent); the app's role comes with its binding
#   scoring_grants          scripts/apply_scoring_grants.py: else the endpoint fails at model load (InsufficientPrivilege)
#   train_xgb_airuntime     AI Runtime; reads fraud_ml.auth_features; registers fraud_ml.issuer_inhouse_xgb with NO alias (D5)
#   champion                MANUAL: nothing in the serverless path sets @champion, so the first version is set by hand
#   batch_score_champion    scores @champion into fraud.score_event (the app, T4 baseline and matrix read it)
#   gate_t4                 the two plants (each must fail), then the real run: segment_metrics_eval reads the
#                           passing unplanted T4 row (R1), and nothing has written one on a fresh workspace
#   segment_metrics_eval    builds fraud.segment_metrics from fraud.score_event and fraud_ml.auth_features
#   log_scoring_model       registers fraud_ml.fraud_scoring_service and sets its @champion (the serving model)
#   service_version         MANUAL: the endpoint pins a version, so the deploy must name it (scoring_service_version)
#   app_deploy              the deploy that creates the endpoint and the app; MANUAL on a fresh catalog: the app's new
#                           SP id goes in the overrides, with its two grants by hand (README "Install"), then a strict deploy
#   create_functions        the UC functions the portfolio agent calls (fraud schema)
#   log_portfolio_agent     logs fraud_ml.portfolio_agent with @champion (needs the functions)
#   configure_gateway       AI Gateway on the two LLM tiers for the agent SP (--apply). Skipped when the target sets
#                           llm_gateway_model (F8): the agent calls that model service, and the shared tiers may already
#                           log to another catalog (governed, 2026-11-02: GatewayConflict on bank_pmt's tables)
#   apply_grants_gate2      UC and Lakebase grants, after the tables exist (sync_replay_features first)
# Genie (src/genie/apply_space.py) is not a bundle resource: it is printed at the end.
STEPS=(precheck deploy lakebase_host schemas create_tables governance_ddl generate_history derive_chargebacks
       seed_online_store build_training_features sync_replay_features lakebase_roles scoring_grants train_xgb_airuntime
       champion batch_score_champion gate_t4 segment_metrics_eval log_scoring_model service_version app_deploy
       create_functions log_portfolio_agent configure_gateway apply_grants_gate2)
if [ -n "$FROM" ]; then
  [[ " ${STEPS[*]} " == *" $FROM "* ]] || { echo "unknown step $FROM. Steps: ${STEPS[*]}" >&2; exit 2; }
fi
SKIP=0; [ -n "$FROM" ] && SKIP=1
step() {  # step NAME COMMAND...: runs COMMAND unless --from resumes after NAME
  local name=$1; shift
  if [ $SKIP = 1 ]; then
    if [ "$name" = "$FROM" ]; then SKIP=0; else echo "-- skip $name"; return 0; fi
  fi
  echo "-- step $name"; "$@"
}
manual() {  # manual RESUME_STEP: the operator does the step printed above, then resumes; stops with status 3
  echo "STOPPED at a manual step. Do it, then resume: deploy/setup.sh -t $TARGET ${PROFILE:+-p $PROFILE }--from $1" >&2
  exit 3
}
BUNDLE_JSON=""
bvar() { printf '%s' "$BUNDLE_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["variables"][sys.argv[1]].get("value", ""))' "$1"; }
version_of() {  # reads one model version object on stdin, prints its version or nothing
  python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("version", "") if isinstance(d, dict) else "")' 2>/dev/null || true
}
max_version() {  # reads a model version list on stdin, prints the highest version
  python3 -c 'import json,sys; d=json.load(sys.stdin); d=d.get("model_versions", d) if isinstance(d, dict) else d; print(max(int(v["version"]) for v in d))'
}

precheck() {
  for name in workspace_host lakebase_host sql_warehouse_id lakebase_owner_role scoring_sp_application_id \
              agent_sp_application_id app_sp_application_id; do
    v=$(bvar "$name")
    # A fresh catalog cannot know these two before the deploy creates them: pending-* is allowed, and the
    # lakebase_host and app_deploy steps stop for the real values.
    if [[ "$v" == pending-* ]] && { [ "$name" = lakebase_host ] || [ "$name" = app_sp_application_id ]; }; then continue; fi
    if [ -z "$v" ] || [[ "$v" == REPLACE-* ]] || [[ "$v" == pending-* ]]; then
      echo "MANUAL: variable $name is empty or a placeholder. Set it in .databricks/bundle/$TARGET/variable-overrides.json" >&2
      echo "  The principals, the approvers group and the Lakebase role are created by hand first (MANUAL_DEPLOY.md)." >&2
      exit 3
    fi
  done
}

warm_warehouse() {  # start the SQL warehouse before an app deploy: a stopped one can take minutes, and the app's startup probe waits
  # for it (STARTUP_PROBE_S). Not waited on: the probe does the waiting. The id is the bundle's sql_warehouse_id.
  echo "   starting SQL warehouse $(bvar sql_warehouse_id) (no wait)"
  cli warehouses start "$(bvar sql_warehouse_id)" --no-wait >/dev/null ||
    echo "   warehouse start returned an error (already starting or running?): continuing, the startup probe waits" >&2
}

deploy_bundle() {
  # On a fresh workspace fraud_ml.fraud_scoring_service has no version until log_scoring_model runs, so the scoring
  # endpoint cannot be created in this deploy. Everything else must deploy: the deploy is tolerated only when every
  # root error (not a "dependency failed" follow-on) is a fresh-catalog error. The endpoint and the app that depends
  # on it come with the deploy at app_deploy. Fresh-catalog errors (governed, 2026-11-02): the endpoint's model;
  # fraud_ops.demo_reset_request (governance_ddl creates it); the app SP while it is a pending-* placeholder.
  # A Lakebase database created in the same deploy as its project can race it ("Project ... not found"): one redeploy.
  local log rc=0 root fresh app_sp
  run validate
  log=$(mktemp)
  warm_warehouse
  run deploy ${DEPLOY_VARS[@]+"${DEPLOY_VARS[@]}"} >"$log" 2>&1 || rc=$?
  if [ $rc -ne 0 ] && grep -q "Project with name 'projects/$(bvar lakebase_project_id)' not found" "$log"; then
    cat "$log"; echo "-- the Lakebase database raced its new project: deploying once more" >&2
    rc=0; run deploy ${DEPLOY_VARS[@]+"${DEPLOY_VARS[@]}"} >"$log" 2>&1 || rc=$?
  fi
  cat "$log"
  if [ $rc -ne 0 ]; then
    root=$(grep '^Error: ' "$log" | grep -v 'dependency failed' || true)
    fresh='fraud_scoring_service|demo_reset_request'
    app_sp=$(bvar app_sp_application_id)
    [[ "$app_sp" == pending-* ]] && fresh="$fresh|$app_sp"
    if [ -n "$root" ] && [ -z "$(printf '%s\n' "$root" | grep -Ev "$fresh" || true)" ] \
       && ! grep -q 'PERMISSION_DENIED' "$log"; then
      echo "-- deploy partial: only fresh-catalog resources wait (the scoring endpoint, demo_reset, the app's SP)." >&2
    else
      rm -f "$log"; echo "deploy failed for a reason other than the fresh-workspace endpoint: see the errors above." >&2
      return $rc
    fi
  fi
  rm -f "$log"
}

schemas() {  # the governed target creates the seven schemas and the scratch volume (resources); deploy runs before this step
  local cat; cat=$(bvar catalog)
  cli catalogs get "$cat" >/dev/null 2>&1 || {
    echo "MANUAL: catalog $cat does not exist. The bundle does not create catalogs: create it in the metastore." >&2
    manual schemas; }
  for s in transaction cardholder fraud idm_ext fraud_ml fraud_ops dispute; do
    cli schemas get "$cat.$s" >/dev/null 2>&1 || {
      echo "MANUAL: schema $cat.$s does not exist. Run the deploy step first (databricks bundle deploy -t governed): it creates" >&2
      echo "  the seven schemas and the volume $cat.fraud_ops.scratch (see MANUAL_DEPLOY.md)." >&2
      manual schemas; }
  done
}

champion() {  # train_xgb_airuntime registers a version with no alias (D5); the first champion is an owner decision
  local m cur latest
  m="$(bvar catalog).fraud_ml.issuer_inhouse_xgb"
  cur=$(cli model-versions get-by-alias "$m" champion -o json 2>/dev/null | version_of || true)
  if [ -n "$cur" ]; then echo "   $m @champion is v$cur"; return 0; fi
  latest=$(cli model-versions list "$m" -o json | max_version)
  echo "MANUAL: $m has no @champion. Set it to the version train_xgb_airuntime registered (TRAIN_RESULT in its run;" >&2
  echo "  the highest here is v$latest). Its @champion is the first serving model on a fresh workspace:" >&2
  echo "  databricks registered-models set-alias $m champion $latest ${PROFILE:+-p $PROFILE}" >&2
  manual champion
}

gate_t4() {  # plants first (src/gates/plants.py), then the real run; a plant run that passes is a gate defect
  local p
  for p in swap_scores inhouse_shuffled; do
    if run run gate_t4 --params "plant=$p"; then
      echo "gate_t4 plant $p passed: the gate has no teeth for it. Stop and fix before the real run." >&2; return 1
    fi
    echo "   gate_t4 plant $p failed, as a plant must"
  done
  run run gate_t4 --params plant=none
}

service_version() {  # the endpoint pins a version, so a new serving version needs a redeploy that names it
  local m cur want
  m="$(bvar catalog).fraud_ml.fraud_scoring_service"
  cur=$(cli model-versions get-by-alias "$m" champion -o json 2>/dev/null | version_of || true)
  [ -n "$cur" ] || { echo "MANUAL: $m has no @champion. log_scoring_model did not register it: check its run." >&2; manual log_scoring_model; }
  if [ -n "$SCORING" ]; then  # --scoring-version N: the redeploy this step asks for, then the check below
    run deploy "${DEPLOY_VARS[@]}"
  fi
  want=${SCORING:-$(bvar scoring_service_version)}
  if [ "$cur" = "$want" ]; then echo "   the scoring endpoint pins v$want, which is the champion"; return 0; fi
  echo "MANUAL: the serving champion is v$cur and the endpoint pins v$want. Redeploy with the new version and resume:" >&2
  echo "  deploy/setup.sh -t $TARGET ${PROFILE:+-p $PROFILE }--scoring-version $cur --from service_version" >&2
  echo "  (or: databricks bundle deploy -t $TARGET ${PROFILE:+-p $PROFILE }--var scoring_service_version=$cur, then --from service_version)" >&2
  manual service_version
}

lakebase_host() {  # the first deploy created the project; the jobs need its host before they run
  local want have
  want=$(cli postgres list-endpoints "projects/$(bvar lakebase_project_id)/branches/production" -o json |
         python3 -c 'import json,sys; d=json.load(sys.stdin); d=d.get("endpoints", d) if isinstance(d, dict) else d; print(d[0]["status"]["hosts"]["host"])')
  have=$(bvar lakebase_host)
  if [ "$have" = "$want" ]; then echo "   lakebase_host is $want"; return 0; fi
  echo "MANUAL: set lakebase_host to $want in .databricks/bundle/$TARGET/variable-overrides.json, then redeploy:" >&2
  echo "  deploy/setup.sh -t $TARGET ${PROFILE:+-p $PROFILE }--from deploy" >&2
  manual deploy
}

governance_ddl() {  # src/schema/ddl/gate2_governance.sql on the warehouse (apply_grants_gate2 re-runs it, idempotent)
  local body state
  python3 - "$(bvar catalog)" "$(bvar sql_warehouse_id)" src/schema/ddl/gate2_governance.sql <<'PY' |
import json, re, sys
catalog, warehouse, path = sys.argv[1:]
text = open(path).read().replace("${catalog}", catalog)
body = "\n".join(l for l in text.splitlines() if not l.lstrip().startswith("--"))
for stmt in (s.strip() for s in re.split(r";[ \t]*$", body, flags=re.M)):  # as apply_grants.statements
    if stmt:
        print(json.dumps({"warehouse_id": warehouse, "statement": stmt, "wait_timeout": "50s"}))
PY
  while IFS= read -r body; do
    state=$(cli api post /api/2.0/sql/statements --json "$body" | python3 -c 'import json,sys; print(json.load(sys.stdin)["status"]["state"])')
    [ "$state" = SUCCEEDED ] || { echo "governance DDL failed ($state): $(printf '%s' "$body" | cut -c1-160)" >&2; return 1; }
  done
  echo "   gate2_governance.sql applied"
}

lakebase_roles() {  # a Postgres role per job SP on the project; the app's role comes with its Lakebase binding
  local branch="projects/$(bvar lakebase_project_id)/branches/production" have id sp
  have=$(cli postgres list-roles "$branch" -o json | python3 -c 'import json,sys; print(" ".join(r["status"]["postgres_role"] for r in json.load(sys.stdin)))')
  for id in scoring agent; do
    sp=$(bvar "${id}_sp_application_id")
    if [[ " $have " == *" $sp "* ]]; then echo "   Postgres role for the $id SP exists"; continue; fi
    cli postgres create-role "$branch" --role-id "fraud-demo-$id-sp" -o json \
      --json "{\"spec\": {\"identity_type\": \"SERVICE_PRINCIPAL\", \"postgres_role\": \"$sp\", \"auth_method\": \"LAKEBASE_OAUTH_V1\"}}" >/dev/null
    echo "   Postgres role fraud-demo-$id-sp created"
  done
}

scoring_grants() {  # the scoring SP's Lakebase reads (src/schema/lakebase/scoring_grants.sql), as the project owner
  local py=(uv run --with "psycopg[binary]==3.3.6" python)
  [ -n "${PYTHON:-}" ] && py=("$PYTHON")
  "${py[@]}" scripts/apply_scoring_grants.py -p "${PROFILE:-DEFAULT}" --project "$(bvar lakebase_project_id)" \
    --scoring-sp "$(bvar scoring_sp_application_id)"
}

app_deploy() {  # creates the scoring endpoint and the app; a fresh app brings a new SP the owner manages
  local app sp want
  deploy_bundle
  app=$(bvar app_name)
  sp=$(cli apps get "$app" -o json | python3 -c 'import json,sys; print(json.load(sys.stdin).get("service_principal_client_id", ""))')
  want=$(bvar app_sp_application_id)
  if [ "$sp" != "$want" ]; then
    echo "MANUAL: the app $app runs as the new SP $sp. Set app_sp_application_id to it in the overrides, then, as its manager:" >&2
    echo "  - CAN_READ for $sp on the bundle folder $(printf '%s' "$BUNDLE_JSON" | python3 -c 'import json,sys; print(json.load(sys.stdin)["workspace"]["root_path"])') (the kit wheel)" >&2
    echo "  - servicePrincipal.user on $sp for yourself (gate_t5_attempt_app runs as it; manager alone cannot bind run_as)" >&2
    echo "  deploy/setup.sh -t $TARGET ${PROFILE:+-p $PROFILE }--from app_deploy" >&2
    manual app_deploy
  fi
  warm_warehouse
  run deploy ${DEPLOY_VARS[@]+"${DEPLOY_VARS[@]}"}  # strict: with the real app SP everything deploys
}

# The bundle's resolved variables, read on every run (a --from resume skips the steps that would otherwise read them).
BUNDLE_JSON=$(databricks bundle validate -t "$TARGET" ${PROFILE_ARGS[@]+"${PROFILE_ARGS[@]}"} -o json)
step precheck precheck
step deploy deploy_bundle
step lakebase_host lakebase_host
step schemas schemas
step create_tables job create_tables
step governance_ddl governance_ddl
step generate_history job generate_history
step derive_chargebacks job derive_chargebacks
step seed_online_store job seed_online_store
step build_training_features job build_training_features
step sync_replay_features job sync_replay_features
step lakebase_roles lakebase_roles
step scoring_grants scoring_grants
step train_xgb_airuntime job train_xgb_airuntime
step champion champion
step batch_score_champion job batch_score_champion
step gate_t4 gate_t4
step segment_metrics_eval job segment_metrics_eval
step log_scoring_model job log_scoring_model
step service_version service_version
step app_deploy app_deploy
step create_functions job create_functions
step log_portfolio_agent job log_portfolio_agent
configure_gateway() {  # the shared tiers' AI Gateway, only for a target whose agent still calls them
  if [ -n "$(bvar llm_gateway_model)" ]; then
    echo "   the agent calls the model service $(bvar llm_gateway_model) (F8): the shared LLM tiers are not configured"
    return 0
  fi
  job configure_gateway
}
step configure_gateway configure_gateway
step apply_grants_gate2 job apply_grants_gate2

echo "== done (serverless). Still by hand, not in this script:"
echo "   - start the app: databricks bundle run demo_app -t $TARGET ${PROFILE:+-p $PROFILE}"
echo "   - the Genie space: python src/genie/apply_space.py --profile P --catalog C --catalog-guard C (genie_space_id must match)"
echo "   - the gates (gate_t4, gate_t2, gate_t1, gate_t7) fill the numbers the app shows; run them before the demo"
