# Fund Operations Hub — Talk Track

**Who:** CFO / Head of Fund Operations at an alternatives manager.
**Firm:** Summit Harbor Capital — fictional, ~$85B AUM, 12 funds.
**Thesis:** Fund ops stops being a reconciliation function on custodian feeds + Excel and becomes a governed, real-time integrity layer. One platform, one governance layer, no manual assembly.

---

## Scene 1 — Fund Operations Dashboard
**Tab:** Fund Operations
**Do:** Point to NAV-by-fund, AUM reconciled vs pending, open breaks by custodian. Click any fund row → lineage drawer.
**Say:** "Real-time NAV, every figure traced to source — no 7am status email. The platform ingested custodian files overnight and priced positions before the ops team logged in."
**USPs:** Lakeflow ingestion · Delta governed NAV store · Unity Catalog lineage.

## Scene 2 — Break Detection & Resolution
**Tab:** Break Resolution
**Do:** Show the Top Break card, open a break → AI classification, data-lineage trail, one-click Approve. Note auto-resolved (STP) rows.
**Say:** "What took an analyst 2–3 hours per break is done. AI classifies, finds root cause, proposes the fix; the analyst reviews. Every resolution is logged."
**Proof:** State Street on Databricks — 97% machine-driven resolution, 2–3 days → under 4 hours.
**USPs:** Mosaic AI classification · MLflow versioning · Unity Catalog audit trail · AI/BI trend analytics.

## Scene 3 — Performance Attribution
**Tab:** Attribution
**Do:** Toggle Fund / Strategy / Portfolio Manager. Open a fund, expand a sector → security-level + lineage panel (trade data, pricing source, benchmark). Click AI narrative; Ask Genie.
**Say:** "When an LP asks why we trailed the benchmark, the CFO answers in the room — attribution runs on the same governed data as NAV, so there's no reconciliation gap."
**USPs:** Delta unified trade/pricing/benchmark · Genie NL queries · Mosaic AI narrative · Unity Catalog lineage.

## Scene 4 — Audit-Ready NAV Pack
**Tab:** NAV Packs
**Do:** Open a pack → lineage (sources, versions, timestamps), break-resolution log, performance summary. Generate narrative. Approve (CFO sign-off) → distributed to fund admin, auditor data room, board.
**Say:** "Month-end used to be 10–15 days of manual assembly. Here the pack is a byproduct of continuous governance — the CFO reviews and approves, doesn't assemble."
**USPs:** Unity Catalog chain-of-custody · Databricks Apps approval UI · Delta Sharing distribution · Mosaic AI narrative.

## Analytics tab
Governed AI/BI analytics rendered in-app (NAV by fund, break trends, attribution), with "Open in Databricks" and "Ask Genie".

---
**Close:** NAV is governed, reconciliation is automated, attribution is traceable, and the audit pack writes itself — governance is continuous, not periodic.
