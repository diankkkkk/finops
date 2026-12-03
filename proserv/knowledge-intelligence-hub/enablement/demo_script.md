# Demo Script — Knowledge Intelligence Hub (15 min)

**Your firm's knowledge on Databricks: governed, findable, working for you.**
Audience: consulting / professional-services KM leads, CIO/CDO, risk & quality.
Data is synthetic (fictional firm *Meridian Advisory*). Short version and
questions: [demo_qa.md](demo_qa.md).

**Before you start:** sign in, open **Home**, keep a PDF from
`data_generation/demo_docs/` ready, click each tab once to warm it up.

## 1. Home — the problem (1 min)
> "A firm's best asset is work it has already done — scattered across
> SharePoint, Box, iManage, and full of client names, people and fees. KM teams
> redact and tag by hand; consultants still can't find anything. This hub uses
> AI with a human in the loop to fix both sides."

Show the four steps and personas: Intake + Sanitize (knowledge admin), Manage &
Measure (Knowledge Hub owner), Discover (consultant / auditor).

## 2. Intake — documents arrive (2 min)
Show the connected sources and their sync metrics; upload the PDF.
> "The moment a document lands, AI tags it against the firm taxonomy and a
> model triages its sensitivity. Nothing is discoverable until it's cleared."

*Databricks:* UC Volumes, `ai_parse_document`, `ai_classify`.

## 3. Sanitize — AI works, a human signs off (4 min)
- Queue: each document's **route** (dual review / human review / clear pass),
  **confidence** ("ML 92%") and **Auto-clear** flag. Click a chart segment —
  queue and charts filter together.
  > "`ai_classify` suggests the tier — Public, Internal, Confidential,
  > Restricted — and `ai_extract` counts names, people, financials, codenames.
  > An XGBoost model on Model Serving returns the route in under a second.
  > Auto-clear needs 95%+, and a reviewer still approves."
- Open a document: **Anonymize** (before/after redaction; *Maximum* also hides
  financials) → **Classify** (override one tag) → **Framework** (reusable
  slides, Download as PDF) → **Publish**.
- Learning loop:
  > "Every reviewer decision becomes a training label. A weekly retrain is
  > promoted only if it's at least as safe — it gets better, never riskier."

*Databricks:* AI Functions, Model Serving, MLflow, Lakeflow Jobs, Lakebase.

## 4. Manage & Measure — the owner's view (3 min)
1. **Taxonomy Manager** — edit practices, industries, geographies; one click
   re-tags every document with AI.
2. **Manage** — stale content, near-duplicates, never-reused assets.
3. **Measure** — reuse, search success, freshness, throughput, entitlement
   blocks, by practice.
4. **Configure Search Ontology** — tune scopes; draft → publish → rollback.
5. **Activity Log** — admin actions colour-coded by sensitivity.
> "The owner finally has numbers — and every admin change is audited."

*Databricks:* Unity Catalog governance and lineage, Delta, Lakebase.

## 5. Discover — find and reuse (3 min)
- **Recommended** scope ("why these?"), then **Narrow**, **Broaden**, **All**.
- Filter by Practice / Industry / Region — counts match results.
- Search *cloud migration*; note **Show related results** and **Clear all
  filters**. Show **People & Experts** and **Ask Genie One** (top right).
> "Consultants only see cleared, entitled versions. Filters work because every
> document was classified by AI and confirmed by people."

*Databricks:* Vector Search, `ai_classify`, Genie One, UC entitlements.

## 6. Ask the assistant (2 min)
Ask *"Which practices have the most stale Tier-2 content?"* (Genie — Risk &
Regulatory leads), then *"Find precedents for a cloud migration engagement"*
(Vector Search with citations).
> "It picks the right tool — Genie for numbers, Vector Search for documents —
> traces every turn in MLflow, and waits for approval before changing data."

## 7. Close (30 sec)
> "Intake to discovery on one platform: AI does the heavy lifting, people stay
> in control, and the system learns from them."

*Recap:* Apps · Lakebase · Unity Catalog · Lakeflow · AI Functions · Model
Serving · Vector Search · Genie / Genie One · MLflow.
