"""Real backend: reads the governed dashboard_sections payload from Unity Catalog
and overlays LIVE provider/surface proportions + telemetry from the system tables.

Synthetic $ totals stay authoritative; the LIVE views only reshape the provider
and surface *mix* and add a telemetry panel. Any live view returning < 3 rows (or
erroring) falls back to the synthetic mix, so the app always renders.
"""
import json
import logging
import threading
import time
from datetime import datetime
from typing import Optional

from databricks.sdk import WorkspaceClient

import config
import payload_model

log = logging.getLogger("werkzeug")

_CACHE_TTL = 300  # seconds — dashboard payload is stable; keep the UI snappy

# live provider -> the 3-way frontier bucket in the wireframe
_PROVIDER_BUCKET = {
    "anthropic": "Anthropic", "amazon-bedrock": "Anthropic",
    "openai": "OpenAI", "azure-openai": "OpenAI", "microsoft-foundry": "OpenAI",
    "google-cloud-vertex-ai": "Google", "google": "Google",
}
_FRONTIER_SHORT = {"Anthropic — Claude": "Anthropic", "OpenAI — GPT": "OpenAI", "Google — Gemini": "Google"}


class RealBackend:
    source = "unity_catalog"

    def __init__(self) -> None:
        self._w = WorkspaceClient()
        self._warehouse = config.DATABRICKS_WAREHOUSE_ID
        self._catalog = config.DATABRICKS_CATALOG
        self._table = config.fq("dashboard_sections")
        self._cache = None
        self._cache_ts = 0.0
        self._lock = threading.Lock()
        self._building = False
        # Warm the cache in the background so the first browser load is instant.
        self._kick_build()

    def _kick_build(self):
        with self._lock:
            if self._building:
                return
            self._building = True

        def _run():
            try:
                self._build()
            except Exception as e:  # noqa: BLE001
                log.warning("cache build failed: %s", e)
            finally:
                with self._lock:
                    self._building = False

        threading.Thread(target=_run, daemon=True).start()

    def _query(self, statement: str) -> list:
        r = self._w.statement_execution.execute_statement(
            warehouse_id=self._warehouse, statement=statement,
            catalog=self._catalog, wait_timeout="50s")
        state = r.status.state.value if (r.status and r.status.state) else "UNKNOWN"
        if state != "SUCCEEDED":
            raise RuntimeError(f"SQL {state}: {r.status.error if r.status else ''}")
        return r.result.data_array if (r.result and r.result.data_array) else []

    def _load_sections(self) -> dict:
        out = {}
        for section, payload in self._query(f"SELECT section, payload FROM {self._table}"):
            try:
                out[section] = json.loads(payload)
            except (TypeError, json.JSONDecodeError):
                log.warning("Bad JSON for section %s", section)
        return out

    # --------------------------------------------------------- live overlay
    def _overlay_live(self, providers: dict) -> None:
        # Run the four independent live queries concurrently to cut wall time.
        results: dict = {}

        def grab(key, sql):
            try:
                results[key] = self._query(sql)
            except Exception as e:  # noqa: BLE001
                log.warning("live %s unavailable: %s", key, e)
                results[key] = None

        specs = {
            "provider": f"SELECT provider, spend_units FROM {config.fq('v_provider_mix')}",
            "surface": f"SELECT surface, dbus FROM {config.fq('v_surface_mix')}",
            "roster": f"SELECT model, provider, calls FROM {config.fq('v_model_roster')} LIMIT 10",
            "telemetry": f"SELECT requests_3d, endpoints, days FROM {config.fq('v_telemetry')}",
        }
        threads = [threading.Thread(target=grab, args=(k, s)) for k, s in specs.items()]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # provider mix -> reshape the 3 frontier shares
        try:
            rows = results.get("provider") or []
            if len(rows) >= 3:
                buckets = {"Anthropic": 0.0, "OpenAI": 0.0, "Google": 0.0}
                for prov, units in rows:
                    b = _PROVIDER_BUCKET.get((prov or "").lower())
                    if b:
                        buckets[b] += float(units or 0)
                tot = sum(buckets.values())
                if tot > 0:
                    for p in providers["frontier"]:
                        short = _FRONTIER_SHORT.get(p["name"], p["short"])
                        p["share"] = round(buckets.get(short, 0.0) / tot, 4)
                    providers["live"]["provider"] = True
        except Exception as e:
            log.warning("live provider mix parse failed: %s", e)

        # surface mix -> reshape the 5 surface shares by name
        try:
            rows = results.get("surface") or []
            if len(rows) >= 3:
                live = {name: float(dbus or 0) for name, dbus in rows}
                tot = sum(live.values())
                if tot > 0:
                    for s in providers["surfaces"]:
                        if s["name"] in live:
                            s["share"] = round(live[s["name"]] / tot, 4)
                    providers["live"]["surface"] = True
        except Exception as e:
            log.warning("live surface mix parse failed: %s", e)

        # model roster
        try:
            rows = results.get("roster") or []
            if rows:
                providers["roster"] = [{"model": m, "provider": p, "calls": int(c)} for m, p, c in rows]
        except Exception as e:
            log.warning("live model roster parse failed: %s", e)

        # telemetry
        try:
            rows = results.get("telemetry") or []
            if rows:
                r0 = rows[0]
                providers["telemetry"] = {"requests_3d": int(r0[0]), "endpoints": int(r0[1]), "days": int(r0[2])}
        except Exception as e:
            log.warning("live telemetry parse failed: %s", e)

    def _build(self) -> dict:
        sections = self._load_sections()
        if not sections:  # empty table -> synthetic
            sections = {k: payload_model.compute()[k] for k in payload_model.SECTION_KEYS}
        else:
            # Fill any section the governed table is missing (e.g. added after the
            # last seed) from the synthetic model, so the UI never sees an undefined
            # section. Computed once, only if something is actually absent.
            missing = [k for k in payload_model.SECTION_KEYS if k not in sections]
            if missing:
                syn = payload_model.compute()
                for k in missing:
                    sections[k] = syn[k]
        if "providers" in sections:
            self._overlay_live(sections["providers"])
        data = dict(sections)
        data["source"] = self.source
        with self._lock:
            self._cache = data
            self._cache_ts = time.time()
        return data

    def get_dashboard_data(self, access_token: Optional[str] = None) -> dict:
        with self._lock:
            fresh = self._cache is not None and (time.time() - self._cache_ts) < _CACHE_TTL
            data = dict(self._cache) if fresh else None
        if data is None:
            # Cache not ready: serve the synthetic payload instantly (identical
            # totals, no live overlay) and warm the governed+live cache in the bg.
            self._kick_build()
            data = {k: payload_model.compute()[k] for k in payload_model.SECTION_KEYS}
            data["source"] = "synthetic (warming live data…)"
        now = datetime.utcnow()
        data["timestamp"] = now.strftime("%B %d, %Y | %I:%M %p UTC")
        data["as_of_iso"] = now.strftime("%Y-%m-%dT%H:%M:%SZ")
        # Genie deep link — always present, even when meta is served from the
        # governed dashboard_sections table (which predates this field).
        try:
            data["meta"] = {**data.get("meta", {}), "genie_url": payload_model._genie_space_url()}
        except Exception:
            pass
        return data
