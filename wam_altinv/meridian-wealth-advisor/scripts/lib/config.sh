#!/usr/bin/env bash
# Shared config loader for the deploy tooling. Source this, then `load_config <path>`.
set -uo pipefail

load_config() {
  local path="$1"
  if [ ! -f "$path" ]; then echo "ERROR: config not found: $path" >&2; return 1; fi
  # shellcheck disable=SC1090
  set -a; source "$path"; set +a
  : "${CLOUD:=}" "${DATABRICKS_PROFILE:=}" "${DATABRICKS_HOST:=}" "${WORKSPACE_ORG_ID:=}" \
    "${SQL_WAREHOUSE_ID:=}" "${CATALOG:=demo}" "${SCHEMA:=meridian_wealth_demo}" "${VOLUME:=files}" \
    "${VOLUME_PATH:=/Volumes/demo/meridian_wealth_demo/files}" "${LAKEBASE_BRANCH:=}" "${LAKEBASE_DATABASE:=}" \
    "${LAKEBASE_PG_DATABASE:=meridian_wealth_demo}" "${LAKEBASE_OWNER_ROLE:=}" "${VS_ENDPOINT:=meridian-wealth-demo-vs-endpoint}" \
    "${KA_NAME:=Meridian Wealth Demo KA}" "${GENIE_SPACE_NAME:=Meridian Wealth Demo Genie}" "${GENIE_SPACE_ID:=}" \
    "${MAS_ENDPOINT_NAME:=}" "${OUTREACH_MODEL_ENDPOINT:=databricks-claude-sonnet-4-5}" \
    "${BUNDLE_TARGET:=dev}" \
    "${APP_NAME:=meridian-wealth-demo-dev}" "${MAS_NAME:=Meridian Wealth Demo MAS}" \
    "${GENIE_TEMPLATE_SPACE_ID:=01f181362c9210648da66c9cdbe98df2}"
  CONFIG_PATH="$path"
}

require_vars() {
  local missing=0 v
  for v in "$@"; do
    if [ -z "${!v:-}" ]; then echo "ERROR: required config var '$v' is empty in $CONFIG_PATH" >&2; missing=1; fi
  done
  [ "$missing" -eq 0 ] || return 1
}

# Wrap the CLI so every call carries the profile.
dbx() { databricks --profile "$DATABRICKS_PROFILE" "$@"; }

# Persist a value back into the active config file (e.g. GENIE_SPACE_ID after create).
set_config_var() {
  local key="$1" val="$2"
  if grep -qE "^$key=" "$CONFIG_PATH"; then
    # portable in-place edit
    local tmp; tmp="$(mktemp)"
    sed "s|^$key=.*|$key=$val|" "$CONFIG_PATH" > "$tmp" && mv "$tmp" "$CONFIG_PATH"
  else
    echo "$key=$val" >> "$CONFIG_PATH"
  fi
  echo "  wrote $key=$val -> $CONFIG_PATH"
}

confirm_host() {
  echo ""
  echo "  Target profile : $DATABRICKS_PROFILE"
  echo "  Target host    : $DATABRICKS_HOST"
  echo "  Cloud          : $CLOUD"
  echo ""
  read -r -p "Proceed against THIS workspace? [y/N] " ans
  case "$ans" in [yY]|[yY][eE][sS]) return 0 ;; *) echo "Aborted."; return 1 ;; esac
}
