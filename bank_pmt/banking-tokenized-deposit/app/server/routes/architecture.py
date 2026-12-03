from fastapi import APIRouter
from ..config import CATALOG, WAREHOUSE_ID, LAKEBASE_INSTANCE, PGDATABASE, SERVING_ENDPOINT, GENIE_SPACE_ID

router = APIRouter()


@router.get("/architecture")
def architecture():
    return {
        "layers": [
            {"id": "clients", "title": "Clients — corporate treasurers", "kind": "client",
             "detail": "Acme Manufacturing (NY, SG), Nova Shipping Ltd, and 98+ corporates initiate payments.",
             "assets": ["Acme Manufacturing", "Nova Shipping Ltd", "Global Retail Corp"]},
            {"id": "rails", "title": "Traditional + tokenized rails", "kind": "rail",
             "detail": "SWIFT / FEDWIRE / ACH move money off-chain; the tokenized rail moves deposit tokens on-chain 1:1 backed by the core ledger.",
             "assets": ["SWIFT", "FEDWIRE", "ACH", "TOKENIZED"]},
            {"id": "lakehouse", "title": "Lakehouse — bronze / silver / gold", "kind": "lakehouse",
             "detail": "Raw on-chain + core events land in bronze, normalize into a single silver schema, and roll up into governed gold facts.",
             "assets": [f"{CATALOG}.gold.transaction_360", f"{CATALOG}.gold.aml_alerts",
                        f"{CATALOG}.gold.reconciliation_status", f"{CATALOG}.gold.liquidity_positions"]},
            {"id": "uc", "title": "Unity Catalog — governance", "kind": "uc",
             "detail": "One permission and lineage model across every table, with business definitions and tags (PII, AML, FINANCIAL) for humans and tools.",
             "assets": [CATALOG, "tags: PII · AML · FINANCIAL", "column comments"]},
            {"id": "ontology", "title": "Genie ontology — semantic layer", "kind": "ai",
             "detail": "13 business concepts (Customer, Account, Wallet, Financial Event, AML Alert, Liquidity Position...) with explicit joins and 12 metric views.",
             "assets": ["Customer ↔ Account ↔ Wallet", "Event ↔ Alert ↔ Cross-Rail", "12 gold metric views"]},
            {"id": "genie", "title": "Genie — natural-language questions", "kind": "ai",
             "detail": "Executives ask in plain English; Genie translates to governed SQL over the ontology. Falls back to the Foundation Model over curated results when a space is not attached.",
             "assets": [f"endpoint: {SERVING_ENDPOINT}", "space: " + (GENIE_SPACE_ID or "fallback via FM API")]},
            {"id": "apps", "title": "Analytics + Lakebase — Control Tower", "kind": "app",
             "detail": "This Databricks App serves executive analytics from gold and holds live operational state (AML cases, notes, exceptions) in Lakebase Postgres.",
             "assets": [f"warehouse {WAREHOUSE_ID}", f"lakebase {LAKEBASE_INSTANCE}/{PGDATABASE}",
                        "aml_cases · aml_case_notes · transaction_exceptions"]},
        ],
        "message": "Tokenization moved the money. It didn't move the hard part.",
    }
