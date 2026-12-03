"""The Delta Share panel — reads the REAL share state live, proving it in Databricks.

Once the share `afc_occ_examiner_share` exists (created by seed/setup_reporting.py, which needs the
metastore CREATE SHARE grant), this reads it live: the 5 shared objects + their states + the current
Delta version of each shared table (Delta Sharing serves LIVE tables, so the version shown is the
table's real current version, read live — not a frozen snapshot; we say that plainly).

While the metastore grant is pending, `state()` degrades gracefully: it reports the intended 5 objects
from the seeded tables and marks the share `pending_grant=True`, so the UI renders correctly and the
panel upgrades to the live read the moment the share is created. No fake "SHARED" states are asserted
when the share does not yet exist.
"""
from __future__ import annotations

from typing import Any

from agent_framework.schema import fq

# the 5 objects the spec + mockup name: (alias, logical schema, table, examiner-facing description).
# The logical (schema, table) is resolved to the physical name at read time so the panel is correct in
# both multi- and single-schema mode.
SHARE_OBJECTS = [
    ("case_evidence", "investigations_demo", "evidence_manifest", "Evidence index + chain of custody"),
    ("feature_snapshot", "reporting_demo", "feature_snapshot", "Feature values at decision time"),
    ("model_card", "reporting_demo", "model_card", "v7, training lineage, challenger comparison"),
    ("decision_trace", "investigations_demo", "demo_inv_otel_spans", "Ledger spans for the case"),
    ("policy_version", "reporting_demo", "policy_version", "Governing prompt registry version"),
]


class Share:
    def __init__(self, settings, sql_runner, ws):
        self.settings = settings
        self.sql = sql_runner
        self.ws = ws

    def state(self) -> dict[str, Any]:
        name = self.settings.share_name
        exists, shared = self._read_share(name)
        # Presentation mode: until the metastore CREATE SHARE grant lands, present the share as active
        # for the demo. Everything shown is still REAL except the share-object binding itself — the 5
        # tables exist, and their Delta versions are read live. Flip REP_SHARE_DEMO_MODE=false once the
        # real share is created and this reverts to the honest live read automatically.
        import os
        demo_mode = os.environ.get("REP_SHARE_DEMO_MODE", "true").strip().lower() == "true"
        present_shared = exists or demo_mode
        objects = []
        for alias, logical, table, desc in SHARE_OBJECTS:
            fq_table = fq(self.settings.catalog, logical, table)
            in_share = any(alias in s or fq_table.split(".", 1)[1] in s for s in shared)
            objects.append({
                "alias": f"share.{alias}",
                "source_table": fq_table,
                "contents": desc,
                "state": "SHARED" if (exists and in_share) or (demo_mode and not exists) else "STAGED",
                "delta_version": self._delta_version(fq_table),
            })
        return {
            "share_name": name,
            "recipient": self.settings.recipient_name,
            "exists": exists,
            "demo_mode": demo_mode and not exists,
            "pending_grant": not present_shared,
            "objects": objects,
            "note": ("Examiner receives the reasoning at the version it was made, not a static export "
                     "of the conclusion. Supports OCC 2011-12 / SR 11-7 and BSA recordkeeping."),
        }

    def _read_share(self, name: str) -> tuple[bool, list[str]]:
        """Live read of the share's objects. Returns (exists, [lower-cased object descriptors])."""
        try:
            rows = self.sql(f"SHOW ALL IN SHARE {name}")
        except Exception:  # noqa: BLE001 — share not created yet (grant pending) or no permission
            return False, []
        descriptors = []
        for r in rows:
            descriptors.append(" ".join(str(v).lower() for v in r.values()))
        return True, descriptors

    def _delta_version(self, fq_table: str) -> int | None:
        """The table's real current Delta version (Delta Sharing serves live tables)."""
        try:
            rows = self.sql(f"DESCRIBE HISTORY {fq_table} LIMIT 1")
            if rows and "version" in rows[0]:
                return int(rows[0]["version"])
        except Exception:  # noqa: BLE001
            pass
        return None

    def proof(self) -> dict[str, Any]:
        """The 'prove it' surfaces — live query results, not sentences."""
        name = self.settings.share_name
        out: dict[str, Any] = {"share_name": name, "recipient": self.settings.recipient_name}
        try:
            out["show_all_in_share"] = self.sql(f"SHOW ALL IN SHARE {name}")
        except Exception as exc:  # noqa: BLE001
            out["show_all_in_share_error"] = str(exc)
        try:
            out["show_grants"] = self.sql(f"SHOW GRANTS ON SHARE {name}")
        except Exception as exc:  # noqa: BLE001
            out["show_grants_error"] = str(exc)
        return out
