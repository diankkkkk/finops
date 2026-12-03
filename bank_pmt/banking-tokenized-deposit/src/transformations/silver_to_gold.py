"""Transform silver to gold: business analytics tables."""

import logging
from typing import List, Dict, Tuple
from datetime import datetime, timedelta
from collections import defaultdict
import pandas as pd
import uuid

from src.aml.transaction_monitoring import evaluate_customer_risk
from src.aml.sanctions import screen_name
from src.reconciliation.reconciliation_engine import match_tokenized_to_core
from src.liquidity.liquidity_engine import compute_liquidity_positions
from src.aml.risk_scoring import compute_composite_risk

log = logging.getLogger(__name__)

DEMO_DATE = datetime(2026, 9, 15)


def build_transaction_360(
    unified_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    reconciliation_df: pd.DataFrame,
    aml_scores: Dict[str, int],
    sanctions_scores: Dict[str, int],
) -> pd.DataFrame:
    """Build transaction_360: one row per transaction with full context."""

    rows = []
    for _, tx in unified_df.iterrows():
        transaction_id = tx.get("transaction_id")
        customer_id = tx.get("customer_id")

        customer = customers_df[customers_df["customer_id"] == customer_id].iloc[0] if len(customers_df[customers_df["customer_id"] == customer_id]) > 0 else {}

        recon = reconciliation_df[reconciliation_df["transaction_id"] == transaction_id].iloc[0] if len(reconciliation_df[reconciliation_df["transaction_id"] == transaction_id]) > 0 else {}

        aml_score = aml_scores.get(customer_id, 0)
        sanctions_score = sanctions_scores.get(customer_id, 0)

        rows.append({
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
            "sanctions_score": sanctions_score,
            "liquidity_impact": tx.get("amount") if tx.get("transaction_type") == "CREDIT" else -tx.get("amount"),
            "reconciliation_status": recon.get("reconciliation_status", "UNKNOWN"),
        })

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} transaction_360 rows")
    return df


def build_customer_risk_360(
    unified_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    aml_scores: Dict[str, int],
    alert_counts: Dict[str, int],
) -> pd.DataFrame:
    """Build customer_risk_360: customer-level risk rollup."""

    rows = []
    for _, customer in customers_df.iterrows():
        customer_id = customer.get("customer_id")

        # Transactions for this customer
        cust_txs = unified_df[unified_df["customer_id"] == customer_id]

        # Counts
        txn_count_30d = len(cust_txs)
        total_volume_30d = cust_txs["amount"].sum() if len(cust_txs) > 0 else 0
        tokenized_volume_30d = cust_txs[cust_txs["rail"] == "TOKENIZED"]["amount"].sum()
        traditional_volume_30d = cust_txs[cust_txs["rail"] != "TOKENIZED"]["amount"].sum()

        # Cross-rail flag
        has_tokenized = len(cust_txs[cust_txs["rail"] == "TOKENIZED"]) > 0
        has_traditional = len(cust_txs[cust_txs["rail"] != "TOKENIZED"]) > 0
        cross_rail_flag = has_tokenized and has_traditional

        rows.append({
            "customer_id": customer_id,
            "customer_name": customer.get("legal_name", ""),
            "country": customer.get("country", ""),
            "risk_rating": customer.get("risk_rating", ""),
            "kyc_status": customer.get("kyc_status", ""),
            "aml_risk_score": aml_scores.get(customer_id, 0),
            "risk_band": "CRITICAL" if aml_scores.get(customer_id, 0) >= 80 else "HIGH" if aml_scores.get(customer_id, 0) >= 60 else "MEDIUM" if aml_scores.get(customer_id, 0) >= 30 else "LOW",
            "alert_count": alert_counts.get(customer_id, 0),
            "critical_alert_count": 1 if aml_scores.get(customer_id, 0) >= 80 and alert_counts.get(customer_id, 0) > 0 else 0,
            "cross_rail_flag": cross_rail_flag,
            "txn_count_30d": txn_count_30d,
            "total_volume_30d": total_volume_30d,
            "tokenized_volume_30d": tokenized_volume_30d,
            "traditional_volume_30d": traditional_volume_30d,
        })

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} customer_risk_360 rows")
    return df


def build_liquidity_positions(
    accounts_df: pd.DataFrame,
    unified_df: pd.DataFrame,
    demo_date: datetime = DEMO_DATE,
) -> pd.DataFrame:
    """Build liquidity_positions from accounts and transactions."""

    positions = defaultdict(lambda: {
        "opening_liquidity": 0,
        "traditional_inflows": 0,
        "traditional_outflows": 0,
        "tokenized_inflows": 0,
        "tokenized_outflows": 0,
        "fx_impact": 0,
        "securities_settlement": 0,
    })

    # Opening: from accounts
    for _, account in accounts_df.iterrows():
        key = (account.get("bank_location", ""), account.get("currency", ""))
        positions[key]["opening_liquidity"] += account.get("balance", 0)

    # Process transactions
    for _, tx in unified_df.iterrows():
        # For now, assume inflows if CREDIT, outflows if DEBIT
        # Tokenized transactions: assume outflow from source, inflow to dest
        rail = tx.get("rail", "")
        amount = tx.get("amount", 0)

        # Simplified: only track source location
        # For Acme scenario: wallet_acme_sg → wallet_acme_us
        # This needs bank_location from wallet → account mapping

        if rail == "TOKENIZED":
            # Source: outflow
            key = (tx.get("source_country", ""), tx.get("currency", ""))  # Placeholder
            positions[key]["tokenized_outflows"] += amount
        else:
            if tx.get("transaction_type") == "CREDIT":
                key = (tx.get("source_country", ""), tx.get("currency", ""))
                positions[key]["traditional_inflows"] += amount
            else:
                key = (tx.get("source_country", ""), tx.get("currency", ""))
                positions[key]["traditional_outflows"] += amount

    # Compute current_liquidity
    rows = []
    for (location, currency), pos in positions.items():
        current = (
            pos["opening_liquidity"]
            + pos["traditional_inflows"]
            - pos["traditional_outflows"]
            + pos["tokenized_inflows"]
            - pos["tokenized_outflows"]
            + pos["fx_impact"]
            + pos["securities_settlement"]
        )

        rows.append({
            "bank_location": location,
            "currency": currency,
            "as_of_date": demo_date.date(),
            "opening_liquidity": pos["opening_liquidity"],
            "traditional_inflows": pos["traditional_inflows"],
            "traditional_outflows": pos["traditional_outflows"],
            "tokenized_inflows": pos["tokenized_inflows"],
            "tokenized_outflows": pos["tokenized_outflows"],
            "fx_impact": pos["fx_impact"],
            "securities_settlement": pos["securities_settlement"],
            "current_liquidity": current,
            "forecast_liquidity": current,
        })

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} liquidity_positions rows")
    return df


def build_aml_alerts(
    alert_data: List[Dict],
) -> pd.DataFrame:
    """Build aml_alerts from computed alerts."""

    rows = []
    for alert in alert_data:
        alert_id = f"ALERT_{uuid.uuid4().hex[:8].upper()}"
        rows.append({
            "alert_id": alert_id,
            "customer_id": alert.get("customer_id"),
            "customer_name": alert.get("customer_name"),
            "event_timestamp": alert.get("event_timestamp", DEMO_DATE),
            "aml_risk_score": alert.get("aml_score"),
            "risk_band": alert.get("risk_band"),
            "rules_triggered": alert.get("rules_triggered", ""),
            "total_amount": alert.get("total_amount"),
            "rail_mix": alert.get("rail_mix", ""),
            "cross_rail": alert.get("cross_rail", False),
            "transaction_ids": alert.get("transaction_ids", ""),
            "narrative": alert.get("narrative", ""),
        })

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} aml_alerts rows")
    return df


def build_reconciliation_status(
    unified_df: pd.DataFrame,
    recon_matches: Dict[str, Dict],
) -> pd.DataFrame:
    """Build reconciliation_status from matched transactions."""

    rows = []
    for transaction_id, match_info in recon_matches.items():
        tx_data = unified_df[unified_df["transaction_id"] == transaction_id]
        if len(tx_data) == 0:
            continue

        tx = tx_data.iloc[0]
        rows.append({
            "transaction_id": transaction_id,
            "tx_hash": transaction_id if tx.get("rail") == "TOKENIZED" else None,
            "payment_id": transaction_id if tx.get("rail") != "TOKENIZED" else None,
            "event_timestamp": tx.get("event_timestamp"),
            "amount": tx.get("amount"),
            "currency": tx.get("currency"),
            "blockchain_status": tx.get("status") if tx.get("rail") == "TOKENIZED" else None,
            "core_status": tx.get("status") if tx.get("rail") != "TOKENIZED" else None,
            "reconciliation_status": match_info.get("reconciliation_status"),
            "exception_value": match_info.get("exception_value", 0),
        })

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} reconciliation_status rows")
    return df


def build_cross_rail_activity(
    alert_data: List[Dict],
) -> pd.DataFrame:
    """Build cross_rail_activity from alerts."""

    rows = []
    for alert in alert_data:
        if alert.get("cross_rail"):
            rows.append({
                "customer_id": alert.get("customer_id"),
                "customer_name": alert.get("customer_name"),
                "window_start": alert.get("window_start", DEMO_DATE),
                "window_end": alert.get("window_end", DEMO_DATE),
                "elapsed_minutes": alert.get("elapsed_minutes", 0),
                "tokenized_amount": alert.get("tokenized_amount", 0),
                "traditional_amount": alert.get("traditional_amount", 0),
                "total_amount": alert.get("total_amount", 0),
                "rails_used": alert.get("rail_mix", ""),
                "wallet_count": alert.get("wallet_count", 0),
                "alert_id": alert.get("alert_id", ""),
            })

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} cross_rail_activity rows")
    return df


def build_executive_metrics(
    unified_df: pd.DataFrame,
    reconciliation_df: pd.DataFrame,
    aml_alerts_df: pd.DataFrame,
    demo_date: datetime = DEMO_DATE,
) -> pd.DataFrame:
    """Build executive_metrics: one row per day."""

    # Filter to demo_date only (or all data for now)
    tokenized_txs = unified_df[unified_df["rail"] == "TOKENIZED"]
    traditional_txs = unified_df[unified_df["rail"] != "TOKENIZED"]

    tokenized_volume = tokenized_txs["amount"].sum()
    traditional_volume = traditional_txs["amount"].sum()
    total_volume = tokenized_volume + traditional_volume

    tokenized_share = tokenized_volume / total_volume if total_volume > 0 else 0

    matched = len(reconciliation_df[reconciliation_df["reconciliation_status"] == "MATCHED"])
    total_txs = len(reconciliation_df)
    recon_rate = matched / total_txs if total_txs > 0 else 0

    exception_value = reconciliation_df["exception_value"].sum()

    rows = [{
        "metric_date": demo_date.date(),
        "tokenized_volume": tokenized_volume,
        "traditional_volume": traditional_volume,
        "total_volume": total_volume,
        "tokenized_share": tokenized_share,
        "tokenized_txn_count": len(tokenized_txs),
        "traditional_txn_count": len(traditional_txs),
        "active_wallets": len(unified_df[unified_df["rail"] == "TOKENIZED"]["source_wallet"].unique()),
        "aml_alerts": len(aml_alerts_df),
        "critical_aml_alerts": len(aml_alerts_df[aml_alerts_df["risk_band"] == "CRITICAL"]),
        "cross_rail_alerts": len(aml_alerts_df[aml_alerts_df["cross_rail"] == True]),
        "recon_exceptions": len(reconciliation_df[reconciliation_df["reconciliation_status"] != "MATCHED"]),
        "recon_exception_value": exception_value,
        "reconciliation_rate": recon_rate,
    }]

    df = pd.DataFrame(rows)
    log.info(f"Built {len(df)} executive_metrics rows")
    return df
