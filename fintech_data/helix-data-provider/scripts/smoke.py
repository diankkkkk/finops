# /// script
# requires-python = ">=3.10"
# dependencies = ["databricks-sdk==0.146.0", "requests==2.32.5"]
# ///
"""Post-deploy smoke test against the DEPLOYED app (not localhost).

Calls the app with your CLI profile's OAuth token (Databricks Apps accept workspace bearer tokens),
so it exercises the real service-principal / on-behalf-of auth path. Checks the config the app is
running with, fresh data, the Beat 1 metric-view query, search, Vector Search, every Genie space,
the AI model, Lakebase chat history, and dashboard publish + embedding. Exit 1 on any FAIL.

Usage: scripts/smoke.sh   (or: uv run -q scripts/smoke.py)
"""
from __future__ import annotations

import datetime as dt
import json
import re
import sys
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parent))
import helix_env  # noqa: E402

from databricks.sdk import WorkspaceClient  # noqa: E402

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"{'PASS' if ok else 'FAIL'}  {name}  {detail}")


def main() -> int:
    env = helix_env.resolve(helix_env.read_config())
    w = WorkspaceClient(profile=env["HELIX_PROFILE"])
    app = w.apps.get(env["HELIX_APP_NAME"])
    base = (app.url or "").rstrip("/")
    print(f"smoke: {base}  ({env['HELIX_CATALOG']}.{env['HELIX_SCHEMA']})\n")
    tok = w.config.authenticate()  # {"Authorization": "Bearer ..."}
    s = requests.Session()
    s.headers.update(tok)

    def get(path, **kw):
        return s.get(f"{base}{path}", timeout=60, **kw)

    def post(path, body, **kw):
        return s.post(f"{base}{path}", json=body, timeout=90, **kw)

    # 1. Running config
    state = (app.app_status.state.value if app.app_status and app.app_status.state else "?")
    check("app running", state == "RUNNING", state)
    r = get("/api/debug/diag/")
    d = r.json() if r.ok else {}
    check("diag reachable", r.ok, f"HTTP {r.status_code}, build {d.get('buildSha')}")
    sqlcfg, lb = d.get("sql", {}), d.get("lakebase", {})
    check("app uses configured catalog + warehouse",
          sqlcfg.get("defaultCatalog") == env["HELIX_CATALOG"] and sqlcfg.get("hasWarehouse"), json.dumps(sqlcfg))
    want_lb = bool(env.get("HELIX_LAKEBASE_INSTANCE"))
    check("Lakebase config matches", all(lb.get(k) for k in ("hasInstance", "hasHost", "hasUser")) == want_lb, json.dumps(lb))

    # 2. Data freshness + Beat 1 (metric view, verbatim)
    def sql(q):
        r = post("/api/sql/execute/", {"sql": q})
        return r, (r.text if r.ok else r.text[:200])
    r, body = sql("SELECT CAST(MAX(date) AS STRING) AS d FROM equity_prices_daily")
    m = re.search(r"20\d\d-\d\d-\d\d", body)
    age = (dt.date.today() - dt.date.fromisoformat(m.group(0))).days if m else 999
    check("data fresh (latest price within 5 days)", r.ok and age <= 5, f"latest {m.group(0) if m else body[:120]}")
    r, body = sql("""SELECT date, MEASURE(ig_oas_bp), MEASURE(hy_oas_bp), MEASURE(hy_minus_ig_bp)
                     FROM ig_hy_oas_spread WHERE date >= DATEADD(MONTH, -3, CURRENT_DATE)
                     GROUP BY date ORDER BY date DESC LIMIT 5""")
    n = len(re.findall(r"20\d\d-\d\d-\d\d", body))
    check("Beat 1 metric-view query returns 5 rows", r.ok and n >= 5, f"HTTP {r.status_code}, {n} dated rows")

    # 3. Search + Vector Search
    r = post("/api/search/", {"query": "Apple"})
    hits = len(r.json().get("results", [])) if r.ok else 0
    check("topbar AI search", r.ok and hits > 0, f"HTTP {r.status_code}, {hits} results")
    r = post("/api/vector-search/query/", {"query": "AI infrastructure spend", "numResults": 3})
    check("Vector Search (research notes)", r.ok and "error" not in r.json(), f"HTTP {r.status_code}")

    # 4. Genie spaces (IDs baked into the build from the config)
    for uc in helix_env.USE_CASES:
        sid = env.get(f"HELIX_GENIE_{uc}", "")
        r = get(f"/api/genie/spaces/{sid}/") if sid else None
        check(f"Genie {uc.lower()}", bool(r is not None and r.ok), f"{sid or 'no id in config'}"
              + (f" HTTP {r.status_code}" if r is not None else ""))

    # 5. AI model (dock + agent cards). Headers are enough; the body streams.
    r = s.post(f"{base}/api/ai/product-qa/", timeout=60, stream=True, json={
        "grounding": {"kind": "generic", "name": "Markets", "context": {
            "label": "Markets", "description": "smoke", "products": [], "models": [], "useCases": []}},
        "messages": [{"role": "user", "content": "hi"}]})
    src = r.headers.get("x-helix-source", "missing")
    r.close()
    check("AI model answers (not the local fallback)", src in ("databricks-fm", "databricks-agent"), f"x-helix-source={src}")

    # 6. Lakebase chat history
    if want_lb:
        r = get("/api/chat/recent/?limit=1")
        check("Lakebase chat history", r.ok and "error" not in r.json(), f"HTTP {r.status_code}")

    # 7. Dashboards: published + embeddable from the app's domain
    for uc in helix_env.USE_CASES:
        did = env.get(f"HELIX_DASHBOARD_{uc}", "")
        try:
            pub = w.lakeview.get_published(did) if did else None
            check(f"dashboard {uc.lower()} published", pub is not None, did or "no id in config")
        except Exception as e:  # noqa: BLE001
            check(f"dashboard {uc.lower()} published", False, f"{did}: {str(e)[:80]}")
    try:
        domains = w.settings.aibi_dashboard_embedding_approved_domains.get() \
            .aibi_dashboard_embedding_approved_domains.approved_domains or []
        domain = base.replace("https://", "")
        check("dashboard embedding allowed for the app domain", domain in domains, domain)
    except Exception as e:  # noqa: BLE001
        check("dashboard embedding allowed for the app domain", False, f"can't read setting: {str(e)[:80]}")

    failed = [n for n, ok, _ in RESULTS if not ok]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
