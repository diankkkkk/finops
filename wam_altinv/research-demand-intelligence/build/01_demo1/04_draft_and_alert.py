#!/usr/bin/env python3
"""Generate house-style draft research notes (HON/EMR/PH for analyst AN001) and
pre-compute the Honeywell proactive alert. Stages JSON for SQL load."""
import json, io, os
from databricks.sdk import WorkspaceClient
from databricks.sdk.service.serving import ChatMessage, ChatMessageRole

PROFILE = os.environ.get("APP_PROFILE", "DEFAULT")
WH = os.environ.get("APP_WAREHOUSE_ID", "")
NOTE_LLM = "databricks-claude-opus-4-8"
CAT = os.environ.get("APP_CATALOG", "ray_serverless_catalog")
SCHEMA = os.environ.get("APP_SCHEMA", "research_demand_intelligence")
NOTES_STAGE = f"/Volumes/{CAT}/{SCHEMA}/filings/_staging/draft_notes.json"
ALERTS_STAGE = f"/Volumes/{CAT}/{SCHEMA}/filings/_staging/alerts.json"
w = WorkspaceClient(profile=PROFILE)


def q(sql):
    r = w.statement_execution.execute_statement(warehouse_id=WH, statement=sql, wait_timeout="50s")
    return r.result.data_array or []


def main():
    style = "\n\n".join(f"{r[0]}:\n{r[1]}" for r in
                        q(f"SELECT title, body FROM {CAT}.{SCHEMA}.style_guide_examples"))
    companies = q(f"""SELECT company_id, ticker, company_name, recommendation
                      FROM {CAT}.{SCHEMA}.covered_universe
                      WHERE analyst_id='AN001' ORDER BY ticker""")

    note_rows, note_ids = [], {}
    for cid, ticker, name, rec in companies:
        findings = q(f"""SELECT kpi_name, finding, value, doc_title, paragraph_idx
                         FROM {CAT}.{SCHEMA}.doc_intelligence WHERE company_id='{cid}'""")
        fb = "\n".join(f"- [{f[0]}] {f[1]} (value: {f[2]}) — cite: [{f[3]} ¶{f[4]}]" for f in findings)
        flow = q(f"""SELECT date, net_client_flow_mm, session_count
                     FROM {CAT}.{SCHEMA}.internal_flow_signal
                     WHERE company_id='{cid}' ORDER BY date DESC LIMIT 5""")
        flow_b = "; ".join(f"{r[0]}: net {r[1]}mm (streak {r[2]})" for r in flow)
        mat = q(f"""SELECT kpi_name, prior_quarter_value, current_value, pct_change, materiality_threshold
                    FROM {CAT}.{SCHEMA}.materiality_flags WHERE company_id='{cid}'""")
        mat_b = "\n".join(f"- {m[0]}: {m[1]} -> {m[2]} ({m[3]}%, threshold {m[4]}%)" for m in mat)

        prompt = f"""You are an ACME equity research analyst. Write a concise FIRST-DRAFT research
note on {name} ({ticker}). Current house recommendation: {rec}.

Match ACME house style (examples below). Use these exact sections as markdown H3 headings:
### Executive Summary
### Financial Highlights
### Risk Flags
### Recommendation Rationale
Keep it tight (~350-450 words). Cite grounded findings inline using the provided citation tags
verbatim, e.g. [Honeywell International 10-K (...) ¶61]. Incorporate the proprietary ACME
client-flow signal where relevant. Do NOT invent numbers beyond what is provided.

HOUSE STYLE EXAMPLES:
{style}

GROUNDED FINDINGS (from SEC filings, with citations):
{fb}

PROPRIETARY CLIENT FLOW (recent sessions):
{flow_b}

MATERIALITY FLAGS (pre-aggregated):
{mat_b}
"""
        resp = w.serving_endpoints.query(name=NOTE_LLM, max_tokens=2000,
                                         messages=[ChatMessage(role=ChatMessageRole.USER, content=prompt)])
        body = resp.choices[0].message.content
        nid = f"NOTE_{ticker}"
        note_ids[ticker] = nid
        note_rows.append({"note_id": nid, "company_id": cid, "analyst_id": "AN001",
                          "title": f"{name} ({ticker}) — {rec}: Draft Research Note", "body": body})
        print(f"drafted note for {ticker} ({len(body)} chars)")

    # ---- Honeywell proactive alert ----
    cl = q(f"SELECT client_name FROM {CAT}.{SCHEMA}.client_master WHERE client_id='CL0001'")[0][0]
    hon_flow = q(f"""SELECT date, net_client_flow_mm FROM {CAT}.{SCHEMA}.internal_flow_signal
                     WHERE company_id='CO_HON' AND session_count>=1 ORDER BY date DESC LIMIT 3""")
    cum = round(sum(float(r[1]) for r in hon_flow), 1)
    hon_cites = q(f"""SELECT doc_title, paragraph_idx, finding FROM {CAT}.{SCHEMA}.doc_intelligence
                      WHERE company_id='CO_HON' AND (kpi_name LIKE '%debt%' OR kpi_name LIKE '%margin%'
                      OR kpi_name LIKE '%credit%')""")
    payload = {
        "materiality": {"kpi": "covenant_headroom", "prior": 0.8, "current": 0.5,
                        "pct_change": -37.5, "threshold": 20.0},
        "flow_sessions": [{"date": str(r[0]), "net_mm": float(r[1])} for r in hon_flow],
        "cumulative_net_flow_mm": cum,
        "client_exposure": {"client_id": "CL0001", "client_name": cl,
                            "position_mm": 120.0, "direction": "Long"},
        "citations": [{"doc_title": c[0], "paragraph_idx": int(c[1]), "finding": c[2]} for c in hon_cites],
        "draft_note_id": note_ids.get("HON"),
    }
    summary = (f"Honeywell (HON): covenant headroom compressed 0.8x->0.5x (-37.5%, breaches 20% "
               f"materiality threshold) coinciding with 3 consecutive net-sell sessions in client "
               f"flow (cumulative {cum}mm). Client {cl} (CL0001) holds $120M long exposure. "
               f"Draft research note and client alert are ready for review.")
    alert_rows = [{"alert_id": "ALERT_HON_COVENANT", "demo": "market_research", "entity_id": "CO_HON",
                   "entity_name": "Honeywell International", "alert_type": "covenant_breach_with_adverse_flow",
                   "severity": "high", "summary": summary, "payload": json.dumps(payload), "confidence": 0.9}]

    w.files.upload(NOTES_STAGE, io.BytesIO("\n".join(json.dumps(r) for r in note_rows).encode()), overwrite=True)
    w.files.upload(ALERTS_STAGE, io.BytesIO("\n".join(json.dumps(r) for r in alert_rows).encode()), overwrite=True)
    print(f"\nStaged {len(note_rows)} notes and {len(alert_rows)} alert.")


if __name__ == "__main__":
    main()
