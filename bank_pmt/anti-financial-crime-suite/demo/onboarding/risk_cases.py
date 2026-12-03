"""Lakebase read model for low-latency Risk Model case discovery."""
from __future__ import annotations

import json
from typing import Any


def merge_live_decomposition(
    governed: dict[str, Any], live: dict[str, Any] | None,
) -> dict[str, Any]:
    """Enrich a governed headline profile with the live model decomposition for the same run."""
    if not live:
        return governed
    merged = governed | live
    for pinned in ("risk_profile_id", "scored_at"):
        if governed.get(pinned) is not None:
            merged[pinned] = governed[pinned]
    return merged


class RiskCaseStore:
    """Project governed risk profiles into an isolated, searchable Lakebase schema."""

    def __init__(self, db: Any):
        self.db = db
        self._ready = False

    def _ensure(self) -> None:
        if self._ready:
            return
        self.db.execute_write("CREATE SCHEMA IF NOT EXISTS risk_model")
        self.db.execute_write(
            """
CREATE TABLE IF NOT EXISTS risk_model.case_search (
  application_id TEXT PRIMARY KEY,
  customer_id TEXT NOT NULL,
  lane TEXT NOT NULL,
  display_name TEXT NOT NULL,
  aliases TEXT NOT NULL,
  website TEXT,
  product TEXT NOT NULL,
  risk_profile_id TEXT,
  risk_classification TEXT,
  residual_risk DOUBLE PRECISION,
  scored_at TEXT,
  parent_run_id TEXT,
  profile JSONB NOT NULL DEFAULT '{}'::jsonb,
  search_text TEXT NOT NULL,
  refreshed_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""
        )
        self.db.execute_write(
            "ALTER TABLE risk_model.case_search ADD COLUMN IF NOT EXISTS parent_run_id TEXT"
        )
        self.db.execute_write(
            """
CREATE INDEX IF NOT EXISTS risk_case_search_fts
ON risk_model.case_search
USING GIN (to_tsvector('simple', search_text))
"""
        )
        self._ready = True

    def refresh(self, cases: list[dict[str, Any]]) -> None:
        self._ensure()
        statement = """
INSERT INTO risk_model.case_search (
  application_id, customer_id, lane, display_name, aliases, website, product,
  risk_profile_id, risk_classification, residual_risk, scored_at, parent_run_id,
  profile, search_text, refreshed_at
) VALUES (
  %(application_id)s, %(customer_id)s, %(lane)s, %(display_name)s, %(aliases)s,
  %(website)s, %(product)s, %(risk_profile_id)s, %(risk_classification)s,
  %(residual_risk)s, %(scored_at)s, %(parent_run_id)s, %(profile)s::jsonb,
  %(search_text)s, NOW()
)
ON CONFLICT (application_id) DO UPDATE SET
  customer_id = EXCLUDED.customer_id,
  lane = EXCLUDED.lane,
  display_name = EXCLUDED.display_name,
  aliases = EXCLUDED.aliases,
  website = EXCLUDED.website,
  product = EXCLUDED.product,
  risk_profile_id = EXCLUDED.risk_profile_id,
  risk_classification = EXCLUDED.risk_classification,
  residual_risk = EXCLUDED.residual_risk,
  scored_at = EXCLUDED.scored_at,
  parent_run_id = COALESCE(EXCLUDED.parent_run_id, risk_model.case_search.parent_run_id),
  profile = EXCLUDED.profile,
  search_text = EXCLUDED.search_text,
  refreshed_at = NOW()
"""
        for case in cases:
            profile = case.get("profile") or {}
            params = case | {
                "profile": json.dumps(profile),
                "risk_profile_id": profile.get("risk_profile_id"),
                "risk_classification": profile.get("risk_classification"),
                "residual_risk": profile.get("residual_risk"),
                "scored_at": profile.get("scored_at"),
                "parent_run_id": case.get("parent_run_id"),
            }
            self.db.execute_write(statement, params)

    def latest_parent_runs(self) -> dict[str, str]:
        """Return the latest completed Agent Ledger parent run for each narrative lane."""
        rows = self.db.execute(
            """
WITH ranked AS (
  SELECT CASE
           WHEN session_id LIKE 'KYC-PERSONAL-%' THEN 'personal'
           WHEN session_id LIKE 'KYC-BUSINESS-%' THEN 'business'
           WHEN session_id LIKE 'KYC-CHARITY-%' THEN 'charity'
         END AS lane,
         parent_run_id,
         ROW_NUMBER() OVER (
           PARTITION BY CASE
             WHEN session_id LIKE 'KYC-PERSONAL-%' THEN 'personal'
             WHEN session_id LIKE 'KYC-BUSINESS-%' THEN 'business'
             WHEN session_id LIKE 'KYC-CHARITY-%' THEN 'charity'
           END
           ORDER BY agent_run_timestamp DESC NULLS LAST, created_at DESC NULLS LAST
         ) AS row_number
  FROM agent_ledger_pg.agent_summary
  WHERE parent_run_id IS NOT NULL
    AND COALESCE(status, 'COMPLETED') = 'COMPLETED'
    AND (session_id LIKE 'KYC-PERSONAL-%'
      OR session_id LIKE 'KYC-BUSINESS-%'
      OR session_id LIKE 'KYC-CHARITY-%')
)
SELECT lane, parent_run_id FROM ranked WHERE row_number = 1
"""
        )
        return {
            str(row["lane"]): str(row["parent_run_id"])
            for row in rows
            if row.get("lane") and row.get("parent_run_id")
        }

    def search(self, query: str = "") -> list[dict[str, Any]]:
        self._ensure()
        term = query.strip()
        where = ""
        params: dict[str, Any] = {}
        if term:
            where = """
WHERE to_tsvector('simple', search_text) @@ websearch_to_tsquery('simple', %(query)s)
   OR search_text ILIKE %(contains)s
"""
            params = {"query": term, "contains": f"%{term}%"}
        return self.db.execute(
            f"""
SELECT application_id, customer_id, lane, display_name, aliases, website, product,
       risk_profile_id, risk_classification, residual_risk, scored_at, parent_run_id, profile
FROM risk_model.case_search
{where}
ORDER BY CASE lane WHEN 'personal' THEN 1 WHEN 'business' THEN 2 ELSE 3 END,
         display_name
LIMIT 100
""",
            params,
        )
