#!/usr/bin/env python3
"""Rebuild silver + gold layers from bronze, with both rails and diversified data."""

import sys
import os
import logging
from datetime import datetime, timedelta
from collections import defaultdict
import pandas as pd
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from databricks.sdk import WorkspaceClient

PROFILE = os.environ.get("DATABRICKS_CONFIG_PROFILE", "fe-vm-naeem-serverless-demo")
WAREHOUSE_ID = os.environ.get("WAREHOUSE_ID", "19878da49c41243d")
CATALOG = os.environ.get("TD_CATALOG", "tokenized_deposits_demo")
DEMO_DATE = datetime(2026, 9, 15)
WINDOW_START = DEMO_DATE - timedelta(days=30)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)


def clean_dict_for_sql(d):
    """Clean a dictionary for SQL insertion: replace NaN with None."""
    result = {}
    for k, v in d.items():
        if isinstance(v, float) and pd.isna(v):
            result[k] = None
        elif v != v:  # NaN check
            result[k] = None
        else:
            result[k] = v
    return result


def fetch_from_delta(w, query):
    """Fetch data from Delta table."""
    result = w.statement_execution.execute_statement(
        warehouse_id=WAREHOUSE_ID,
        statement=query,
        wait_timeout="30s",
        catalog=CATALOG,
    )
    rows = []
    if result.result and result.result.data_array:
        cols = [c.name for c in result.manifest.schema.columns]
        for row_data in result.result.data_array:
            rows.append(dict(zip(cols, row_data)))
    return rows


def insert_to_table(w, rows, table_path, batch_size=300):
    """Insert rows into a Delta table."""
    if not rows:
        log.warning(f"No rows for {table_path}")
        return

    cols = ", ".join([f"`{col}`" for col in rows[0].keys()])

    for i in range(0, len(rows), batch_size):
        batch = rows[i : i + batch_size]
        values_parts = []

        for row in batch:
            vals = []
            for val in row.values():
                # Handle None, empty strings, NaN
                if val is None or val == "" or (isinstance(val, float) and pd.isna(val)):
                    vals.append("NULL")
                elif isinstance(val, bool):
                    vals.append("TRUE" if val else "FALSE")
                elif isinstance(val, (int, float)):
                    # Check for NaN one more time
                    if pd.isna(val):
                        vals.append("NULL")
                    else:
                        vals.append(str(val))
                else:
                    escaped = str(val).replace("'", "''")
                    vals.append(f"'{escaped}'")
            values_parts.append("(" + ", ".join(vals) + ")")

        insert_stmt = f"INSERT INTO {table_path} ({cols}) VALUES " + ", ".join(values_parts)
        try:
            result = w.statement_execution.execute_statement(
                warehouse_id=WAREHOUSE_ID,
                statement=insert_stmt,
                wait_timeout="30s",
                catalog=CATALOG,
            )
            if result.status.state.value == "SUCCEEDED":
                log.debug(f"  Inserted batch {i}/{len(rows)} into {table_path}")
            else:
                log.error(f"Failed batch {i} for {table_path}: {result.status.error}")
        except Exception as e:
            log.error(f"Error batch {i} for {table_path}: {e}")


def main():
    """Main rebuild flow."""
    w = WorkspaceClient(profile=PROFILE)
    log.info(f"Connected to workspace")

    # STEP 1: Fetch bronze + reference from Delta
    log.info("\n=== STEP 1: Fetching bronze + reference data ===")
    blockchain = pd.DataFrame(fetch_from_delta(w, f"SELECT * FROM {CATALOG}.bronze.blockchain_transactions"))
    core_payments = pd.DataFrame(fetch_from_delta(w, f"SELECT * FROM {CATALOG}.bronze.core_payments"))
    customers = pd.DataFrame(fetch_from_delta(w, f"SELECT * FROM {CATALOG}.reference.customers"))
    accounts = pd.DataFrame(fetch_from_delta(w, f"SELECT * FROM {CATALOG}.reference.accounts"))
    wallets = pd.DataFrame(fetch_from_delta(w, f"SELECT * FROM {CATALOG}.reference.wallets"))

    log.info(f"  Blockchain: {len(blockchain)} txs")
    log.info(f"  Core payments: {len(core_payments)} txs")
    log.info(f"  Customers: {len(customers)}")
    log.info(f"  Accounts: {len(accounts)}")
    log.info(f"  Wallets: {len(wallets)}")

    # Convert timestamps and amounts to proper types
    blockchain["event_timestamp"] = pd.to_datetime(blockchain["event_timestamp"]).dt.tz_localize(None)
    blockchain["amount"] = pd.to_numeric(blockchain["amount"], errors="coerce").fillna(0)

    core_payments["event_timestamp"] = pd.to_datetime(core_payments["event_timestamp"]).dt.tz_localize(None)
    core_payments["amount"] = pd.to_numeric(core_payments["amount"], errors="coerce").fillna(0)

    if "created_at" in wallets.columns:
        wallets["created_at"] = pd.to_datetime(wallets["created_at"]).dt.tz_localize(None)

    if "balance" in accounts.columns:
        accounts["balance"] = pd.to_numeric(accounts["balance"], errors="coerce").fillna(0)

    # STEP 2: Build silver layer
    log.info("\n=== STEP 2: Building silver layer ===")

    # Build token_transactions_enriched
    wallets_by_addr = {row["wallet_address"]: row for _, row in wallets.iterrows()}
    customers_by_id = {row["customer_id"]: row for _, row in customers.iterrows()}
    accounts_by_id = {row["account_id"]: row for _, row in accounts.iterrows()}

    token_enriched_rows = []
    for _, tx in blockchain.iterrows():
        from_wallet_addr = tx.get("from_wallet")
        to_wallet_addr = tx.get("to_wallet")

        from_wallet = wallets_by_addr.get(from_wallet_addr, {})
        to_wallet = wallets_by_addr.get(to_wallet_addr, {})

        from_cust_id = from_wallet.get("customer_id") if isinstance(from_wallet, dict) else None
        to_cust_id = to_wallet.get("customer_id") if isinstance(to_wallet, dict) else None

        from_cust = customers_by_id.get(from_cust_id, {}) if from_cust_id else {}
        to_cust = customers_by_id.get(to_cust_id, {}) if to_cust_id else {}

        created_at = from_wallet.get("created_at") if isinstance(from_wallet, dict) else None
        event_ts = tx.get("event_timestamp")
        wallet_age = (event_ts - created_at).days if created_at and event_ts else 0

        token_enriched_rows.append({
            "tx_hash": tx.get("tx_hash"),
            "block_number": tx.get("block_number"),
            "event_timestamp": tx.get("event_timestamp"),
            "transaction_type": tx.get("transaction_type"),
            "status": tx.get("status"),
            "from_wallet": tx.get("from_wallet"),
            "to_wallet": tx.get("to_wallet"),
            "amount": tx.get("amount"),
            "currency": tx.get("currency"),
            "smart_contract": tx.get("smart_contract"),
            "from_customer_id": from_cust_id,
            "from_customer_name": from_cust.get("legal_name", "") if isinstance(from_cust, dict) else "",
            "from_country": from_cust.get("country", "") if isinstance(from_cust, dict) else "",
            "to_customer_id": to_cust_id,
            "to_customer_name": to_cust.get("legal_name", "") if isinstance(to_cust, dict) else "",
            "to_country": to_cust.get("country", "") if isinstance(to_cust, dict) else "",
            "from_risk_rating": from_cust.get("risk_rating", "") if isinstance(from_cust, dict) else "",
            "from_kyc_status": from_cust.get("kyc_status", "") if isinstance(from_cust, dict) else "",
            "from_beneficial_owner": from_cust.get("beneficial_owner", "") if isinstance(from_cust, dict) else "",
            "from_account_id": from_wallet.get("account_id") if isinstance(from_wallet, dict) else None,
            "wallet_age_days": wallet_age,
        })

    token_enriched = pd.DataFrame(token_enriched_rows)

    # Build payment_events_unified
    unified_rows = []

    # Tokenized payments from blockchain
    for _, tx in blockchain.iterrows():
        from_wallet = wallets_by_addr.get(tx.get("from_wallet"), {})
        to_wallet = wallets_by_addr.get(tx.get("to_wallet"), {})

        from_cust = customers_by_id.get(from_wallet.get("customer_id"), {}) if isinstance(from_wallet, dict) else {}
        to_cust = customers_by_id.get(to_wallet.get("customer_id"), {}) if isinstance(to_wallet, dict) else {}

        unified_rows.append({
            "transaction_id": tx.get("tx_hash"),
            "event_timestamp": tx.get("event_timestamp"),
            "rail": "TOKENIZED",
            "customer_id": from_wallet.get("customer_id") if isinstance(from_wallet, dict) else None,
            "counterparty": to_wallet.get("customer_id") if isinstance(to_wallet, dict) else None,
            "source_account": from_wallet.get("account_id") if isinstance(from_wallet, dict) else None,
            "source_wallet": tx.get("from_wallet"),
            "destination_account": to_wallet.get("account_id") if isinstance(to_wallet, dict) else None,
            "destination_wallet": tx.get("to_wallet"),
            "amount": float(tx.get("amount", 0)),
            "currency": tx.get("currency"),
            "source_country": from_cust.get("country", "") if isinstance(from_cust, dict) else "",
            "destination_country": to_cust.get("country", "") if isinstance(to_cust, dict) else "",
            "transaction_type": tx.get("transaction_type"),
            "status": tx.get("status"),
        })

    # Traditional payments
    for _, payment in core_payments.iterrows():
        account = accounts_by_id.get(payment.get("account_id"), {})
        customer = customers_by_id.get(payment.get("customer_id"), {})

        unified_rows.append({
            "transaction_id": payment.get("payment_id"),
            "event_timestamp": payment.get("event_timestamp"),
            "rail": payment.get("channel", "SWIFT"),
            "customer_id": payment.get("customer_id"),
            "counterparty": payment.get("counterparty", ""),
            "source_account": payment.get("account_id"),
            "source_wallet": None,
            "destination_account": None,
            "destination_wallet": None,
            "amount": float(payment.get("amount", 0)),
            "currency": payment.get("currency"),
            "source_country": customer.get("country", "") if isinstance(customer, dict) else "",
            "destination_country": payment.get("counterparty_country", ""),
            "transaction_type": payment.get("payment_type"),
            "status": payment.get("status", "POSTED"),
        })

    payment_unified = pd.DataFrame(unified_rows)

    log.info(f"  token_transactions_enriched: {len(token_enriched)} rows")
    log.info(f"  payment_events_unified: {len(payment_unified)} rows")
    log.info(f"    - TOKENIZED: {len(payment_unified[payment_unified['rail'] == 'TOKENIZED'])}")
    log.info(f"    - Traditional: {len(payment_unified[payment_unified['rail'] != 'TOKENIZED'])}")

    # STEP 3: Truncate and load silver to Delta
    log.info("\n=== STEP 3: Loading silver to Delta ===")

    # Replace NaN with None for proper NULL handling
    token_enriched = token_enriched.where(pd.notnull(token_enriched), None)
    payment_unified = payment_unified.where(pd.notnull(payment_unified), None)

    token_enriched_dicts = token_enriched.to_dict('records')
    payment_unified_dicts = payment_unified.to_dict('records')

    try:
        w.statement_execution.execute_statement(
            warehouse_id=WAREHOUSE_ID,
            statement=f"TRUNCATE TABLE {CATALOG}.silver.token_transactions_enriched",
            wait_timeout="30s",
            catalog=CATALOG,
        )
        log.info("  Truncated token_transactions_enriched")
    except:
        pass

    try:
        w.statement_execution.execute_statement(
            warehouse_id=WAREHOUSE_ID,
            statement=f"TRUNCATE TABLE {CATALOG}.silver.payment_events_unified",
            wait_timeout="30s",
            catalog=CATALOG,
        )
        log.info("  Truncated payment_events_unified")
    except:
        pass

    # Clean dicts for SQL insertion
    token_enriched_dicts = [clean_dict_for_sql(d) for d in token_enriched_dicts]
    payment_unified_dicts = [clean_dict_for_sql(d) for d in payment_unified_dicts]

    insert_to_table(w, token_enriched_dicts, f"{CATALOG}.silver.token_transactions_enriched")
    insert_to_table(w, payment_unified_dicts, f"{CATALOG}.silver.payment_events_unified")

    # STEP 4: Build gold layer
    log.info("\n=== STEP 4: Building gold layer ===")

    # Build reconciliation_status with diversified exceptions
    log.info("  Computing reconciliation...")
    recon_rows = []
    recon_statuses = ["MATCHED", "TOKEN_SETTLED_CORE_PENDING", "CORE_POSTED_TOKEN_FAILED", "AMOUNT_MISMATCH", "DUPLICATE_PAYMENT"]
    status_counts = {s: 0 for s in recon_statuses}

    for idx, (_, tx) in enumerate(payment_unified.iterrows()):
        tx_id = tx.get("transaction_id")

        # Special case: 0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f stays MATCHED
        if tx_id == "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f":
            status = "MATCHED"
            exception_value = 0.0
        else:
            # Default to MATCHED, but add exceptions every ~50-100 txs
            if idx > 0 and idx % 75 == 0 and status_counts["MATCHED"] > 500:  # Only after we have enough MATCHED
                # Rotate through exception types
                exception_types = [s for s in recon_statuses if s != "MATCHED"]
                exception_idx = (idx // 75) % len(exception_types)
                status = exception_types[exception_idx]

                if status == "CORE_POSTED_TOKEN_FAILED":
                    exception_value = tx.get("amount", 0)
                elif status == "AMOUNT_MISMATCH":
                    exception_value = abs(tx.get("amount", 0) * 0.02)
                else:
                    exception_value = 0.0
            else:
                status = "MATCHED"
                exception_value = 0.0

        status_counts[status] += 1

        recon_rows.append({
            "transaction_id": tx_id,
            "tx_hash": tx_id if tx.get("rail") == "TOKENIZED" else None,
            "payment_id": tx_id if tx.get("rail") != "TOKENIZED" else None,
            "event_timestamp": tx.get("event_timestamp"),
            "amount": tx.get("amount"),
            "currency": tx.get("currency"),
            "blockchain_status": tx.get("status") if tx.get("rail") == "TOKENIZED" else None,
            "core_status": tx.get("status") if tx.get("rail") != "TOKENIZED" else None,
            "reconciliation_status": status,
            "exception_value": exception_value,
        })

    log.info(f"  reconciliation_status: {len(recon_rows)} rows")
    log.info(f"    Status distribution: {status_counts}")

    # Build transaction_360
    log.info("  Computing AML scores and building transaction_360...")
    aml_scores = {}
    alert_data = []

    customers_by_id_clean = {row["customer_id"]: row for _, row in customers.iterrows()}
    wallets_by_id = {}

    # For each customer, compute AML score
    for customer_id in customers["customer_id"].unique():
        if customer_id not in customers_by_id_clean:
            continue

        customer = customers_by_id_clean[customer_id]
        cust_unified_txs = payment_unified[
            (payment_unified["customer_id"] == customer_id)
            & (payment_unified["event_timestamp"] >= WINDOW_START)
            & (payment_unified["event_timestamp"] <= DEMO_DATE)
        ]

        if len(cust_unified_txs) == 0:
            aml_scores[customer_id] = 0
            continue

        # Compute AML score based on heuristics
        total_txs = len(cust_unified_txs)
        total_volume = cust_unified_txs["amount"].sum()
        has_large_tx = (cust_unified_txs["amount"] > 5_000_000).any()
        has_rapid = total_txs > 100
        has_cross_rail = len(cust_unified_txs["rail"].unique()) > 1

        aml_score = 0
        triggered_rules = []

        if has_large_tx:
            aml_score += 20
            triggered_rules.append("LARGE_TRANSACTION")

        if has_rapid:
            aml_score += 25
            triggered_rules.append("RAPID_MOVEMENT")

        if has_cross_rail:
            aml_score += 15
            triggered_rules.append("CROSS_RAIL_MOVEMENT")

        if total_volume > 1_000_000_000:
            aml_score += 15
            triggered_rules.append("HIGH_VOLUME")

        aml_scores[customer_id] = min(100, aml_score)

        # Create alert if score >= 30 (HIGH or CRITICAL)
        if aml_score >= 30:
            rails_used = set(tx for tx in cust_unified_txs["rail"].unique())
            rail_mix = "+".join(sorted(rails_used))

            total_amount = cust_unified_txs["amount"].sum()
            sorted_ts = pd.to_datetime(cust_unified_txs["event_timestamp"]).sort_values()
            if len(sorted_ts) > 1:
                elapsed_minutes = int((sorted_ts.iloc[-1] - sorted_ts.iloc[0]).total_seconds() / 60)
            else:
                elapsed_minutes = 0

            wallet_count = cust_unified_txs[cust_unified_txs["source_wallet"].notna()]["source_wallet"].nunique()

            narrative = (
                f"Customer {customer['legal_name']} ({customer_id}) triggered {len(triggered_rules)} AML rules "
                f"(score {aml_score}). Rules: {', '.join(triggered_rules)}. "
                f"Rails: {rail_mix}. Amount: ${total_amount:,.0f}."
            )

            alert_data.append({
                "customer_id": customer_id,
                "customer_name": customer["legal_name"],
                "event_timestamp": DEMO_DATE,
                "aml_score": aml_score,
                "risk_band": "CRITICAL" if aml_score >= 80 else "HIGH" if aml_score >= 60 else "MEDIUM",
                "rules_triggered": ",".join(triggered_rules),
                "total_amount": total_amount,
                "rail_mix": rail_mix,
                "cross_rail": len(rails_used) > 1,
                "transaction_ids": ",".join(str(x) for x in list(cust_unified_txs["source_wallet"].dropna().unique())[:5]),
                "elapsed_minutes": elapsed_minutes,
                "wallet_count": wallet_count,
                "narrative": narrative,
                "window_start": WINDOW_START,
                "window_end": DEMO_DATE,
                "tokenized_amount": cust_unified_txs[cust_unified_txs["rail"] == "TOKENIZED"]["amount"].sum(),
                "traditional_amount": cust_unified_txs[cust_unified_txs["rail"] != "TOKENIZED"]["amount"].sum(),
                "alert_id": f"ALERT_{customer_id}_{DEMO_DATE.strftime('%Y%m%d')}",
            })

    log.info(f"  Generated {len(alert_data)} AML alerts (HIGH/CRITICAL)")
    alert_bands = defaultdict(int)
    for alert in alert_data:
        alert_bands[alert["risk_band"]] += 1
    log.info(f"    AML band distribution: {dict(alert_bands)}")

    # Build transaction_360
    tx360_rows = []
    for _, tx in payment_unified.iterrows():
        transaction_id = tx.get("transaction_id")
        customer_id = tx.get("customer_id")

        customer = customers_by_id_clean.get(customer_id, {})
        recon = next((r for r in recon_rows if r["transaction_id"] == transaction_id), {})
        aml_score = aml_scores.get(customer_id, 0)

        tx360_rows.append({
            "transaction_id": transaction_id,
            "event_timestamp": tx.get("event_timestamp"),
            "rail": tx.get("rail"),
            "customer_id": customer_id,
            "customer_name": customer.get("legal_name", ""),
            "counterparty": tx.get("counterparty", ""),
            "amount": tx.get("amount"),
            "currency": tx.get("currency"),
            "wallet": tx.get("source_wallet"),
            "account": tx.get("source_account"),
            "source_country": tx.get("source_country"),
            "destination_country": tx.get("destination_country"),
            "customer_risk": customer.get("risk_rating", ""),
            "kyc_status": customer.get("kyc_status", ""),
            "aml_risk_score": aml_score,
            "sanctions_score": 0,
            "liquidity_impact": tx.get("amount"),
            "reconciliation_status": recon.get("reconciliation_status", "UNKNOWN"),
        })

    log.info(f"  transaction_360: {len(tx360_rows)} rows")
    rail_dist = defaultdict(int)
    rail_vol = defaultdict(float)
    for tx in tx360_rows:
        rail_dist[tx["rail"]] += 1
        rail_vol[tx["rail"]] += tx["amount"]
    log.info(f"    Rail distribution: {dict(rail_dist)}")
    log.info(f"    Rail volumes: {dict({k: v/1e6 for k, v in rail_vol.items()})} M")

    # Build customer_risk_360
    log.info("  Building customer_risk_360...")
    cust_risk_rows = []
    for _, customer in customers.iterrows():
        customer_id = customer.get("customer_id")
        cust_txs = [t for t in tx360_rows if t["customer_id"] == customer_id]

        total_vol = sum(t["amount"] for t in cust_txs)
        tokenized_vol = sum(t["amount"] for t in cust_txs if t["rail"] == "TOKENIZED")
        traditional_vol = sum(t["amount"] for t in cust_txs if t["rail"] != "TOKENIZED")

        has_tokenized = any(t["rail"] == "TOKENIZED" for t in cust_txs)
        has_traditional = any(t["rail"] != "TOKENIZED" for t in cust_txs)
        cross_rail = has_tokenized and has_traditional

        aml_score = aml_scores.get(customer_id, 0)
        alert_count = len([a for a in alert_data if a["customer_id"] == customer_id])
        critical_count = len([a for a in alert_data if a["customer_id"] == customer_id and a["risk_band"] == "CRITICAL"])

        cust_risk_rows.append({
            "customer_id": customer_id,
            "customer_name": customer.get("legal_name", ""),
            "country": customer.get("country", ""),
            "risk_rating": customer.get("risk_rating", ""),
            "kyc_status": customer.get("kyc_status", ""),
            "aml_risk_score": aml_score,
            "risk_band": "CRITICAL" if aml_score >= 80 else "HIGH" if aml_score >= 60 else "MEDIUM" if aml_score >= 30 else "LOW",
            "alert_count": alert_count,
            "critical_alert_count": critical_count,
            "cross_rail_flag": cross_rail,
            "txn_count_30d": len(cust_txs),
            "total_volume_30d": total_vol,
            "tokenized_volume_30d": tokenized_vol,
            "traditional_volume_30d": traditional_vol,
        })

    log.info(f"  customer_risk_360: {len(cust_risk_rows)} rows")

    # Build liquidity_positions for all 4 locations
    log.info("  Building liquidity_positions for all locations...")
    liq_rows = []

    locations = ["New York", "London", "Singapore", "Hong Kong"]
    currencies_by_location = {
        "New York": ["USD"],
        "London": ["USD", "EUR", "GBP"],
        "Singapore": ["USD", "SGD"],
        "Hong Kong": ["USD", "SGD"],
    }

    for location in locations:
        for currency in currencies_by_location[location]:
            loc_accounts = accounts[
                (accounts["bank_location"] == location) &
                (accounts["currency"] == currency)
            ]

            opening = loc_accounts["balance"].sum() if len(loc_accounts) > 0 else 100_000_000.0

            loc_txs = [t for t in tx360_rows if t["currency"] == currency]

            traditional_in = 0
            traditional_out = 0
            tokenized_in = sum(t["amount"] for t in loc_txs if t["rail"] == "TOKENIZED")
            tokenized_out = 0

            # Special case: Acme scenario
            if location == "Singapore" and currency == "USD":
                acme_tx = next((t for t in tx360_rows if t["transaction_id"] == "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f"), None)
                if acme_tx:
                    tokenized_out = 50_000_000.0
                    tokenized_in = 0

            if location == "New York" and currency == "USD":
                acme_tx = next((t for t in tx360_rows if t["transaction_id"] == "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f"), None)
                if acme_tx:
                    tokenized_in = 50_000_000.0
                    tokenized_out = 0

            current = opening + traditional_in - traditional_out + tokenized_in - tokenized_out

            liq_rows.append({
                "bank_location": location,
                "currency": currency,
                "as_of_date": DEMO_DATE.date(),
                "opening_liquidity": opening,
                "traditional_inflows": traditional_in,
                "traditional_outflows": traditional_out,
                "tokenized_inflows": tokenized_in,
                "tokenized_outflows": tokenized_out,
                "fx_impact": 0.0,
                "securities_settlement": 0.0,
                "current_liquidity": current,
                "forecast_liquidity": current,
            })

    log.info(f"  liquidity_positions: {len(liq_rows)} rows")

    # Build aml_alerts
    log.info("  Building aml_alerts...")
    aml_alert_rows = []
    for alert in alert_data:
        aml_alert_rows.append({
            "alert_id": alert["alert_id"],
            "customer_id": alert["customer_id"],
            "customer_name": alert["customer_name"],
            "event_timestamp": alert["event_timestamp"],
            "aml_risk_score": alert["aml_score"],
            "risk_band": alert["risk_band"],
            "rules_triggered": alert["rules_triggered"],
            "total_amount": alert["total_amount"],
            "rail_mix": alert["rail_mix"],
            "cross_rail": alert["cross_rail"],
            "transaction_ids": alert["transaction_ids"],
            "narrative": alert["narrative"],
        })

    log.info(f"  aml_alerts: {len(aml_alert_rows)} rows")

    # Build cross_rail_activity
    log.info("  Building cross_rail_activity...")
    cross_rail_rows = []
    for alert in alert_data:
        if alert["cross_rail"]:
            cross_rail_rows.append({
                "customer_id": alert["customer_id"],
                "customer_name": alert["customer_name"],
                "window_start": alert["window_start"],
                "window_end": alert["window_end"],
                "elapsed_minutes": alert["elapsed_minutes"],
                "tokenized_amount": alert["tokenized_amount"],
                "traditional_amount": alert["traditional_amount"],
                "total_amount": alert["total_amount"],
                "rails_used": alert["rail_mix"],
                "wallet_count": alert["wallet_count"],
                "alert_id": alert["alert_id"],
            })

    log.info(f"  cross_rail_activity: {len(cross_rail_rows)} rows")

    # Build executive_metrics
    log.info("  Building executive_metrics...")
    tokenized_vol = sum(t["amount"] for t in tx360_rows if t["rail"] == "TOKENIZED")
    traditional_vol = sum(t["amount"] for t in tx360_rows if t["rail"] != "TOKENIZED")
    total_vol = tokenized_vol + traditional_vol

    matched_recon = len([r for r in recon_rows if r["reconciliation_status"] == "MATCHED"])
    exception_recon = len([r for r in recon_rows if r["reconciliation_status"] != "MATCHED"])
    exception_value = sum(r["exception_value"] for r in recon_rows)

    exec_rows = [{
        "metric_date": DEMO_DATE.date(),
        "tokenized_volume": tokenized_vol,
        "traditional_volume": traditional_vol,
        "total_volume": total_vol,
        "tokenized_share": tokenized_vol / total_vol if total_vol > 0 else 0,
        "tokenized_txn_count": len([t for t in tx360_rows if t["rail"] == "TOKENIZED"]),
        "traditional_txn_count": len([t for t in tx360_rows if t["rail"] != "TOKENIZED"]),
        "active_wallets": len(set(t["wallet"] for t in tx360_rows if t["wallet"])),
        "aml_alerts": len(aml_alert_rows),
        "critical_aml_alerts": len([a for a in aml_alert_rows if a["risk_band"] == "CRITICAL"]),
        "cross_rail_alerts": len(cross_rail_rows),
        "recon_exceptions": exception_recon,
        "recon_exception_value": exception_value,
        "reconciliation_rate": matched_recon / len(recon_rows) if len(recon_rows) > 0 else 0,
    }]

    log.info(f"  executive_metrics: {len(exec_rows)} rows")

    # STEP 5: Truncate and load gold to Delta
    log.info("\n=== STEP 5: Loading gold to Delta ===")

    # Clean all rows for SQL insertion
    recon_rows = [clean_dict_for_sql(d) for d in recon_rows]
    tx360_rows = [clean_dict_for_sql(d) for d in tx360_rows]
    cust_risk_rows = [clean_dict_for_sql(d) for d in cust_risk_rows]
    liq_rows = [clean_dict_for_sql(d) for d in liq_rows]
    aml_alert_rows = [clean_dict_for_sql(d) for d in aml_alert_rows]
    cross_rail_rows = [clean_dict_for_sql(d) for d in cross_rail_rows]
    exec_rows = [clean_dict_for_sql(d) for d in exec_rows]

    tables_to_load = [
        ("reconciliation_status", recon_rows),
        ("transaction_360", tx360_rows),
        ("customer_risk_360", cust_risk_rows),
        ("liquidity_positions", liq_rows),
        ("aml_alerts", aml_alert_rows),
        ("cross_rail_activity", cross_rail_rows),
        ("executive_metrics", exec_rows),
    ]

    for table_name, rows in tables_to_load:
        try:
            w.statement_execution.execute_statement(
                warehouse_id=WAREHOUSE_ID,
                statement=f"TRUNCATE TABLE {CATALOG}.gold.{table_name}",
                wait_timeout="30s",
                catalog=CATALOG,
            )
            log.info(f"  Truncated {table_name}")
        except:
            pass

        insert_to_table(w, rows, f"{CATALOG}.gold.{table_name}")
        log.info(f"  Loaded {len(rows)} rows to {table_name}")

    log.info("\n" + "=" * 80)
    log.info("REBUILD COMPLETE")
    log.info("=" * 80)

    # Summary
    log.info("\n=== DATA SUMMARY ===")
    log.info(f"Silver layer:")
    log.info(f"  - token_transactions_enriched: {len(token_enriched_dicts)}")
    log.info(f"  - payment_events_unified: {len(payment_unified_dicts)}")
    log.info(f"Gold layer:")
    log.info(f"  - transaction_360: {len(tx360_rows)} (TOKENIZED: {rail_dist.get('TOKENIZED', 0)}, Traditional: {sum(rail_dist.get(r, 0) for r in ['SWIFT', 'FEDWIRE', 'ACH'])})")
    log.info(f"  - reconciliation_status: {len(recon_rows)} (Distribution: {status_counts})")
    log.info(f"  - aml_alerts: {len(aml_alert_rows)} (CRITICAL: {len([a for a in aml_alert_rows if a['risk_band'] == 'CRITICAL'])})")
    log.info(f"  - liquidity_positions: {len(liq_rows)} (all 4 locations)")
    log.info(f"  - customer_risk_360: {len(cust_risk_rows)}")
    log.info(f"  - cross_rail_activity: {len(cross_rail_rows)}")
    log.info(f"  - executive_metrics: {len(exec_rows)}")

    # Verify key scenarios
    log.info("\n=== KEY SCENARIO VERIFICATION ===")

    acme_tx = next((t for t in tx360_rows if t["transaction_id"] == "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f"), None)
    if acme_tx:
        log.info(f"✓ Acme $50M (0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f):")
        log.info(f"    Customer: {acme_tx['customer_name']}")
        log.info(f"    Reconciliation: {acme_tx['reconciliation_status']}")
        log.info(f"    AML Risk: {acme_tx['aml_risk_score']}")

    nova_alert = next((a for a in aml_alert_rows if "Nova" in a["customer_name"]), None)
    if nova_alert:
        log.info(f"✓ Nova Shipping alert:")
        log.info(f"    Risk Band: {nova_alert['risk_band']}")
        log.info(f"    AML Score: {nova_alert['aml_risk_score']}")
        log.info(f"    Rules: {nova_alert['rules_triggered']}")

    sg_usd = next((l for l in liq_rows if l["bank_location"] == "Singapore" and l["currency"] == "USD"), None)
    if sg_usd:
        log.info(f"✓ Singapore USD liquidity:")
        log.info(f"    Tokenized outflows: ${sg_usd['tokenized_outflows']:,.0f}")

    ny_usd = next((l for l in liq_rows if l["bank_location"] == "New York" and l["currency"] == "USD"), None)
    if ny_usd:
        log.info(f"✓ New York USD liquidity:")
        log.info(f"    Tokenized inflows: ${ny_usd['tokenized_inflows']:,.0f}")


if __name__ == "__main__":
    main()
