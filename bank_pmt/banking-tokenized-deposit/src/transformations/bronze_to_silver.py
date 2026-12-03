"""Transform bronze to silver: enriched tokenized transactions and unified payments."""

import logging
from typing import List, Dict, Tuple
from datetime import datetime
import pandas as pd

log = logging.getLogger(__name__)


def build_token_transactions_enriched(
    blockchain_df: pd.DataFrame,
    wallets_df: pd.DataFrame,
    customers_df: pd.DataFrame,
    accounts_df: pd.DataFrame,
) -> pd.DataFrame:
    """Enrich blockchain transactions with wallet → customer/KYC/BO/risk/geo/account."""

    enriched = blockchain_df.copy()

    # Map from_wallet to customer/KYC/etc
    wallets_by_addr = {w["wallet_address"]: w for _, w in wallets_df.iterrows()}
    customers_by_id = {c["customer_id"]: c for _, c in customers_df.iterrows()}
    accounts_by_id = {a["account_id"]: a for _, a in accounts_df.iterrows()}

    from_customer_ids = []
    from_customer_names = []
    from_countries = []
    from_risk_ratings = []
    from_kyc_statuses = []
    from_beneficial_owners = []
    from_account_ids = []
    wallet_ages = []

    for _, row in enriched.iterrows():
        from_wallet_id = row.get("from_wallet")
        wallet = wallets_by_addr.get(from_wallet_id)

        if wallet:
            customer_id = wallet.get("customer_id")
            from_customer_ids.append(customer_id)

            customer = customers_by_id.get(customer_id, {})
            from_customer_names.append(customer.get("legal_name", ""))
            from_countries.append(customer.get("country", ""))
            from_risk_ratings.append(customer.get("risk_rating", ""))
            from_kyc_statuses.append(customer.get("kyc_status", ""))
            from_beneficial_owners.append(customer.get("beneficial_owner", ""))

            account_id = wallet.get("account_id")
            from_account_ids.append(account_id)

            # Wallet age
            created_at = wallet.get("created_at")
            event_ts = row.get("event_timestamp")
            if created_at and event_ts:
                age_days = (event_ts - created_at).days
            else:
                age_days = 0
            wallet_ages.append(age_days)
        else:
            from_customer_ids.append(None)
            from_customer_names.append(None)
            from_countries.append(None)
            from_risk_ratings.append(None)
            from_kyc_statuses.append(None)
            from_beneficial_owners.append(None)
            from_account_ids.append(None)
            wallet_ages.append(None)

    enriched["from_customer_id"] = from_customer_ids
    enriched["from_customer_name"] = from_customer_names
    enriched["from_country"] = from_countries
    enriched["from_risk_rating"] = from_risk_ratings
    enriched["from_kyc_status"] = from_kyc_statuses
    enriched["from_beneficial_owner"] = from_beneficial_owners
    enriched["from_account_id"] = from_account_ids
    enriched["wallet_age_days"] = wallet_ages

    # to_customer (simpler: just ID)
    to_customer_ids = []
    to_customer_names = []
    to_countries = []
    for _, row in enriched.iterrows():
        to_wallet_id = row.get("to_wallet")
        wallet = wallets_by_addr.get(to_wallet_id)
        if wallet:
            customer_id = wallet.get("customer_id")
            to_customer_ids.append(customer_id)
            customer = customers_by_id.get(customer_id, {})
            to_customer_names.append(customer.get("legal_name", ""))
            to_countries.append(customer.get("country", ""))
        else:
            to_customer_ids.append(None)
            to_customer_names.append(None)
            to_countries.append(None)

    enriched["to_customer_id"] = to_customer_ids
    enriched["to_customer_name"] = to_customer_names
    enriched["to_country"] = to_countries

    # Select final columns
    enriched = enriched[[
        "tx_hash", "block_number", "event_timestamp", "transaction_type", "status",
        "from_wallet", "to_wallet", "amount", "currency", "smart_contract",
        "from_customer_id", "from_customer_name", "from_country",
        "to_customer_id", "to_customer_name", "to_country",
        "from_risk_rating", "from_kyc_status", "from_beneficial_owner",
        "from_account_id", "wallet_age_days"
    ]]

    log.info(f"Built {len(enriched)} enriched token transactions")
    return enriched


def build_payment_events_unified(
    blockchain_df: pd.DataFrame,
    core_payments_df: pd.DataFrame,
    wallets_df: pd.DataFrame,
    accounts_df: pd.DataFrame,
    customers_df: pd.DataFrame,
) -> pd.DataFrame:
    """Normalize SWIFT/FEDWIRE/ACH/TOKENIZED into one schema."""

    unified_rows = []

    # Tokenized payments from blockchain
    wallets_by_addr = {w["wallet_address"]: w for _, w in wallets_df.iterrows()}
    accounts_by_id = {a["account_id"]: a for _, a in accounts_df.iterrows()}
    customers_by_id = {c["customer_id"]: c for _, c in customers_df.iterrows()}

    for _, tx in blockchain_df.iterrows():
        from_wallet = wallets_by_addr.get(tx.get("from_wallet"), {})
        to_wallet = wallets_by_addr.get(tx.get("to_wallet"), {})

        from_cust = customers_by_id.get(from_wallet.get("customer_id"), {})
        to_cust = customers_by_id.get(to_wallet.get("customer_id"), {})

        from_account = accounts_by_id.get(from_wallet.get("account_id"), {})
        to_account = accounts_by_id.get(to_wallet.get("account_id"), {})

        unified_rows.append({
            "transaction_id": tx.get("tx_hash"),
            "event_timestamp": tx.get("event_timestamp"),
            "rail": "TOKENIZED",
            "customer_id": from_wallet.get("customer_id"),
            "counterparty": to_wallet.get("customer_id"),
            "source_account": from_wallet.get("account_id"),
            "source_wallet": tx.get("from_wallet"),
            "destination_account": to_wallet.get("account_id"),
            "destination_wallet": tx.get("to_wallet"),
            "amount": tx.get("amount"),
            "currency": tx.get("currency"),
            "source_country": from_cust.get("country", ""),
            "destination_country": to_cust.get("country", ""),
            "transaction_type": tx.get("transaction_type"),
            "status": tx.get("status"),
        })

    # Traditional payments
    for _, payment in core_payments_df.iterrows():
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
            "amount": payment.get("amount"),
            "currency": payment.get("currency"),
            "source_country": customer.get("country", ""),
            "destination_country": payment.get("counterparty_country", ""),
            "transaction_type": payment.get("payment_type"),
            "status": payment.get("status", "POSTED"),
        })

    unified_df = pd.DataFrame(unified_rows)
    log.info(f"Built {len(unified_df)} unified payment events ({len([r for r in unified_rows if r['rail'] == 'TOKENIZED'])} tokenized, {len([r for r in unified_rows if r['rail'] != 'TOKENIZED'])} traditional)")
    return unified_df
