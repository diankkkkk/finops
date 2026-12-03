#!/usr/bin/env python3
"""Generate deterministic reference data: customers, accounts, wallets, synthetic_sanctions."""

import os
import random
import sys
from datetime import datetime, timedelta
import logging

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import uc_io  # noqa: E402 — shared UC read/write (data lands in Unity Catalog, no CSV)

SEED = 42
DEMO_DATE = datetime(2026, 9, 15)
logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
log = logging.getLogger(__name__)
rng = random.Random(SEED)


def main():
    """Generate and save all reference data."""

    # Customers
    customers = []
    named = [
        ("Acme Manufacturing", "United States", "Manufacturing", "MEDIUM", "VERIFIED"),
        ("Nova Shipping Ltd", "United Kingdom", "Shipping", "MEDIUM", "VERIFIED"),
        ("Atlas Energy", "Canada", "Energy", "LOW", "VERIFIED"),
        ("Global Retail Corp", "Australia", "Retail", "LOW", "VERIFIED"),
        ("Orion Pharmaceuticals", "Switzerland", "Pharmaceuticals", "HIGH", "VERIFIED"),
    ]

    for legal_name, country, industry, risk_rating, kyc_status in named:
        customer_id = f"CUST_{len(customers) + 1:04d}"
        customers.append({
            "customer_id": customer_id,
            "legal_name": legal_name,
            "country": country,
            "industry": industry,
            "risk_rating": risk_rating,
            "kyc_status": kyc_status,
            "beneficial_owner": f"BO_{customer_id}",
            "customer_since": str((DEMO_DATE - timedelta(days=rng.randint(365, 1825))).date()),
            "expected_monthly_volume": str(rng.uniform(100_000, 50_000_000)),
        })

    industries = ["Technology", "Finance", "Healthcare", "Energy", "Retail", "Manufacturing"]
    countries = ["United States", "UK", "Canada", "Germany", "France", "Japan", "Australia", "Singapore", "Hong Kong"]

    for i in range(95):
        customer_id = f"CUST_{len(customers) + 1:04d}"
        customers.append({
            "customer_id": customer_id,
            "legal_name": f"{rng.choice(['Alpha', 'Beta', 'Gamma', 'Delta', 'Epsilon'])} Corp {i:03d}",
            "country": rng.choice(countries),
            "industry": rng.choice(industries),
            "risk_rating": rng.choice(["LOW", "MEDIUM", "HIGH"]),
            "kyc_status": rng.choice(["VERIFIED", "PENDING", "REVIEW"]),
            "beneficial_owner": f"BO_CUST_{len(customers) + 1:04d}",
            "customer_since": str((DEMO_DATE - timedelta(days=rng.randint(365, 1825))).date()),
            "expected_monthly_volume": str(rng.uniform(100_000, 50_000_000)),
        })

    # Accounts
    accounts = []
    currencies = ["USD", "EUR", "GBP", "SGD"]
    bank_locations = ["New York", "London", "Singapore", "Hong Kong"]
    account_types = ["DDA", "OPERATING", "LIQUIDITY", "NOSTRO"]

    for cust in customers:
        num_accounts = rng.randint(1, 3)
        for _ in range(num_accounts):
            account_id = f"ACC_{len(accounts) + 1:05d}"
            accounts.append({
                "account_id": account_id,
                "customer_id": cust["customer_id"],
                "currency": rng.choice(currencies),
                "account_type": rng.choice(account_types),
                "balance": str(rng.uniform(1_000_000, 500_000_000)),
                "country": cust["country"],
                "bank_location": rng.choice(bank_locations),
            })

    # Wallets
    wallets = []
    customers_by_id = {c["customer_id"]: c for c in customers}

    # Acme wallets
    acme = next(c for c in customers if c["legal_name"] == "Acme Manufacturing")
    acme_sg_account = next((a for a in accounts if a["customer_id"] == acme["customer_id"] and a["bank_location"] == "Singapore"), None)
    if not acme_sg_account:
        acme_sg_account = {"account_id": f"ACC_{len(accounts) + 1:05d}", "customer_id": acme["customer_id"], "bank_location": "Singapore", "currency": "USD"}
        accounts.append(acme_sg_account)

    acme_us_account = next((a for a in accounts if a["customer_id"] == acme["customer_id"] and a["bank_location"] == "New York"), None)
    if not acme_us_account:
        acme_us_account = {"account_id": f"ACC_{len(accounts) + 1:05d}", "customer_id": acme["customer_id"], "bank_location": "New York", "currency": "USD"}
        accounts.append(acme_us_account)

    wallets.append({
        "wallet_id": "wallet_acme_sg",
        "customer_id": acme["customer_id"],
        "account_id": acme_sg_account["account_id"],
        "wallet_address": "0xAcmeSG0001",
        "currency": "USD",
        "wallet_status": "ACTIVE",
        "created_at": str(DEMO_DATE - timedelta(days=30)),
    })

    wallets.append({
        "wallet_id": "wallet_acme_us",
        "customer_id": acme["customer_id"],
        "account_id": acme_us_account["account_id"],
        "wallet_address": "0xAcmeUS0001",
        "currency": "USD",
        "wallet_status": "ACTIVE",
        "created_at": str(DEMO_DATE - timedelta(days=30)),
    })

    # Nova wallets
    nova = next(c for c in customers if c["legal_name"] == "Nova Shipping Ltd")
    nova_account = next((a for a in accounts if a["customer_id"] == nova["customer_id"]), None)
    if not nova_account:
        nova_account = {"account_id": f"ACC_{len(accounts) + 1:05d}", "customer_id": nova["customer_id"]}
        accounts.append(nova_account)

    wallets.append({
        "wallet_id": "wallet_nova_main",
        "customer_id": nova["customer_id"],
        "account_id": nova_account["account_id"],
        "wallet_address": "0xNovaMain",
        "currency": "USD",
        "wallet_status": "ACTIVE",
        "created_at": str(DEMO_DATE - timedelta(days=30)),
    })

    wallets.append({
        "wallet_id": "wallet_nova_b",
        "customer_id": nova["customer_id"],
        "account_id": nova_account["account_id"],
        "wallet_address": "0xNovaB",
        "currency": "USD",
        "wallet_status": "ACTIVE",
        "created_at": str(DEMO_DATE - timedelta(days=30)),
    })

    wallets.append({
        "wallet_id": "wallet_nova_c",
        "customer_id": nova["customer_id"],
        "account_id": nova_account["account_id"],
        "wallet_address": "0xNovaC",
        "currency": "USD",
        "wallet_status": "ACTIVE",
        "created_at": str(DEMO_DATE - timedelta(days=4)),
    })

    # Random wallets
    for i in range(120 - len(wallets)):
        cust = rng.choice(customers)
        cust_accounts = [a for a in accounts if a["customer_id"] == cust["customer_id"]]
        if cust_accounts:
            account_id = rng.choice(cust_accounts)["account_id"]
        else:
            account_id = rng.choice(accounts)["account_id"]

        wallets.append({
            "wallet_id": f"wallet_{i + 1:04d}",
            "customer_id": cust["customer_id"],
            "account_id": account_id,
            "wallet_address": f"0x{i:040x}",
            "currency": rng.choice(currencies),
            "wallet_status": rng.choice(["ACTIVE", "FROZEN", "CLOSED"]),
            "created_at": str(DEMO_DATE - timedelta(days=rng.randint(1, 60))),
        })

    # Sanctions
    sanctions = [
        {"entity_name": "Northland Trading Co", "country": "Northland", "sanction_program": "DEMO", "risk_level": "HIGH"},
        {"entity_name": "Zephyrian Holdings LLC", "country": "Zephyria", "sanction_program": "DEMO", "risk_level": "CRITICAL"},
        {"entity_name": "Kragistan Finance Ltd", "country": "Kragistan", "sanction_program": "DEMO", "risk_level": "CRITICAL"},
        {"entity_name": "Port Vexport Services", "country": "Port Vexport", "sanction_program": "DEMO", "risk_level": "HIGH"},
    ]

    # Write straight to Unity Catalog reference tables (no local CSV).
    cat = uc_io.CATALOG
    w = uc_io.client()
    uc_io.write_rows(w, customers, f"{cat}.reference.customers")
    uc_io.write_rows(w, accounts, f"{cat}.reference.accounts")
    uc_io.write_rows(w, wallets, f"{cat}.reference.wallets")
    uc_io.write_rows(w, sanctions, f"{cat}.reference.synthetic_sanctions")

    log.info(f"Wrote reference data to UC ({cat}.reference): {len(customers)} customers, "
             f"{len(accounts)} accounts, {len(wallets)} wallets, {len(sanctions)} sanctions")
    return customers, accounts, wallets, sanctions


if __name__ == "__main__":
    main()
