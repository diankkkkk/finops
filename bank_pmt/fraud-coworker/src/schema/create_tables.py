"""Job task: create the gate 1 tables, extensions, ops tables, tags and views (FR-2).

Runs the vendored upstream DDL with ${catalog} substituted. CREATE OR REPLACE TABLE runs
as CREATE TABLE IF NOT EXISTS so a rerun never wipes generated history. Idempotent.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from pyspark.sql import SparkSession  # noqa: E402

from src.common import config, presentation, segments  # noqa: E402
from src.model import candidate  # noqa: E402

DDL = ROOT / "src" / "schema" / "ddl"
BASE_FILES = ["transaction.sql", "cardholder.sql", "fraud.sql"]
EXT_FILES = ["idm_ext.sql", "ops.sql"]
GENERATOR_CONFIG = ROOT / "src" / "data" / "config" / "generator.yml"


def generator_seed(path=GENERATOR_CONFIG):
    """The seed in generator.yml; the display names (src/common/presentation.py) hash on it."""
    import yaml
    return int(yaml.safe_load(path.read_text())["seed"])
SIMULATED_NOTE = " SIMULATED, not vendor output: network_di, plaid and ews scores are simulated (score source in idm_ext.score_event_ext)."
IGNORABLE = ("already exists", "ALREADY_EXISTS", "CONSTRAINT_ALREADY_EXISTS")


def statements(text):
    block = None
    for line in text.splitlines():
        if block is not None:
            block.append(line)
            if line.startswith(")"):
                yield "\n".join(block)
                block = None
        elif line.startswith("CREATE OR REPLACE TABLE") or line.startswith("CREATE TABLE"):
            block = [line]
        elif line.strip() and not line.startswith("--"):
            yield line


def run(spark, stmt):
    try:
        spark.sql(stmt)
    except Exception as e:  # constraint re-adds on rerun
        if stmt.startswith("ALTER TABLE") and "ADD CONSTRAINT" in stmt and any(s in str(e) for s in IGNORABLE):
            return
        raise


def sql_escape(s):
    return s.replace("\\", "\\\\").replace("'", "\\'")


def append_comment(spark, catalog, schema, name, column=None):
    t = config.table(catalog, schema, name)
    if column is None:
        current = spark.sql(f"DESCRIBE TABLE EXTENDED {t}").where("col_name = 'Comment'").collect()
        text = current[0]["data_type"] if current else ""
        if SIMULATED_NOTE.strip() not in text:
            spark.sql(f"COMMENT ON TABLE {t} IS '{sql_escape(text + SIMULATED_NOTE)}'")
    else:
        row = [r for r in spark.sql(f"DESCRIBE TABLE {t}").collect() if r["col_name"] == column][0]
        text = row["comment"] or ""
        if "SIMULATED" not in text:
            spark.sql(f"ALTER TABLE {t} ALTER COLUMN `{column}` COMMENT '{sql_escape(text + SIMULATED_NOTE)}'")


def create_views(spark, catalog):
    t = lambda s, n: config.table(catalog, s, n)  # noqa: E731
    # UTC request date regardless of the session time zone (the generator measures tenure in UTC).
    tenure = "datediff(date_from_unix_date(CAST(floor(unix_seconds(a.request_timestamp) / 86400) AS INT)), acc.open_date)"
    seg = segments.segment_code_sql(tenure, "a.payment_channel", "p.is_cross_border", "a.merchant_category_code")
    spark.sql(f"""
CREATE OR REPLACE VIEW {t('idm_ext', 'v_authorization_enriched')}
COMMENT 'Authorization plus cross-border, tenure, tier, synthetic display names and city, derived segment, E1 response code and E3 ground truth. No stored data.'
AS SELECT a.*, p.is_cross_border, acc.open_date, acc.account_tier,
  {tenure} AS tenure_days,
  {presentation.view_columns_sql(generator_seed(), mcc_group_sql=segments.mcc_group_sql('a.merchant_category_code'))},
  {segments.tenure_band_sql(tenure)} AS tenure_band,
  {segments.mcc_group_sql('a.merchant_category_code')} AS mcc_group,
  {seg} AS segment_code,
  {segments.is_hero_sql(seg, 'acc.account_tier')} AS is_hero_cohort,
  e1.response_code, e1.decline_reason, gt.is_fraud, gt.label_source
FROM {t('transaction', 'authorization')} a
JOIN {t('transaction', 'payment_txn')} p ON p.payment_txn_id = a.payment_txn_id
JOIN {t('cardholder', 'cardholder_account')} acc ON acc.cardholder_account_id = a.cardholder_account_id
LEFT JOIN {t('idm_ext', 'authorization_ext')} e1 ON e1.authorization_id = a.authorization_id
LEFT JOIN {t('idm_ext', 'auth_ground_truth')} gt ON gt.authorization_id = a.authorization_id""")
    pivots = []
    for src in ("network_di", "plaid", "ews", "issuer_inhouse"):
        pivots += [f"max(CASE WHEN x.score_source = '{src}' THEN s.fraud_score END) AS {src}_score",
                   f"max(CASE WHEN x.score_source = '{src}' THEN s.reason_code END) AS {src}_reason_code"]
    spark.sql(f"""
CREATE OR REPLACE VIEW {t('idm_ext', 'v_score_wide')}
COMMENT 'One row per authorization with the four score sources pivoted. network_di, plaid, ews are SIMULATED, not vendor output.'
AS SELECT s.authorization_id, {', '.join(pivots)},
  max(CASE WHEN x.score_source = 'issuer_inhouse' THEN s.model_version END) AS issuer_inhouse_model_version
FROM {t('fraud', 'score_event')} s
JOIN {t('idm_ext', 'score_event_ext')} x ON x.score_event_id = s.score_event_id
GROUP BY s.authorization_id""")


def main():
    args = config.parser(__doc__).parse_args()
    catalog = config.check_catalog(args)
    spark = SparkSession.builder.getOrCreate()
    for name in BASE_FILES + EXT_FILES:
        text = (DDL / name).read_text().replace("${catalog}", catalog)
        n = 0
        for stmt in statements(text):
            run(spark, stmt.replace("CREATE OR REPLACE TABLE", "CREATE TABLE IF NOT EXISTS", 1))
            n += 1
        print(f"CREATE_TABLES {name}: {n} statements")
    for schema, name in (("fraud", "score_event"), ("idm_ext", "score_event_ext")):
        spark.sql(f"ALTER TABLE {config.table(catalog, schema, name)} SET TAGS ('simulated' = 'true')")
    append_comment(spark, catalog, "fraud", "score_event")
    append_comment(spark, catalog, "fraud", "score_event", "fraud_score")
    append_comment(spark, catalog, "transaction", "authorization", "fraud_score")
    spark.sql(f"ALTER TABLE {config.table(catalog, 'transaction', 'authorization')} ALTER COLUMN `fraud_score` SET TAGS ('simulated' = 'true')")
    for stmt in candidate.ddl(catalog):  # D2: candidate scores apart from fraud.score_event
        spark.sql(stmt.format(t=config.table(catalog, *candidate.CANDIDATE_TABLE)))
    create_views(spark, catalog)
    print("CREATE_TABLES done")


if __name__ == "__main__":
    main()
