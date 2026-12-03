#!/usr/bin/env python3
"""
Phase 1 / Milestone 1 -- deploy catalog, schemas, tables and data to Unity Catalog.

Creates callcentre.{bronze,silver,gold,rag} and loads the generated synthetic
dataset. Idempotent: safe to re-run (tables are recreated).

Usage:
    python3 scripts/01_deploy_data.py
"""

import sys

from db import schema_fqn, tfqn, SINGLE_SCHEMA
from db import (CATALOG, SCHEMA_PREFIX as SP, esc, insert_rows, load_generated,
                ok, sql, sql_quiet, step, warn)


def create_catalog_and_schemas():
    step(f"Creating schemas in {CATALOG}")
    if SINGLE_SCHEMA:
        # Single-schema mode (e.g. the FINS gateway schema): one schema holds
        # every layer. The gateway usually pre-creates it; IF NOT EXISTS is a
        # safe no-op if it already exists.
        okf, err = sql_quiet(f"CREATE SCHEMA IF NOT EXISTS {schema_fqn('gold')} "
                             f"COMMENT 'Claims call-centre demo (all layers).'")
        ok(f"schema {SINGLE_SCHEMA}") if okf else warn(
            f"schema {SINGLE_SCHEMA}: {err.splitlines()[0][:120]} "
            f"(ok if the gateway provisioned it and it already exists)")
        return
    for schema, comment in [
        ("bronze", "Raw utterances as ingested"),
        ("silver", "Enriched utterances"),
        ("gold", "C360, analytics and audit"),
        ("rag", "Policy wordings, playbooks, product catalog"),
    ]:
        sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SP}{schema} COMMENT {esc(comment)}")
        ok(f"schema {SP}{schema}")


def create_tables():
    step("Creating tables")

    ddl = {
        # ---------------- bronze
        f"{tfqn('bronze', 'raw_utterances')}": """
            call_id STRING, seq INT, ts TIMESTAMP, ts_offset_seconds DOUBLE,
            duration_seconds DOUBLE, speaker STRING, text STRING,
            audio_file STRING, scenario INT, customer_id STRING,
            claim_reference STRING
        """,
        # ---------------- silver
        f"{tfqn('silver', 'enriched_utterances')}": """
            call_id STRING, seq INT, ts TIMESTAMP, speaker STRING, text STRING,
            customer_id STRING, sentiment STRING, sentiment_score DOUBLE,
            intent STRING, is_question BOOLEAN, trigger_intent STRING,
            entities STRING, vulnerability_signal BOOLEAN,
            vulnerability_reason STRING, fraud_signal BOOLEAN,
            fraud_reason STRING, enriched_at TIMESTAMP
        """,
        # ---------------- gold: C360 read-model source
        f"{tfqn('gold', 'c360_profile')}": """
            customer_id STRING, name STRING, address_line1 STRING, city STRING,
            postcode STRING, mobile_last3 STRING, tenure_years DOUBLE,
            segment STRING, policies STRING, policy_count INT,
            multi_policy BOOLEAN, open_claims STRING, open_claim_count INT,
            claims_last_24m INT, sentiment_trend STRING,
            vulnerability_status STRING, vulnerability_flag BOOLEAN,
            arrears BOOLEAN, preferred_contact STRING, profile_source STRING,
            last_synced TIMESTAMP
        """,
        f"{tfqn('gold', 'interaction_history')}": """
            interaction_id STRING, customer_id STRING, channel STRING,
            ts TIMESTAMP, summary STRING, outcome STRING, sentiment STRING,
            handler STRING
        """,
        f"{tfqn('gold', 'policies')}": """
            customer_id STRING, policy_number STRING, policy_type STRING,
            cover_level STRING, buildings_excess INT, contents_excess INT,
            contents_sum_insured INT, single_article_limit INT,
            start_date STRING, renewal_date STRING, annual_premium DOUBLE,
            no_claims_years INT, addons_held STRING, property STRING,
            payment_method STRING, specified_items STRING
        """,
        f"{tfqn('gold', 'claims')}": """
            customer_id STRING, claim_reference STRING, policy_number STRING,
            claim_type STRING, description STRING, incident_date STRING,
            date_reported STRING, value_estimate DOUBLE, excess INT,
            settlement_authorised DOUBLE, status STRING, sla_breach BOOLEAN,
            sla_breach_days INT, is_open BOOLEAN, fraud_referral BOOLEAN,
            fraud_indicators STRING, coverage_issue STRING,
            adjuster_referral_reason STRING, queue_entry_date STRING
        """,
        # ---------------- gold: runtime / audit
        f"{tfqn('gold', 'recommendation_queue')}": """
            rec_id STRING, call_id STRING, customer_id STRING,
            utterance_seq INT, utterance_ts TIMESTAMP, rec_type STRING,
            action_text STRING, source_doc STRING, source_clause STRING,
            confidence DOUBLE, trigger_intent STRING, warning_flag BOOLEAN,
            warning_reason STRING, status STRING, created_at TIMESTAMP
        """,
        f"{tfqn('gold', 'nba_decision_trace')}": """
            decision_id STRING, call_id STRING, utterance_seq INT,
            trigger_intent STRING, candidates STRING, guardrails_fired STRING,
            selected_rec_id STRING, reasoning STRING, latency_ms INT,
            created_at TIMESTAMP
        """,
        f"{tfqn('gold', 'suggestion_feedback')}": """
            rec_id STRING, call_id STRING, operator_id STRING, action STRING,
            rating STRING, note STRING, ts TIMESTAMP
        """,
        f"{tfqn('gold', 'operator_queries')}": """
            query_id STRING, call_id STRING, operator_id STRING,
            question STRING, answer STRING, source_doc STRING,
            source_clause STRING, latency_ms INT, ts TIMESTAMP
        """,
        f"{tfqn('gold', 'guardrail_audit')}": """
            audit_id STRING, call_id STRING, rec_id STRING, guardrail STRING,
            fired BOOLEAN, reason STRING, operator_action STRING,
            ts TIMESTAMP
        """,
        f"{tfqn('gold', 'outcome_capture')}": """
            rec_id STRING, call_id STRING, converted BOOLEAN,
            csat_actual DOUBLE, csat_predicted DOUBLE, operator_action STRING,
            ts TIMESTAMP
        """,
        # Post-call wrap write-back from the console (starts empty; the app writes here).
        f"{tfqn('gold', 'call_outcome')}": """
            call_id STRING, customer_id STRING, disposition STRING, summary STRING,
            follow_up STRING, written_back BOOLEAN, ts TIMESTAMP
        """,
        # ---------------- rag
        f"{tfqn('rag', 'policy_documents')}": """
            doc_id STRING, doc_path STRING, doc_title STRING,
            clause_id STRING, clause_title STRING, content STRING,
            doc_type STRING
        """,
        f"{tfqn('rag', 'product_catalog')}": """
            product_id STRING, name STRING, text STRING,
            annual_premium_from DOUBLE, source_doc STRING,
            source_clause STRING, compliance_sensitive BOOLEAN,
            why_relevant_signals STRING
        """,
        f"{tfqn('rag', 'eligibility_matrix')}": """
            customer_id STRING, customer_name STRING, scenario INT,
            vulnerability_flag BOOLEAN, product_id STRING,
            product_name STRING, eligible BOOLEAN, eligibility_reasons STRING,
            propensity_score DOUBLE, propensity_signals STRING,
            compliance_sensitive BOOLEAN, requires_warning BOOLEAN
        """,
    }

    for table, cols in ddl.items():
        sql(f"DROP TABLE IF EXISTS {table}")
        # CDF on the runtime tables so the Lakebase sync can pick up changes.
        props = ""
        # These gold tables feed the Lakebase sync and need CDF. Their basenames
        # are unique to gold, so this matches in both schema modes.
        if any(k in table for k in ("gold.recommendation_queue", "gold_recommendation_queue",
                                    "gold.c360_profile", "gold_c360_profile",
                                    "gold.interaction_history", "gold_interaction_history",
                                    "gold.nba_decision_trace", "gold_nba_decision_trace")):
            props = " TBLPROPERTIES (delta.enableChangeDataFeed = true)"
        sql(f"CREATE TABLE {table} ({cols}){props}")
        ok(table.split(".", 1)[1])


def load_c360():
    step("Loading C360 profiles")
    rows = load_generated("c360_profile.json")
    for r in rows:
        r["policies"] = r["policies"]      # serialised as JSON by esc()
        r["open_claims"] = r["open_claims"]
    cols = ["customer_id", "name", "address_line1", "city", "postcode",
            "mobile_last3", "tenure_years", "segment", "policies",
            "policy_count", "multi_policy", "open_claims", "open_claim_count",
            "claims_last_24m", "sentiment_trend", "vulnerability_status",
            "vulnerability_flag", "arrears", "preferred_contact",
            "profile_source", "last_synced"]
    insert_rows(f"{tfqn('gold', 'c360_profile')}", cols, rows, label="c360")


def load_interactions():
    step("Loading interaction history")
    rows = load_generated("interaction_history.json")
    cols = ["interaction_id", "customer_id", "channel", "ts", "summary",
            "outcome", "sentiment", "handler"]
    insert_rows(f"{tfqn('gold', 'interaction_history')}", cols, rows,
                label="interactions")


def load_policies():
    step("Loading policies")
    rows = load_generated("policies.json")
    for r in rows:
        r["addons_held"] = r.get("addons_held", [])
        r["specified_items"] = r.get("specified_items", [])
    cols = ["customer_id", "policy_number", "policy_type", "cover_level",
            "buildings_excess", "contents_excess", "contents_sum_insured",
            "single_article_limit", "start_date", "renewal_date",
            "annual_premium", "no_claims_years", "addons_held", "property",
            "payment_method", "specified_items"]
    insert_rows(f"{tfqn('gold', 'policies')}", cols, rows, label="policies")


def load_claims():
    step("Loading claims")
    rows = load_generated("claims.json")
    for r in rows:
        r["is_open"] = r.get("open")
        r["fraud_indicators"] = r.get("fraud_indicators", [])
    cols = ["customer_id", "claim_reference", "policy_number", "claim_type",
            "description", "incident_date", "date_reported", "value_estimate",
            "excess", "settlement_authorised", "status", "sla_breach",
            "sla_breach_days", "is_open", "fraud_referral", "fraud_indicators",
            "coverage_issue", "adjuster_referral_reason", "queue_entry_date"]
    insert_rows(f"{tfqn('gold', 'claims')}", cols, rows, label="claims")


def load_utterances():
    step("Loading raw utterances (bronze)")
    calls = load_generated("transcripts.json")
    rows = []
    for call in calls:
        for u in call["utterances"]:
            rows.append({
                "call_id": u["call_id"],
                "seq": u["seq"],
                "ts": u["ts"].replace("Z", ""),
                "ts_offset_seconds": u["ts_offset_seconds"],
                "duration_seconds": u["duration_seconds"],
                "speaker": u["speaker"],
                "text": u["text"],
                "audio_file": u["audio_file"],
                "scenario": call["scenario"],
                "customer_id": call["customer_id"],
                "claim_reference": call["claim_reference"],
            })
    cols = ["call_id", "seq", "ts", "ts_offset_seconds", "duration_seconds",
            "speaker", "text", "audio_file", "scenario", "customer_id",
            "claim_reference"]
    insert_rows(f"{tfqn('bronze', 'raw_utterances')}", cols, rows,
                batch_size=60, label="utterances")


def load_products():
    step("Loading product catalog")
    rows = load_generated("product_catalog_vs.json")
    for r in rows:
        r["why_relevant_signals"] = r.get("why_relevant_signals", [])
    cols = ["product_id", "name", "text", "annual_premium_from", "source_doc",
            "source_clause", "compliance_sensitive", "why_relevant_signals"]
    insert_rows(f"{tfqn('rag', 'product_catalog')}", cols, rows, label="products")


def load_eligibility():
    step("Loading eligibility matrix")
    matrix = load_generated("eligibility_matrix.json")
    rows = []
    for entry in matrix:
        for p in entry["products"]:
            rows.append({
                "customer_id": entry["customer_id"],
                "customer_name": entry["customer_name"],
                "scenario": entry["scenario"],
                "vulnerability_flag": entry["vulnerability_flag"],
                "product_id": p["product_id"],
                "product_name": p["product_name"],
                "eligible": p["eligible"],
                "eligibility_reasons": p["eligibility_reasons"],
                "propensity_score": p["propensity_score"],
                "propensity_signals": p["propensity_signals"],
                "compliance_sensitive": p["compliance_sensitive"],
                "requires_warning": p["requires_warning"],
            })
    cols = ["customer_id", "customer_name", "scenario", "vulnerability_flag",
            "product_id", "product_name", "eligible", "eligibility_reasons",
            "propensity_score", "propensity_signals", "compliance_sensitive",
            "requires_warning"]
    insert_rows(f"{tfqn('rag', 'eligibility_matrix')}", cols, rows,
                label="eligibility")


def verify():
    step("Verifying row counts")
    checks = [
        ("gold.c360_profile", 20),
        ("gold.interaction_history", 21),
        ("gold.policies", 21),
        ("gold.claims", 4),
        ("bronze.raw_utterances", 243),
        ("rag.product_catalog", 8),
        ("rag.eligibility_matrix", 32),
    ]
    all_ok = True
    for table, expected in checks:
        layer, name = table.split(".", 1)
        rows = sql(f"SELECT COUNT(*) FROM {tfqn(layer, name)}")
        actual = int(rows[0][0])
        flag = "OK " if actual == expected else "!! "
        if actual != expected:
            all_ok = False
        print(f"    {flag} {table:<32} {actual:>4} (expected {expected})")

    # Guardrail precondition: scenario 3 must be flagged and have warned products.
    rows = sql(f"""
        SELECT scenario, vulnerability_flag,
               SUM(CASE WHEN eligible THEN 1 ELSE 0 END) AS eligible_ct,
               SUM(CASE WHEN eligible AND requires_warning THEN 1 ELSE 0 END) AS warned_ct
        FROM {tfqn('rag', 'eligibility_matrix')}
        GROUP BY scenario, vulnerability_flag ORDER BY scenario
    """)
    print("\n    Guardrail preconditions:")
    for r in rows:
        print(f"      scenario {r[0]}  vuln={r[1]:<5} eligible={r[2]:<2} warned={r[3]}")

    return all_ok


def main():
    print("=" * 64)
    print("DEPLOY: data foundation -> Unity Catalog")
    print("=" * 64)

    create_catalog_and_schemas()
    create_tables()
    load_c360()
    load_interactions()
    load_policies()
    load_claims()
    load_utterances()
    load_products()
    load_eligibility()
    good = verify()

    print("\n" + "=" * 64)
    print("DATA DEPLOYMENT COMPLETE" if good else "DEPLOYMENT COMPLETED WITH COUNT MISMATCHES")
    print("=" * 64)
    return 0 if good else 1


if __name__ == "__main__":
    sys.exit(main())
