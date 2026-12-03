"""Seed Phase 4 — Cross-risk AI signals + AI recommendations.

Extends `risk_signals` from market-only to span Liquidity, IRRBB, Op Risk,
Capital, and Compliance via new `risk_category` + `entity` columns.

Adds the `risk_signal_recommendations` table which holds LLM-generated
remediation proposals tied to signals — the closed-loop signal → recommendation
→ What-If workflow surface.

Schema changes:
  - risk_signals: ALTER ADD COLUMNS (risk_category STRING, entity STRING)
                  Backfill existing rows as Market / fund_id.

New rows:
  - risk_signals: 8 cross-risk signals (Liquidity, IRRBB, Op Risk, Capital, Compliance)
  - risk_signal_recommendations: 13 recommendations spanning all 6 risk categories

PRE-REQUISITE: risk_signals already exists (seeded by seed_risk_signals.py).
The ALTER is idempotent (ignores if columns already present); the INSERTs use
explicit signal_ids that conflict only on re-run — wipe with a DELETE first if
you need fully deterministic state.

Usage:
  python seed_cross_risk_signals.py
"""
from __future__ import annotations
import hashlib, json, subprocess

from pyspark.sql import SparkSession
_spark = SparkSession.builder.getOrCreate()

def _spark_exec(sql: str) -> dict:
    """Run a single SQL statement via Spark and return a response dict
    shaped like the /api/2.0/sql/statements API (JSON_ARRAY format) so the
    rest of this script is unchanged."""
    df = _spark.sql(sql)
    cols = list(df.columns)
    if cols:
        data = [[None if v is None else str(v) for v in row]
                for row in df.collect()]
    else:
        data = []
    return {
        "status": {"state": "SUCCEEDED"},
        "manifest": {"schema": {"columns": [{"name": c} for c in cols]}},
        "result": {"data_array": data},
        "statement_id": "spark-local",
    }

PROFILE   = "fevm-suresh"
WAREHOUSE = "cf2f0bfeff1b2c61"
CATALOG   = "serverless_stable_suresh_catalog.cro_demo"


def exec_sql(sql: str, wait: str = "50s", swallow_msgs: list[str] | None = None) -> None:
    out = _spark_exec(sql)
    if out.get("status", {}).get("state") != "SUCCEEDED":
        msg = out.get("status", {}).get("error", {}).get("message", "")
        if swallow_msgs and any(s in msg for s in swallow_msgs):
            print(f"  (swallowed) {msg[:120]}")
            return
        raise RuntimeError(f"SQL failed: {msg[:300]}\nSQL: {sql[:300]}")


def esc(s: str) -> str:
    return s.replace("'", "''")


# 1) Extend risk_signals with risk_category + entity. Silently ignore if already added.
ALTER = f"ALTER TABLE {CATALOG}.risk_signals ADD COLUMNS (risk_category STRING, entity STRING)"


def backfill_existing():
    # Existing rows get risk_category='Market', entity=fund_id
    exec_sql(f"""UPDATE {CATALOG}.risk_signals
                 SET risk_category = 'Market', entity = fund_id
                 WHERE risk_category IS NULL""")


def seed_cross_risk_signals():
    NEW = [
        ('sig-bank-liq-001',  'BANK_TREASURY', 'lcr_tightening',        'warning',
            'LCR forecast trends below 110% target by Q3 — wholesale deposit run-off scenario',
            'Repricing of wholesale unsecured deposits, expected outflows up 12% MoM',
            'liquidity', -2_400_000, 'loss', '[]', 0, 'Liquidity'),
        ('sig-bank-liq-002',  'BANK_TREASURY', 'funding_concentration', 'warning',
            'Goldman Sachs unsecured funding share at 15.6% — single-name concentration threshold',
            'Top counterparty cap = 15% per board policy',
            'liquidity', -1_850_000, 'loss', '[]', 0, 'Liquidity'),
        ('sig-bank-irrbb-001','BANK_TREASURY', 'irrbb_eve_breach',      'critical',
            'Parallel Up +200bp shock breaches Basel 15% outlier test — ΔEVE -31.5% of Tier 1',
            'Steady-state CET1 17.6% gives runway, but EVE outlier triggers supervisory review',
            'irrbb', -3_150_000_000, 'loss', '[]', 0, 'IRRBB'),
        ('sig-bank-op-001',   'BANK_TREASURY', 'kri_red_threshold',     'critical',
            'KRI breach: Risk system uptime 99.4% vs 99.5% target — degraded MLflow endpoint',
            'Lakebase autoscaling lag during morning peaks',
            'operational', -320_000, 'loss', '[]', 0, 'Op Risk'),
        ('sig-bank-op-002',   'BANK_TREASURY', 'loss_trend_spike',      'warning',
            'Internal Fraud loss trend up 240% TTM — $15.9M YTD vs $4.7M prior year',
            'OLE-2024-006 + OLE-2025-003 (trader/PM limit breaches)',
            'operational', -15_900_000, 'loss', '[]', 0, 'Op Risk'),
        ('sig-bank-cap-001',  'BANK_TREASURY', 'capital_buffer_thin',   'info',
            'CET1 headroom 9.6pp above min+CCB+GSIB — solid but trending lower',
            'RWA growth +1.2% MoM driven by Capital Markets trading book expansion',
            'capital', 0, 'gain', '[]', 0, 'Capital'),
        ('sig-bank-cap-002',  'BANK_TREASURY', 'ccar_stress_signal',    'warning',
            'CCAR Severely Adverse trough projection at 7.9% CET1 — within 1.6pp of GSIB threshold',
            'Stress scenarios increased severity per Fed 2026 cycle',
            'capital', -3_400_000_000, 'loss', '[]', 0, 'Capital'),
        ('sig-bank-reg-001',  'BANK_TREASURY', 'reg_deadline_alert',    'warning',
            'FR 2052a submission at-risk — 234/247 line items reconciled with 18hr to T+2 deadline',
            '2 validation errors on agency MBS line, 13 unmatched items',
            'compliance', 0, 'gain', '[]', 0, 'Compliance'),
    ]
    rows = []
    for sid, fid, stype, sev, hl, drv, sk, impact, dir_, ap, ac, cat in NEW:
        rows.append(
            f"('{sid}', '{fid}', '{stype}', '{sev}', '{esc(hl)}', '{esc(drv)}', '{sk}', "
            f"{impact}, '{dir_}', '{esc(ap)}', {ac}, current_timestamp(), "
            f"'lakeflow-job:risk-signals-nightly', current_timestamp(), false, '{cat}', '{fid}')"
        )
    # Idempotent guard: delete any prior copies of these cross-risk signals first,
    # so re-running this script does not duplicate rows in risk_signals.
    ids_csv = ", ".join(f"'{r[0]}'" for r in NEW)
    exec_sql(f"DELETE FROM {CATALOG}.risk_signals WHERE signal_id IN ({ids_csv})")
    exec_sql(f"""INSERT INTO {CATALOG}.risk_signals
(signal_id, fund_id, signal_type, severity, headline, source_event, source_kind,
 calculated_impact_usd, impact_direction, affected_positions, affected_count,
 valid_at, generated_by, generated_at, acknowledged, risk_category, entity) VALUES """ + ",".join(rows))


RECOMMENDATIONS_DDL = f"""CREATE OR REPLACE TABLE {CATALOG}.risk_signal_recommendations (
  recommendation_id STRING, signal_id STRING,
  recommendation_type STRING, title STRING, rationale STRING,
  trades STRING,
  est_post_action_var_usd DOUBLE, est_post_action_dv01_usd DOUBLE,
  est_impact_recovery_usd DOUBLE, est_impact_recovery_pct DOUBLE,
  confidence_score DOUBLE, execution_complexity STRING,
  generated_by STRING, generated_at TIMESTAMP,
  viewed_by STRING, viewed_at TIMESTAMP,
  actioned_by STRING, actioned_at TIMESTAMP,
  executed BOOLEAN, updated_at TIMESTAMP)
COMMENT 'AI-generated remediation recommendations per risk signal. recommendation_type ∈ {{reduce, hedge, rotate, hold, request_capital, raise_funding, halt_trade}}. trades is JSON for market signals.'"""


RECOMMENDATIONS = [
    # (signal_id, type, title, rationale, trades_json, post_var, post_dv01, recovery_usd, recovery_pct, conf, complexity)
    ('sig-609771d84727', 'reduce',  'Trim long-end USD duration: cut 30Y by 50%',
       'Removes ~$1.5M DV01 from the most exposed leg of the curve. Preserves 10Y belly for carry.',
       '[{"ticker":"UST-30Y","side":"SELL","delta_market_value":-15000000,"asset_class":"Fixed Income"}]',
       6_100_000, 3_500_000, 1_650_000, 68.8, 0.84, 'Low (1 trade)'),
    ('sig-609771d84727', 'hedge',   'DV01-neutral hedge via 10Y Treasury futures short',
       'Adds short 850 ZN futures contracts. Maintains book composition but offsets parallel risk. Carries -2bp funding cost.',
       '[{"ticker":"ZN_FUT","side":"SELL","delta_market_value":-85000000,"asset_class":"Derivatives"}]',
       4_800_000, 1_200_000, 2_200_000, 91.7, 0.78, 'Medium (futures op risk)'),
    ('sig-609771d84727', 'rotate',  'Rotate 30Y → 5Y: $50M cross-curve',
       'Shifts duration without changing notional. Captures expected steepening if Fed pause materializes.',
       '[{"ticker":"UST-30Y","side":"SELL","delta_market_value":-50000000,"asset_class":"Fixed Income"},{"ticker":"UST-5Y","side":"BUY","delta_market_value":50000000,"asset_class":"Fixed Income"}]',
       5_400_000, 2_800_000, 1_850_000, 77.1, 0.81, 'Medium (2 trades)'),
    ('sig-a9bc0c704a8e', 'hold',    'Hold current positioning — directionally aligned with view',
       'Curve steepener thesis is consistent with current 2s10s position. Estimated upside +$840K under base case; no action needed.',
       '[]', 7_500_000, 4_200_000, 0, 0, 0.92, 'None'),
    ('sig-a9bc0c704a8e', 'rotate',  'Press the bet: add CAN-10Y/CAN-30Y steepener',
       'Adds $30M to CAN-10Y, sells $20M CAN-30Y. Increases convexity to BoC pause scenario.',
       '[{"ticker":"CAN-10Y","side":"BUY","delta_market_value":30000000,"asset_class":"Fixed Income"},{"ticker":"CAN-30Y","side":"SELL","delta_market_value":-20000000,"asset_class":"Fixed Income"}]',
       8_200_000, 4_500_000, 1_200_000, 142.9, 0.71, 'Medium (2 trades)'),
    ('sig-bank-liq-002', 'raise_funding', 'Diversify Goldman Sachs concentration via FHLB advances',
       'Replace $250M of Goldman unsecured with FHLB term advances. Lowers single-name concentration to 13.6%, adds 25bp funding cost.',
       'null', 0, 0, 1_850_000, 100, 0.88, 'Low (treasury op)'),
    ('sig-bank-liq-002', 'raise_funding', 'Issue $400M wholesale term notes to replace short-end Goldman',
       'Diversifies counterparty and extends WAM. Adds ~30bp to weighted funding cost.',
       'null', 0, 0, 1_850_000, 100, 0.72, 'High (issuance process)'),
    ('sig-bank-irrbb-001', 'hedge', 'Pay-fixed swap on USD 5Y to neutralize 200bp parallel',
       'Adds $2.0B notional pay-fixed swap. Reduces ΔEVE by approximately $1.8B (-18% to -14% of Tier 1).',
       'null', 0, 0, 1_800_000_000, 57.1, 0.86, 'Low (1 swap)'),
    ('sig-bank-irrbb-001', 'rotate', 'Reduce mortgage portfolio duration via securitization',
       'Securitize $500M agency MBS — lowers banking book duration by 0.5 years, reduces EVE shock by 25%.',
       'null', 0, 0, 800_000_000, 25.4, 0.65, 'High (securitization)'),
    ('sig-bank-op-001', 'reduce', 'Provision additional MLflow compute headroom',
       'Pin Mosaic AI Agent Framework warehouse at min 2 nodes; eliminates cold-start latency. Estimated +$8K/month opex.',
       'null', 0, 0, 320_000, 100, 0.94, 'Low (infra config)'),
    ('sig-bank-cap-002', 'request_capital', 'Reduce 2026 capital distribution plan by $400M',
       'Trim Q2 buyback by $200M, Q3 by $200M. Preserves 1.2pp of CET1 headroom — keeps Severely Adverse trough above 9%.',
       'null', 0, 0, 400_000_000, 11.8, 0.91, 'Medium (board approval)'),
    ('sig-bank-cap-002', 'rotate', 'Sell $1.5B agency MBS to reduce RWA',
       'Lowers credit RWA by ~$1.2B (80% RW asset). Improves CET1 ratio by 0.4pp at modest NIM cost.',
       'null', 0, 0, 1_200_000_000, 35.3, 0.74, 'Medium (treasury execution)'),
    ('sig-bank-reg-001', 'reduce', 'Allocate 2 additional staff to FR 2052a reconciliation',
       'Surge resourcing for next 4 hours. Validation errors on agency MBS line resolve via custodian feed reload (T-90min lookback).',
       'null', 0, 0, 50_000, 100, 0.96, 'Low (immediate)'),
]


def seed_recommendations():
    rows = []
    for i, (sid, rtype, title, rationale, trades, pvar, pdv, rec_usd, rec_pct, conf, complexity) in enumerate(RECOMMENDATIONS, 1):
        rec_id = f"REC-{hashlib.md5(f'{sid}{i}'.encode()).hexdigest()[:10].upper()}"
        trades_sql = f"'{esc(trades)}'" if trades != 'null' else 'NULL'
        rows.append(
            f"('{rec_id}', '{sid}', '{rtype}', '{esc(title)}', '{esc(rationale)}', "
            f"{trades_sql}, {pvar}, {pdv}, {rec_usd}, {rec_pct}, {conf}, '{esc(complexity)}', "
            f"'databricks-meta-llama-3-3-70b-instruct', current_timestamp(), "
            f"NULL, NULL, NULL, NULL, FALSE, current_timestamp())"
        )
    exec_sql(f"""INSERT INTO {CATALOG}.risk_signal_recommendations
(recommendation_id, signal_id, recommendation_type, title, rationale, trades,
 est_post_action_var_usd, est_post_action_dv01_usd,
 est_impact_recovery_usd, est_impact_recovery_pct, confidence_score, execution_complexity,
 generated_by, generated_at, viewed_by, viewed_at, actioned_by, actioned_at, executed, updated_at) VALUES """ + ",".join(rows))


def main():
    print("Extending risk_signals with risk_category + entity (idempotent) …")
    exec_sql(ALTER, swallow_msgs=["already exists", "Cannot add column"])
    backfill_existing()
    print("Inserting 8 cross-risk signals (Liquidity / IRRBB / Op / Capital / Compliance) …")
    seed_cross_risk_signals()
    print("Creating risk_signal_recommendations table …")
    exec_sql(RECOMMENDATIONS_DDL)
    print(f"Seeding {len(RECOMMENDATIONS)} AI recommendations …")
    seed_recommendations()
    print("Phase 4 seed complete.")


if __name__ == "__main__":
    main()
