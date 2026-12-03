"""KYC Unity Catalog function DDL — the module's own onboarding-time tools.

`all_function_ddl(catalog, schema)` returns every CREATE FUNCTION statement KYC registers: the
screening tools (read the effective-dated list/reference tables) + the enrichment/ownership tools
(read customers_legal_entities and KYC's own gold ownership tables). Registered by
``modules/kyc/notebooks/setup.py``; bound by the agent via UCFunctionToolkit.

These are KYC-OWNED functions — other modules integrate with KYC through its tables, not by calling
these. Risk scoring is NOT here (delegated to the Risk Engine endpoint); account creation is NOT here
(no accounts table — the cdd_records decision row is the outcome).
"""
from __future__ import annotations

from kyc.functions.enrichment import enrichment_function_ddl
from kyc.functions.screening import screening_function_ddl


def all_function_ddl(catalog: str, schema: str) -> list[str]:
    """Every KYC UC function CREATE statement, bound to ``{catalog}.{schema}``."""
    return screening_function_ddl(catalog, schema) + enrichment_function_ddl(catalog, schema)
