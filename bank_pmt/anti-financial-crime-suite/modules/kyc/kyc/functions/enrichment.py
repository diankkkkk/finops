"""KYC enrichment + ownership — Unity Catalog function DDL over the AFC governed tables.

The corporate-lane and entity-verification tools (AMLR Arts. 51-68). Entity data comes from the
integration-supplied ``silver.customers_legal_entities``. Ownership resolution reads the KYC-written
``gold.ownership_structures`` edges (populated during a prior resolution run), so
resolve_ubo/screen_all_parties operate on the module's own governed output.

Risk scoring is not here (it is the Risk Engine's job — KYC reads v_customers_current, see
risk_engine_client.py); there is no account-creation tool (no accounts table — the cdd_records
decision row IS the onboarding outcome).
"""
from __future__ import annotations

from agent_framework.schema import fq


def enrichment_function_ddl(catalog: str, schema: str) -> list[str]:
    """CREATE FUNCTION statements for KYC's enrichment/ownership tools, bound to ``{catalog}``."""
    c = catalog
    return [
        # ── company_filings / lookup_kvk_registry → silver.customers_legal_entities ──
        # afc has no separate registry table; the entity's registry facts ARE its integration row.
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'company_filings')}(
            search_name STRING COMMENT 'Legal name of the entity to look up'
        )
        RETURNS TABLE(
            customer_id STRING, legal_name STRING, legal_form STRING,
            country_of_creation STRING, registration_number STRING, lei STRING,
            registered_office_address STRING
        )
        COMMENT 'KYC entity verification: return the registry facts for a legal-entity customer from the integration-supplied customers_legal_entities. Empty = entity not found in the customer master.'
        RETURN
            SELECT customer_id, legal_name, legal_form, country_of_creation,
                   registration_number, lei, registered_office_address
            FROM {fq(c, 'silver', 'customers_legal_entities')}
            WHERE lower(legal_name) LIKE lower(concat('%', search_name, '%'))
        """,
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'lookup_registry')}(
            search STRING COMMENT 'Registration number OR legal name of the entity to look up'
        )
        RETURNS TABLE(
            customer_id STRING, legal_name STRING, legal_form STRING,
            registration_number STRING, country_of_creation STRING,
            legal_representatives ARRAY<STRING>, nominee_shareholders ARRAY<STRING>,
            nominee_directors ARRAY<STRING>
        )
        COMMENT 'KYC corporate-lane registry lookup by registration number or legal name, from customers_legal_entities. Returns legal form, representatives, and any nominee shareholders and nominee directors (screened downstream). Use first in the corporate lane to verify the entity.'
        RETURN
            SELECT customer_id, legal_name, legal_form, registration_number, country_of_creation,
                   legal_representatives, nominee_shareholders, nominee_directors
            FROM {fq(c, 'silver', 'customers_legal_entities')}
            WHERE length(trim(search)) > 0
              AND (registration_number = search OR lower(legal_name) LIKE lower(concat('%', search, '%')))
        """,
        # ── ownership_lookup → gold.ownership_structures (latest resolution run's edges) ──
        f"""
        CREATE OR REPLACE FUNCTION {fq(c, schema, 'ownership_lookup')}(
            p_customer_id STRING COMMENT 'customer_id of the legal entity whose ownership chain to read'
        )
        RETURNS TABLE(
            resolution_id STRING, chain_depth INT, parent_party_name STRING, parent_party_type STRING,
            child_party_name STRING, child_party_type STRING, ownership_percentage DECIMAL(5,2),
            control_via_other_means BOOLEAN, is_nominee BOOLEAN
        )
        COMMENT 'Read the ownership-chain edges for an entity from gold.ownership_structures (AMLR Arts. 51-68), most recent resolution first then by depth. Each edge carries the limb it qualifies under — a stake, control by other means (AMLR Art. 53), or a nominee holding (AMLR Art. 22(1)(b)) — because resolution applies the limbs and an edge returned without them resolves to nobody. Empty = no resolution run recorded yet. (The caller takes the latest resolution_id run; a single flat query keeps this SQL-UDF-parameter-safe.)'
        RETURN
            SELECT resolution_id, chain_depth, parent_party_name, parent_party_type,
                   child_party_name, child_party_type, ownership_percentage,
                   control_via_other_means, is_nominee
            FROM {fq(c, 'gold', 'ownership_structures')}
            WHERE legal_entity_customer_id = p_customer_id
            ORDER BY resolved_at DESC, chain_depth
        """,
        # UBO resolution is kyc.core.ubo_resolution, not a UC function: it walks the chain
        # to natural persons, multiplies indirect stakes, and applies the AMLR Art. 52 ownership / AMLR Art. 53
        # control / AMLR Art. 22(2) SMO limbs — off-Spark and unit-testable. The agent's local resolve_ubo
        # tool calls it, feeding it the edge set ownership_lookup returns, on every path.
    ]
