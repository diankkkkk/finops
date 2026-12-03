# Features

What each module does. Back to [README](../README.md).

The lifecycle runs left to right as tabs in the UI. Each module is designed for
a different persona.

### Intake — for knowledge admins
- **Connected sources** (SharePoint, Box, Google Workspace, iManage,
  NetDocuments, the firm KM portal) with per-source sync metrics. Syncing a
  newly landed document sends it to Sanitize.
- **Upload** — drop a PDF; its text is extracted and it enters sanitization.
- Every new document is **tagged with AI** (`ai_classify`) and **triaged in
  real time** (see Sanitize).

### Sanitize — for knowledge admins
A visible, auditable two-stage workflow that produces a cleared derivative.
- **Anonymize** — a foundation model detects client names, people, financials
  and project codenames in context, with an independent second-pass check via
  AI Functions on the SQL warehouse. Shown as a before/after visual redaction
  over multi-page previews. *Maximum* also redacts financials and chart values.
- **Classify** — every axis (Practice, Sub-practice, Industry, Sub-industry,
  Geography) against the Taxonomy Manager.
- **Framework** (optional) — distills a deliverable into polished, reusable
  slides that can be downloaded as PDF.
- **Real-time triage** — for each new document, `ai_classify` suggests the
  sensitivity tier and type and `ai_extract` counts sensitive entities; those
  feed an XGBoost triage model served on Model Serving, which returns the review
  route (*dual review / human review / clear pass*) and its **confidence**.
  Clear-pass at ≥ 95% confidence is flagged **Auto-clear**; a reviewer approves.
- **Continuous improvement** — every reviewer decision (approved, route kept or
  changed, auto-clear reversed) is stored as a training label. A weekly job
  retrains the model and promotes it only if it catches at least as many
  dual-review documents and would not auto-clear anything a human reversed.

### Manage & Measure — for the Knowledge Hub owner
- **Taxonomy Manager** — an editable firm taxonomy: Practices (with
  sub-practices), Industries (with sub-industries), Geographies, and a coverage
  matrix. One click re-tags every document with AI after an edit.
- **Manage** — curation worklist: stale content, near-duplicate clusters, and
  "never reused" by practice.
- **Measure** — knowledge-health KPIs (reuse, search success, freshness,
  sanitization throughput, entitlement blocks), firm-wide and by practice, plus
  agent activity and governance.
- **Configure Search Ontology** (admins) — tune how Discover's scopes behave:
  relationship graphs, weights and caps, with draft → preview → publish →
  rollback and an audit log.
- **Activity Log** — admin actions by category, colour-coded by sensitivity
  (high-sensitivity actions require an audit sign-off).

### Discover — for consultants and auditors
- **Scope** — Narrow / Recommended / Broaden derived from the user's profile and
  engagements ("why these?"), or **All** to search the whole knowledge base;
  **Clear all filters** resets everything.
- **Filters on real AI tags** — Practice, Sub-practice, Industry, Sub-industry
  and Region; every count matches the result list.
- **Keyword search** inside the current filters, with title highlighting and
  a semantic (Vector Search) tie-break; "Show related results" when there is no
  exact match.
- **People & Experts** views, a saved-items organizer, and ratings.
- **Ask Genie One** for open questions across all your data, or the curated
  **Knowledge Hub Genie space** for precise questions.

### Ask assistant
A chat assistant that picks the right tool for each question:
- `search_knowledge` — Vector Search over the document corpus, with citations;
- `ask_genie` — the Knowledge Hub Genie space (knowledge health, lifecycle,
  the intake inbox and the document table);
- queue and access tools for the sanitize and access-approval workflows
  (write actions only after the user approves).
Every turn is traced in MLflow.
