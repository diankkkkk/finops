#!/usr/bin/env python3
"""Generate deterministic bronze transactions."""

import os
import random
import sys
from datetime import datetime, timedelta
import logging

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uc_io  # noqa: E402 — shared UC read/write (data lands in Unity Catalog, no CSV)

SEED = 42
DEMO_DATE = datetime(2026, 9, 15)
WINDOW_START = DEMO_DATE - timedelta(days=30)
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)
rng = random.Random(SEED)


def main():
    """Generate all bronze data and write it to Unity Catalog."""

    # Read reference data back from UC (deterministic order), not local CSV.
    cat = uc_io.CATALOG
    w = uc_io.client()
    customers = uc_io.read_rows(w, f"{cat}.reference.customers", order_by="customer_id")
    wallets = uc_io.read_rows(w, f"{cat}.reference.wallets", order_by="wallet_id")
    accounts = uc_io.read_rows(w, f"{cat}.reference.accounts", order_by="account_id")

    # Blockchain transactions
    blockchain = []

    # Scenario 1: Acme $50M
    blockchain.append({
        "tx_hash": "0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f",
        "block_number": "18500000",
        "event_timestamp": str(DEMO_DATE.replace(hour=10, minute=30, second=0)),
        "from_wallet": "0xAcmeSG0001",
        "to_wallet": "0xAcmeUS0001",
        "token": "USDT",
        "amount": "50000000.0",
        "currency": "USD",
        "smart_contract": "0xTokenDeposit001",
        "transaction_type": "TRANSFER",
        "status": "SETTLED",
    })

    # Scenario 2: Nova cross-rail
    base_time = DEMO_DATE.replace(hour=14, minute=0, second=0)
    blockchain.append({
        "tx_hash": "0xNova001",
        "block_number": "18500001",
        "event_timestamp": str(base_time),
        "from_wallet": "0xNovaMain",
        "to_wallet": "0xNovaB",
        "token": "USDT",
        "amount": "8000000.0",
        "currency": "USD",
        "smart_contract": "0xTokenDeposit001",
        "transaction_type": "TRANSFER",
        "status": "SETTLED",
    })

    blockchain.append({
        "tx_hash": "0xNova002",
        "block_number": "18500002",
        "event_timestamp": str(base_time + timedelta(minutes=15)),
        "from_wallet": "0xNovaB",
        "to_wallet": "0xNovaC",
        "token": "USDT",
        "amount": "7900000.0",
        "currency": "USD",
        "smart_contract": "0xTokenDeposit001",
        "transaction_type": "TRANSFER",
        "status": "SETTLED",
    })

    blockchain.append({
        "tx_hash": "0xNova003",
        "block_number": "18500003",
        "event_timestamp": str(base_time + timedelta(minutes=26)),
        "from_wallet": "0xNovaC",
        "to_wallet": "0xCounterpartyHRJ001",
        "token": "USDT",
        "amount": "4000000.0",
        "currency": "USD",
        "smart_contract": "0xTokenDeposit001",
        "transaction_type": "TRANSFER",
        "status": "SETTLED",
    })

    # Random transactions
    for i in range(2997):
        from_wallet = rng.choice(wallets)
        to_wallet = rng.choice(wallets)
        event_ts = WINDOW_START + timedelta(
            seconds=rng.randint(0, int((DEMO_DATE - WINDOW_START).total_seconds()))
        )

        blockchain.append({
            "tx_hash": f"0x{i:064x}",
            "block_number": str(18500000 + i),
            "event_timestamp": str(event_ts),
            "from_wallet": from_wallet["wallet_address"],
            "to_wallet": to_wallet["wallet_address"],
            "token": "USDT",
            "amount": str(rng.uniform(10_000, 50_000_000)),
            "currency": from_wallet["currency"],
            "smart_contract": "0xTokenDeposit001",
            "transaction_type": rng.choice(["TRANSFER", "TOKENIZE", "REDEEM"]),
            "status": rng.choice(["SETTLED", "PENDING"]),
        })

    # Core payments
    core_payments = []

    # Scenario 1: Acme core
    acme = next(c for c in customers if c["legal_name"] == "Acme Manufacturing")
    acme_account = next((a for a in accounts if a["customer_id"] == acme["customer_id"]), None)

    core_payments.append({
        "payment_id": "PAY_0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f",
        "customer_id": acme["customer_id"],
        "account_id": acme_account["account_id"] if acme_account else "ACC_00001",
        "event_timestamp": str(DEMO_DATE.replace(hour=10, minute=30, second=0)),
        "amount": "50000000.0",
        "currency": "USD",
        "payment_type": "DEBIT",
        "counterparty": "Acme US Entity",
        "counterparty_country": "United States",
        "channel": "TOKENIZED",
    })

    # Scenario 2: Nova SWIFT
    nova = next(c for c in customers if c["legal_name"] == "Nova Shipping Ltd")
    nova_account = next((a for a in accounts if a["customer_id"] == nova["customer_id"]), None)

    core_payments.append({
        "payment_id": "PAY_Nova_SWIFT",
        "customer_id": nova["customer_id"],
        "account_id": nova_account["account_id"] if nova_account else "ACC_00002",
        "event_timestamp": str(base_time + timedelta(minutes=37)),
        "amount": "3900000.0",
        "currency": "USD",
        "payment_type": "DEBIT",
        "counterparty": "Zephyrian Holdings LLC",
        "counterparty_country": "Zephyria",
        "channel": "SWIFT",
    })

    # Random payments
    for i in range(4998):
        cust = rng.choice(customers)
        cust_accounts = [a for a in accounts if a["customer_id"] == cust["customer_id"]]
        if cust_accounts:
            account_id = rng.choice(cust_accounts)["account_id"]
        else:
            account_id = rng.choice(accounts)["account_id"]

        event_ts = WINDOW_START + timedelta(
            seconds=rng.randint(0, int((DEMO_DATE - WINDOW_START).total_seconds()))
        )

        core_payments.append({
            "payment_id": f"PAY_{i:08d}",
            "customer_id": cust["customer_id"],
            "account_id": account_id,
            "event_timestamp": str(event_ts),
            "amount": str(rng.uniform(1_000, 100_000_000)),
            "currency": rng.choice(["USD", "EUR", "GBP", "SGD"]),
            "payment_type": rng.choice(["CREDIT", "DEBIT"]),
            "counterparty": f"Counterparty_{i:05d}",
            "counterparty_country": rng.choice(
                ["United States", "UK", "Germany", "France", "Canada", "Northland", "Zephyria", "Kragistan"]
            ),
            "channel": rng.choice(["SWIFT", "FEDWIRE", "ACH", "TOKENIZED"]),
        })

    # KYC events
    kyc = []
    for cust in customers:
        cust_since = datetime.strptime(cust["customer_since"], "%Y-%m-%d") if isinstance(cust["customer_since"], str) else cust["customer_since"]
        kyc.append({
            "kyc_event_id": f"KYC_{cust['customer_id']}_01",
            "customer_id": cust["customer_id"],
            "event_timestamp": str(cust_since),
            "event_type": "ONBOARD",
            "kyc_status": cust["kyc_status"],
            "reviewer": "KYC_TEAM",
        })

    # FX transactions
    fx = []
    currencies = ["USD", "EUR", "GBP", "SGD"]
    for i in range(100):
        cust = rng.choice(customers)
        base_currency = rng.choice(currencies)
        quote_currency = rng.choice([c for c in currencies if c != base_currency])

        fx.append({
            "fx_id": f"FX_{i:06d}",
            "customer_id": cust["customer_id"],
            "event_timestamp": str(WINDOW_START + timedelta(seconds=rng.randint(0, int((DEMO_DATE - WINDOW_START).total_seconds())))),
            "base_currency": base_currency,
            "quote_currency": quote_currency,
            "base_amount": str(rng.uniform(1_000_000, 50_000_000)),
            "quote_amount": str(rng.uniform(1_000_000, 50_000_000)),
            "rate": str(rng.uniform(0.8, 1.2)),
            "bank_location": rng.choice(["New York", "London", "Singapore", "Hong Kong"]),
        })

    # Write
    # Write straight to Unity Catalog bronze tables (no local CSV).
    uc_io.write_rows(w, blockchain, f"{cat}.bronze.blockchain_transactions")
    uc_io.write_rows(w, core_payments, f"{cat}.bronze.core_payments")
    uc_io.write_rows(w, kyc, f"{cat}.bronze.kyc_events")
    uc_io.write_rows(w, fx, f"{cat}.bronze.fx_transactions")

    log.info(f"Saved bronze data: {len(blockchain)} blockchain, {len(core_payments)} core payments, {len(kyc)} kyc, {len(fx)} fx")


if __name__ == "__main__":
    main()
