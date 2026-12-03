#!/bin/bash
# ============================================================================
# Ironshore Demo - Legacy Data Warehouse Rebuild Script (Lakebase PostgreSQL)
# ============================================================================
# Sets up a Lakebase PostgreSQL instance with two legacy data warehouse tables
# and loads data from parquet files. The app queries these tables via the
# ironshore_capital_catalog.legacy_dw schema.
#
# The Lakebase instance also serves as a demo proof point for Databricks's
# managed PostgreSQL capabilities and Lakehouse Federation.
#
# Prerequisites:
#   - Databricks CLI authenticated (profile: ironshore-capital)
#   - psql client: brew install postgresql@16
#   - Python 3 with psycopg2: conda install psycopg2
#   - pyarrow + pandas for parquet reading
#
# Resources created:
#   - Lakebase instance: legacy-datawarehouse (CU_1)
#   - Database: legacy_dw (in PostgreSQL)
#   - Tables: historical_fund_performance, client_accounts
#   - UC connection: ironshore_legacy_lakebase_connection (POSTGRESQL)
#   - UC schema: ironshore_capital_catalog.legacy_dw (Delta tables)
# ============================================================================

set -e

export PATH="/opt/homebrew/opt/postgresql@16/bin:$PATH"

# All values env-overridable; defaults match the demo workspace.
DATABRICKS_PROFILE="${DATABRICKS_PROFILE:-ironshore-capital}"
WAREHOUSE_ID="${WAREHOUSE_ID:-c0ec05bd6714e7be}"
HOST="${DATABRICKS_HOST:-https://fevm-ironshore-capital.cloud.databricks.com}"
CATALOG="${CATALOG:-ironshore_capital_catalog}"
DATA_DIR="$(cd "$(dirname "$0")" && pwd)/generated_data"

echo "============================================"
echo "Ironshore Legacy DW Rebuild (Lakebase)"
echo "============================================"
echo ""

# Step 1: Create or verify Lakebase instance
echo "[1/5] Creating Lakebase instance..."
STATE=$(databricks database get-database-instance legacy-datawarehouse -p "$DATABRICKS_PROFILE" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('state','NONE'))" 2>/dev/null || echo "NONE")

if [ "$STATE" = "AVAILABLE" ]; then
  echo "  Instance already exists and is AVAILABLE"
elif [ "$STATE" = "NONE" ]; then
  databricks database create-database-instance legacy-datawarehouse \
    --capacity=CU_1 \
    --enable-pg-native-login \
    --no-wait \
    -p "$DATABRICKS_PROFILE" > /dev/null
  echo "  Created instance, waiting for AVAILABLE..."
  for i in $(seq 1 20); do
    STATE=$(databricks database get-database-instance legacy-datawarehouse -p "$DATABRICKS_PROFILE" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('state','?'))" 2>/dev/null)
    if [ "$STATE" = "AVAILABLE" ]; then break; fi
    sleep 15
  done
  echo "  Instance ready!"
else
  echo "  Instance state: $STATE — waiting..."
  for i in $(seq 1 20); do
    STATE=$(databricks database get-database-instance legacy-datawarehouse -p "$DATABRICKS_PROFILE" 2>/dev/null | python3 -c "import json,sys; print(json.load(sys.stdin).get('state','?'))" 2>/dev/null)
    if [ "$STATE" = "AVAILABLE" ]; then break; fi
    sleep 15
  done
fi

# Step 2: Create database and tables in Lakebase
echo "[2/5] Creating PostgreSQL database and tables..."
databricks psql legacy-datawarehouse -p "$DATABRICKS_PROFILE" -- -c "CREATE DATABASE legacy_dw;" 2>/dev/null || true

databricks psql legacy-datawarehouse -p "$DATABRICKS_PROFILE" -- -d legacy_dw -c "
DROP TABLE IF EXISTS historical_fund_performance;
CREATE TABLE historical_fund_performance (
    fund_id VARCHAR(20), fund_name VARCHAR(100), vintage_year INTEGER,
    reporting_date VARCHAR(20), total_nav DECIMAL(18,2), net_irr DECIMAL(10,4),
    moic DECIMAL(10,4), dpi DECIMAL(10,4), called_capital DECIMAL(18,2),
    distributions DECIMAL(18,2), last_modified_at TIMESTAMP
);

DROP TABLE IF EXISTS client_accounts;
CREATE TABLE client_accounts (
    client_id VARCHAR(20), client_name VARCHAR(200), client_type VARCHAR(50),
    fund_id VARCHAR(20), commitment_amount DECIMAL(18,2), funded_amount DECIMAL(18,2),
    distributions_received DECIMAL(18,2), aum DECIMAL(18,2), strategy VARCHAR(50),
    advisor_id VARCHAR(20), advisor_name VARCHAR(100), onboarding_date VARCHAR(20),
    status VARCHAR(20), ssn VARCHAR(11), tax_id VARCHAR(10), last_modified_at TIMESTAMP
);
"
echo "  Tables created in PostgreSQL"

# Step 3: Load data from parquet
echo "[3/5] Loading data into Lakebase..."
python3 << PYEOF
import pandas as pd
import subprocess, json, psycopg2

PROFILE = "${DATABRICKS_PROFILE}"
INSTANCE = "legacy-datawarehouse"
DATA_DIR = "${DATA_DIR}"

result = subprocess.run(['databricks', 'database', 'generate-database-credential',
    '--json', json.dumps({"request_id": "load", "instance_names": [INSTANCE]}),
    '--profile', PROFILE, '--output', 'json'], capture_output=True, text=True)
token = json.loads(result.stdout)['token']
result = subprocess.run(['databricks', 'database', 'get-database-instance', INSTANCE,
    '--profile', PROFILE, '--output', 'json'], capture_output=True, text=True)
host = json.loads(result.stdout)['read_write_dns']
result = subprocess.run(['databricks', 'current-user', 'me', '--profile', PROFILE, '--output', 'json'],
    capture_output=True, text=True)
user = json.loads(result.stdout)['userName']

conn = psycopg2.connect(host=host, port=5432, database="legacy_dw", user=user, password=token, sslmode="require")
cur = conn.cursor()

df1 = pd.read_parquet(f"{DATA_DIR}/18_legacy_dw1_historical_fund_performance.parquet")
for _, r in df1.iterrows():
    cur.execute("INSERT INTO historical_fund_performance VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (r['fund_id'], r['fund_name'], int(r['vintage_year']), r['reporting_date'],
         float(r['total_nav']), float(r['net_irr']), float(r['moic']), float(r['dpi']),
         float(r['called_capital']), float(r['distributions']), str(r['last_modified_at'])))
conn.commit()
print(f"  Loaded {len(df1)} rows into historical_fund_performance")

df2 = pd.read_parquet(f"{DATA_DIR}/19_legacy_dw2_client_accounts.parquet")
for _, r in df2.iterrows():
    cur.execute("INSERT INTO client_accounts VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
        (r['client_id'], r['client_name'], r['client_type'], r['fund_id'],
         float(r['commitment_amount']), float(r['funded_amount']),
         float(r['distributions_received']), float(r['aum']),
         r['strategy'], r['advisor_id'], r['advisor_name'],
         r['onboarding_date'], r['status'], r['ssn'], r['tax_id'],
         str(r['last_modified_at'])))
conn.commit()
print(f"  Loaded {len(df2)} rows into client_accounts")
cur.close(); conn.close()
PYEOF

# Step 4: Create Delta tables in UC (for app queries)
echo "[4/5] Creating Delta tables in Unity Catalog..."
TOKEN=$(databricks auth token --profile "$DATABRICKS_PROFILE" | python3 -c "import json,sys; print(json.load(sys.stdin)['access_token'])")

run_sql() {
  databricks api post /api/2.0/sql/statements --profile "$DATABRICKS_PROFILE" --json "{
    \"warehouse_id\": \"$WAREHOUSE_ID\",
    \"statement\": \"$1\",
    \"wait_timeout\": \"50s\"
  }" 2>&1 | python3 -c "import json,sys; d=json.load(sys.stdin); print(f'  {d.get(\"status\",{}).get(\"state\",\"?\")}')"
}

run_sql "CREATE SCHEMA IF NOT EXISTS $CATALOG.legacy_dw"
run_sql "CREATE VOLUME IF NOT EXISTS $CATALOG.legacy_dw.staging"

# Upload parquet files
curl -s -X PUT "$HOST/api/2.0/fs/files/Volumes/$CATALOG/legacy_dw/staging/historical_fund_performance.parquet" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/octet-stream" \
  --data-binary "@$DATA_DIR/18_legacy_dw1_historical_fund_performance.parquet" > /dev/null
curl -s -X PUT "$HOST/api/2.0/fs/files/Volumes/$CATALOG/legacy_dw/staging/client_accounts.parquet" \
  -H "Authorization: Bearer $TOKEN" -H "Content-Type: application/octet-stream" \
  --data-binary "@$DATA_DIR/19_legacy_dw2_client_accounts.parquet" > /dev/null
echo "  Uploaded parquet files"

run_sql "DROP TABLE IF EXISTS $CATALOG.legacy_dw.historical_fund_performance"
run_sql "CREATE TABLE $CATALOG.legacy_dw.historical_fund_performance (fund_id STRING, fund_name STRING, vintage_year INT, reporting_date STRING, total_nav DECIMAL(18,2), net_irr DECIMAL(10,4), moic DECIMAL(10,4), dpi DECIMAL(10,4), called_capital DECIMAL(18,2), distributions DECIMAL(18,2), last_modified_at TIMESTAMP)"
run_sql "INSERT INTO $CATALOG.legacy_dw.historical_fund_performance SELECT fund_id, fund_name, vintage_year, reporting_date, total_nav, net_irr, moic, dpi, called_capital, distributions, last_modified_at FROM read_files('/Volumes/$CATALOG/legacy_dw/staging/historical_fund_performance.parquet', format => 'parquet')"

run_sql "DROP TABLE IF EXISTS $CATALOG.legacy_dw.client_accounts"
run_sql "CREATE TABLE $CATALOG.legacy_dw.client_accounts (client_id STRING, client_name STRING, client_type STRING, fund_id STRING, commitment_amount DECIMAL(18,2), funded_amount DECIMAL(18,2), distributions_received DECIMAL(18,2), aum DECIMAL(18,2), strategy STRING, advisor_id STRING, advisor_name STRING, onboarding_date STRING, status STRING, ssn STRING, tax_id STRING, last_modified_at TIMESTAMP)"
run_sql "INSERT INTO $CATALOG.legacy_dw.client_accounts SELECT client_id, client_name, client_type, fund_id, commitment_amount, funded_amount, distributions_received, aum, strategy, advisor_id, advisor_name, onboarding_date, status, ssn, tax_id, last_modified_at FROM read_files('/Volumes/$CATALOG/legacy_dw/staging/client_accounts.parquet', format => 'parquet')"

# Step 5: Verify
echo ""
echo "[5/5] Verifying..."
run_sql "SELECT 'fund_perf' AS tbl, COUNT(*) AS cnt FROM $CATALOG.legacy_dw.historical_fund_performance UNION ALL SELECT 'client_accts', COUNT(*) FROM $CATALOG.legacy_dw.client_accounts"

LB_HOST=$(databricks database get-database-instance legacy-datawarehouse -p "$DATABRICKS_PROFILE" | python3 -c "import json,sys; print(json.load(sys.stdin)['read_write_dns'])")

echo ""
echo "============================================"
echo "DONE!"
echo ""
echo "Lakebase Instance: legacy-datawarehouse"
echo "Lakebase Host:     $LB_HOST"
echo "PostgreSQL DB:     legacy_dw"
echo "UC Connection:     ironshore_legacy_lakebase_connection"
echo "UC Schema:         $CATALOG.legacy_dw"
echo ""
echo "App queries:"
echo "  SELECT * FROM $CATALOG.legacy_dw.historical_fund_performance"
echo "  SELECT * FROM $CATALOG.legacy_dw.client_accounts"
echo "============================================"
