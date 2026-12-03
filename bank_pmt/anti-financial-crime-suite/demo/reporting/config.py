"""Strict runtime configuration for the Scene 5 reporting demo.

Mirrors investigation/config.py: fail-loud env resolution, no silent defaults. The reporting scene is
self-contained in a schema we own (``reporting_demo``); it reads the investigation scene's schema
(``investigations_demo``) for the case + evidence + trace it files on, and writes only its own schema.
"""
from __future__ import annotations

import os
from dataclasses import dataclass

from agent_framework.schema import fq, physical_schema, physical_table


def _required(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise RuntimeError(f"Required environment variable {name} is not set")
    return value


@dataclass(frozen=True)
class Settings:
    catalog: str
    schema: str                       # the logical schema we own — reporting writes land here
    inv_schema: str                   # the investigation schema we read (case, evidence, trace)
    warehouse_id: str | None
    warehouse_name: str | None
    share_name: str
    recipient_name: str

    @property
    def fq_schema(self) -> str:
        """The physical schema reporting writes to (single-mode aware). Use :meth:`t` for tables."""
        return fq(self.catalog, self.schema)

    @property
    def fq_inv_schema(self) -> str:
        """The physical schema of the investigation scene we read. Use :meth:`inv_t` for tables."""
        return fq(self.catalog, self.inv_schema)

    def t(self, table: str) -> str:
        """Fully-qualified name of a table in reporting's own schema, single-mode aware."""
        return fq(self.catalog, self.schema, table)

    def inv_t(self, table: str) -> str:
        """Fully-qualified name of a table in the investigation scene's schema, single-mode aware."""
        return fq(self.catalog, self.inv_schema, table)

    def explore(self, table: str | None = None) -> str:
        """UC Explorer path suffix for a table in reporting's own schema."""
        ps = physical_schema(self.schema)
        if table is None:
            return f"{self.catalog}/{ps}"
        return f"{self.catalog}/{ps}/{physical_table(self.schema, table)}"

    def explore_inv(self, table: str | None = None) -> str:
        """UC Explorer path suffix for a table in the investigation scene's schema."""
        ps = physical_schema(self.inv_schema)
        if table is None:
            return f"{self.catalog}/{ps}"
        return f"{self.catalog}/{ps}/{physical_table(self.inv_schema, table)}"

    @classmethod
    def from_env(cls) -> "Settings":
        warehouse_id = os.environ.get("DEMO_WAREHOUSE_ID", "").strip() or None
        warehouse_name = os.environ.get("DEMO_WAREHOUSE_NAME", "").strip() or None
        if not warehouse_id and not warehouse_name:
            raise RuntimeError("Set DEMO_WAREHOUSE_ID or DEMO_WAREHOUSE_NAME")
        return cls(
            catalog=_required("DEMO_CATALOG"),
            schema=os.environ.get("REP_SCHEMA", "reporting_demo").strip(),
            inv_schema=os.environ.get("INV_SCHEMA", "investigations_demo").strip(),
            warehouse_id=warehouse_id,
            warehouse_name=warehouse_name,
            share_name=os.environ.get("REP_SHARE_NAME", "afc_occ_examiner_share").strip(),
            recipient_name=os.environ.get("REP_RECIPIENT_NAME", "occ_ews_examiner").strip(),
        )
