"""Deterministic scripted-demo constants — single source of truth for the two
scripted flows. These mirror the seeded data contract (docs/data_model.md); the
narrative steps are fixed while the final proof panels are fetched live."""

DEMO_DATE = "2026-09-15"

# ---- Scenario 1: 0xc88f6344…6579507f — Acme $50M US -> SG intragroup transfer ----
TOKENIZED_STEPS = [
    {"n": 1,  "key": "initiated",   "title": "Payment initiated",       "detail": "Acme Manufacturing treasury initiates a $50M USD intragroup transfer, New York → Singapore.", "store": "Client"},
    {"n": 2,  "key": "tokenized",   "title": "Deposit tokenized",       "detail": "$50M debited from the New York DDA is minted 1:1 as a deposit token in wallet 0xAcmeUS0001.", "store": "Core + Chain"},
    {"n": 3,  "key": "transfer",    "title": "On-chain transfer",       "detail": "Token transfers wallet_acme_us → wallet_acme_sg on-chain.", "store": "Chain"},
    {"n": 4,  "key": "settled",     "title": "Settled on-chain",        "detail": "Blockchain finality reached in seconds. tx_hash 0xc88f6344…6579507f status SETTLED.", "store": "Chain"},
    {"n": 5,  "key": "ingested",    "title": "Ingested to lakehouse",   "detail": "Raw on-chain + core events land in bronze, then normalize into silver.payment_events_unified.", "store": "Lakehouse"},
    {"n": 6,  "key": "wallet",      "title": "Wallet resolved",         "detail": "Wallet resolved to the legal entity Acme Manufacturing (KYC VERIFIED, risk LOW).", "store": "Lakehouse"},
    {"n": 7,  "key": "aml",         "title": "AML screened",            "detail": "Composite AML rules run. Only LARGE_TRANSACTION fires → score 20 → band LOW. Benign treasury movement.", "store": "Lakehouse"},
    {"n": 8,  "key": "liquidity",   "title": "Liquidity updated",       "detail": "New York USD −$50M (tokenized outflow); Singapore USD +$50M (tokenized inflow).", "store": "Lakehouse"},
    {"n": 9,  "key": "reconciled",  "title": "Core reconciled",         "detail": "Blockchain SETTLED matched to core POSTED → reconciliation MATCHED, exception $0.", "store": "Lakehouse"},
    {"n": 10, "key": "available",   "title": "Transaction 360 available", "detail": "Full governed context — who, why, risk, liquidity impact — available to ops, compliance and Genie.", "store": "Control Tower"},
]

# ---- Scenario 2: Nova Shipping Ltd — CRITICAL cross-rail layering chain ----
# Fixed micro-chain within a ~37-minute window on DEMO_DATE (matches AML-0001).
NOVA_CHAIN = [
    {"seq": 1, "time": "14:00", "rail": "TOKENIZED", "from": "wallet_nova_main", "to": "wallet_nova_b", "amount": 8_000_000,  "note": "Large tokenized transfer"},
    {"seq": 2, "time": "14:15", "rail": "TOKENIZED", "from": "wallet_nova_b",    "to": "wallet_nova_c", "amount": 7_900_000,  "note": "Layering; just under the $10M monitoring threshold"},
    {"seq": 3, "time": "14:26", "rail": "TOKENIZED", "from": "wallet_nova_c",    "to": "HRJ counterparty (Zephyria)", "amount": 4_000_000, "note": "New wallet (4 days) → high-risk jurisdiction"},
    {"seq": 4, "time": "14:37", "rail": "SWIFT",     "from": "Nova core account", "to": "HRJ counterparty (Zephyria)", "amount": 3_900_000, "note": "Cross-rail: SWIFT wire 11 min after the tokenized leg"},
]

NOVA_STEPS = [
    {"n": 1, "title": "Leg 1 — $8.0M tokenized",  "detail": "wallet_nova_main → wallet_nova_b. LARGE_TRANSACTION trips (> $5M)."},
    {"n": 2, "title": "Leg 2 — $7.9M tokenized",  "detail": "wallet_nova_b → wallet_nova_c, just under $10M. RAPID_MOVEMENT + STRUCTURING pattern."},
    {"n": 3, "title": "Leg 3 — $4.0M tokenized",  "detail": "wallet_nova_c (age 4 days) → high-risk jurisdiction. NEW_WALLET + HIGH_RISK_JURISDICTION."},
    {"n": 4, "title": "Leg 4 — $3.9M SWIFT",      "detail": "Off-chain SWIFT wire to the same jurisdiction, 11 min later. CROSS_RAIL_MOVEMENT + VELOCITY_ANOMALY."},
    {"n": 5, "title": "CRITICAL alert raised",       "detail": "6 rules → score 100 → band CRITICAL. gold.aml_alerts row AML-0001 created."},
    {"n": 6, "title": "Case opened in Lakebase",     "detail": "aml_cases CASE-1001 auto-opened (OPEN, CRITICAL), assigned to the MLRO queue with investigator notes."},
]

SHOWCASE_QUESTIONS = [
    "Why did New York liquidity fall and was any of the activity suspicious?",
    "Tell me everything we know about 0xc88f6344cb90653686787279cdafc114e6acaecfb685ab1a69660a7b6579507f.",
]
