"""
Single config surface for cap-markets-lp-reporting.

EVERY catalog / schema / warehouse / Lakebase / Vector-Search reference in this
repo resolves through here. Nothing else may hard-code them.

Why: this demo is built in one workspace and submitted to another (the Demo
Guild), where the catalog and shared infra differ. Re-pointing at submission
must be a config change, not a code change. Defaults are the generic Demo Guild
targets; the build workspace supplies its own resource names via env vars (see
SETUP.md / a local .env), so no workspace-specific identifier is baked in here.

`scripts/validate.py --config-lint` fails the build if a literal appears
outside this module.

Resolution order for every value: env var -> default. Env wins, so DAB
variables and the app's app.yaml can override without editing code.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(key: str, default: str) -> str:
    return os.environ.get(key, default)


@dataclass(frozen=True)
class DemoConfig:
    # ---- Unity Catalog -------------------------------------------------
    # Default is the Demo Guild catalog (wam_altinv, by sub-vertical).
    # BUILD: set LPR_CATALOG to your build workspace's catalog.
    catalog: str = field(default_factory=lambda: _env("LPR_CATALOG", "wam_altinv"))
    schema: str = field(default_factory=lambda: _env("LPR_SCHEMA", "cap_markets_lp_reporting"))

    # ---- Upstream: fund-ops (PRD 1). We consume its NAV + LP entities. ----
    # In the Guild workspace this is a peer schema in the same catalog.
    # In the build workspace we regenerate a faithful copy (see DATA_CONTRACT.md).
    fundops_catalog: str = field(default_factory=lambda: _env("LPR_FUNDOPS_CATALOG", "wam_altinv"))
    fundops_schema: str = field(default_factory=lambda: _env("LPR_FUNDOPS_SCHEMA", "cap_markets_buy_side_fund_ops"))

    # ---- Compute -------------------------------------------------------
    warehouse_id: str = field(default_factory=lambda: _env("LPR_WAREHOUSE_ID", "747ac11320499d14"))

    # ---- Lakebase (PREREQUISITE, not self-provisioned -- see SETUP.md) ----
    lakebase_instance: str = field(default_factory=lambda: _env("LPR_LAKEBASE_INSTANCE", "demo-lakebase"))
    lakebase_host: str = field(default_factory=lambda: _env("LPR_LAKEBASE_HOST", ""))
    lakebase_database: str = field(default_factory=lambda: _env("LPR_LAKEBASE_DATABASE", "databricks_postgres"))

    # ---- Vector Search (PREREQUISITE) ----------------------------------
    vs_endpoint: str = field(default_factory=lambda: _env("LPR_VS_ENDPOINT", "demo-vs-endpoint"))
    vs_index: str = field(default_factory=lambda: _env("LPR_VS_INDEX", "side_letters_idx"))
    embedding_model: str = field(default_factory=lambda: _env("LPR_EMBED_MODEL", "databricks-gte-large-en"))

    # ---- App / demo identity -------------------------------------------
    app_name: str = field(default_factory=lambda: _env("LPR_APP_NAME", "cap-markets-lp-reporting"))

    # ---- The story's fixed coordinates (see 06_master_plan.md) ----------
    reporting_period: str = field(default_factory=lambda: _env("LPR_PERIOD", "Q1 2026"))
    period_end: str = field(default_factory=lambda: _env("LPR_PERIOD_END", "2026-03-31"))
    hero_fund_id: str = field(default_factory=lambda: _env("LPR_HERO_FUND", "F08"))

    # ---- Derived -------------------------------------------------------
    @property
    def fq_schema(self) -> str:
        """Fully-qualified target schema, e.g. wam_altinv.cap_markets_lp_reporting"""
        return f"{self.catalog}.{self.schema}"

    @property
    def fq_fundops(self) -> str:
        """Fully-qualified upstream fund-ops schema."""
        return f"{self.fundops_catalog}.{self.fundops_schema}"

    def table(self, name: str) -> str:
        """Fully-qualify one of OUR tables."""
        return f"{self.fq_schema}.{name}"

    def fundops_table(self, name: str) -> str:
        """Fully-qualify an upstream fund-ops table we read."""
        return f"{self.fq_fundops}.{name}"

    @property
    def fq_vs_index(self) -> str:
        return f"{self.fq_schema}.{self.vs_index}"

    def as_dict(self) -> dict[str, str]:
        return {
            "catalog": self.catalog,
            "schema": self.schema,
            "fq_schema": self.fq_schema,
            "fundops_schema": self.fq_fundops,
            "warehouse_id": self.warehouse_id,
            "lakebase_instance": self.lakebase_instance,
            "lakebase_database": self.lakebase_database,
            "vs_endpoint": self.vs_endpoint,
            "vs_index": self.fq_vs_index,
            "embedding_model": self.embedding_model,
            "app_name": self.app_name,
            "reporting_period": self.reporting_period,
            "period_end": self.period_end,
            "hero_fund_id": self.hero_fund_id,
        }


CONFIG = DemoConfig()

# Values the config lint treats as "owned here" -- literals matching these are
# only legal inside this module.
OWNED_LITERALS = (
    "wam_altinv",
    "cap_markets_lp_reporting",
    "cap_markets_buy_side_fund_ops",
    "demo-lakebase",
    "demo-vs-endpoint",
    "747ac11320499d14",
)


if __name__ == "__main__":
    for k, v in CONFIG.as_dict().items():
        print(f"{k:20} {v}")
