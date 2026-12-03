# Helix — AI-Native Financial Data Provider on Databricks

## Demo Script (5-Minute Talk Track)

---

### Overview for the SA

**What you're showing:** Helix is a fictional financial data provider — think a global market-data, index, and analytics vendor — built end-to-end on Databricks. The demo is a **reference implementation**: a working Databricks Apps deployment that shows what the platform underneath a publisher's product surfaces can deliver when Databricks owns the AI infrastructure.

**Audience:** Data publisher business and product executives (not engineers).

**The one-sentence pitch:** Every new dataset on this catalog is AI-addressable on day one, every governed metric resolves identically across natural-language queries, dashboards, and SQL, and every AI action requires human confirmation before it executes.

**What's real vs. illustrative:**
- **Real:** S&P 500 daily prices, bond ETF prices, FRED macro series, bank quarterly financials, earnings for ~40 large-cap names — all refreshed from public sources before the demo. Unity Catalog tables, metric views, Genie spaces, Vector Search indexes, AI/BI dashboards, and the AI assistant are all live on the platform.
- **Illustrative:** Mid-cap fundamentals, analyst note text, persona portfolios, news events, and the Index Builder backtest chart/scorecard are synthetic or static. Say so if asked.

**Pre-demo checklist (do this ~10 minutes before the meeting):**
- [ ] Run the data-refresh script (~3–4 min) so market data is current.
- [ ] In the app: gear menu → **Refresh All** to pre-generate inline AI tiles (~5 min after refresh).
- [ ] Avatar menu → **Switch persona** to match your audience (default: enterprise asset manager; alternatives: pension fund, cross-asset macro).
- [ ] Start a new dock conversation so rehearsal history doesn't show.
- [ ] Warm Genie: ask one question on the Bond Risk tab so the warehouse is awake.
- [ ] Confirm the Dashboard tab on a dataset page loads (if it says "embedding not available," the installer needs to re-run setup).

---

### Opening (60 seconds)

**Navigate to:** Home page.

**Say:**
> "What I want to show you isn't a competitor to your flagship product. It's a **reference implementation of what the platform underneath your product surfaces can deliver** when Databricks is doing the AI heavy lifting. We call it Helix. The visual brand is intentionally generic — the point is the platform, not the wrapper.
>
> We've populated it with a slice shaped like a publisher's catalog: datasets, models, indexes, analyst notes. The market data is real and current; the client-side data is synthetic, and every client and note is fictitious.
>
> Five beats, five minutes. The thread: **every new product on the catalog is AI-addressable on day one, without your engineering team building one-off integrations per dataset, per metric, per index.**"

---

### Beat 1 — Foundation: Data Explorer → Ontology → Metric Views (90 seconds)

**Navigate to:** Data Explorer.

**Say:**
> "Before any AI surface, the substrate. This is the publisher's catalog: governed Unity Catalog tables — equity universe, daily prices, bond ETFs, FRED macro series, bank financials, stress scenarios, analyst research. Each dataset routes to a detail page with schema, sample SQL, and lineage — all generated from the same catalog metadata that Genie and the dashboards read.
>
> A subscriber sees only what their entitlements allow, gated at the catalog, not at an API layer the publisher has to maintain."

**Navigate to:** Ontology page.

**Say:**
> "Now: how do you tell a subscriber what these datasets *mean*, not just what columns they have? This is the ontology — business concepts above the data: Total Return, OAS, Treasury Constant Maturity, Net Income. Each concept points to its physical implementation: a Unity Catalog metric view."

**Click into a concept** (e.g., OAS).

> "OAS resolves to a real Unity Catalog metric view — `CREATE METRIC VIEW ... WITH METRICS LANGUAGE YAML`. The YAML declares dimensions and measures. Six metric views are deployed: credit spreads, yield curve, policy rate, sector YTD return, dividend yield, bank net income.
>
> **One definition. Every surface. Shipped today.** When the credit team changes the OAS calculation, Genie picks it up on the next question. No retraining, no second copy."

**Value to emphasize:** UC Metric Views as governed, queryable measures in the catalog itself — not a semantic-layer add-on. The same object the workbench queries with `MEASURE()` is the same object Genie resolves to.

---

### Beat 2 — Genie: Ask the Same Data in English (60 seconds)

**Navigate to:** Genie → Bond Risk Insights tab.

**Say:**
> "Same data, different consumer surface. Subscribers who want to ask instead of write SQL use Genie. This space is grounded on the bond risk tables plus the metric views from Beat 1."

**Type:** *"What's the IG-HY OAS spread over the last 6 months?"*

**Expand the SQL panel.**

> "Watch the SQL Genie writes. See `MEASURE(hy_minus_ig_bp)` from the OAS spread metric view? Genie isn't writing its own aggregation — it resolves to the **exact metric view** we just looked at. Same number the workbench returns. If the credit team changes the calculation, Genie picks it up on the next ask. No retraining, no second copy of the definition.
>
> Point at the result table, not Genie's text summary — the table is the governed answer."

**Value to emphasize:** The differentiator isn't NL-to-SQL. It's that the metric view Genie resolves to is the same catalog object the workbench queries and the same object an AI/BI dashboard tile renders. One definition, every surface.

---

### Beat 3 — Embedded AI: Intent → Action → Human Applies (60 seconds)

**Navigate to:** Assets (Equities Screener).

**Say:**
> "Now the subscriber-side workflow. A screener over the equity universe: sector, market cap, factor exposures, ESG. Watch what the AI does when the analyst describes intent in English instead of clicking through dropdowns."

**Click the dock's "Defensive names that should hold up in a selloff" starter prompt.**

> "What comes back isn't a paragraph telling the analyst how to set the filter. It's a structured **action proposal** — filter values the model authored, packaged as a typed action, waiting for confirmation."

**Hover the action pill to show the proposed values.**

> "Two design choices for governance. **One: the AI proposes; the human applies.** Nothing runs without a click. **Two: this isn't chat output.** It's a typed object the page knows how to consume — same shape as a form submission, with the parameters authored from natural language."

**Click Apply.** The table updates.

**Value to emphasize:** Analyst described an investment intent. AI proposed a filter spec. Human confirmed. Analyst never wrote SQL. AI never executed without consent. That arc — intent to proposal to confirmation — is what AI in financial services has to look like for fiduciaries to adopt it.

---

### Beat 4 — Index Builder: Scale the Publisher's Move to AI (60 seconds)

**Navigate to:** Build → Index Builder.

**Say:**
> "Flip to the publisher side: your team. Today, launching a new index is a months-long project. What if the first draft took a sentence?"

**On Screen 1, click the "Classic defensive smart-beta" starter prompt.**

> "I just asked for an index of high-quality, low-risk US large caps that doesn't drift too far from the S&P 500. The AI read that one sentence and filled in the setup: universe, signals, weighting, rebalance, risk limits, benchmarks. **Same pattern as before: the AI proposed it, nothing happens until the human clicks Apply.**"

**Click Apply → Continue → walk briefly through Methodology → Constituents → Backtest.**

> "This is the backtest screen. In this demo the chart is illustrative; in production this step runs on the platform against your history. The researcher names the index and writes a short description — **this is where the human signs off**: the AI did the draft, the human commits to the name and the intent."

**Click Submit → View in Indexes catalog.**

> "Now it's in the catalog, status *Submitted, awaiting approval*. It's not live until your committee signs off — same governance as today. **A sentence to a listed product in minutes, not months.**
>
> And when a customer licenses it, that's a Delta Share — which also reaches clients who aren't on Databricks through open protocols. One artifact powers both sides."

**Value to emphasize:** If your index team ships new smart-beta in an afternoon instead of a quarter, and each new product is AI-addressable from day one, that's how Databricks lets your product team scale the move to AI.

---

### Beat 5 — Open Distribution + Audit: The Closer (30 seconds)

**Navigate to:** Connect AI (brief, talk-track only).

**Say:**
> "Every surface you've seen — datasets, governed metrics, Genie spaces, semantic search over research notes — is also something a subscriber's AI agent can call as a tool. Databricks exposes managed MCP servers, the open protocol Claude and ChatGPT use to reach outside tools, so the publisher doesn't write connector code per dataset. Same permissions as the data itself, all the way through to the AI."

**Navigate to:** Audit.

> "Last piece. Every AI turn in the dock lands in Lakebase — Databricks' managed Postgres — next to the data-read log, in one timeline. If compliance asks 'what did this client read this quarter, and what did they ask the AI about it?' — that's a query, not a project. **AI without an audit trail is a non-starter for fiduciaries.**"

**Ask the dock one quick question first, then point at the newest entry.**

> "That entry is the question I just asked: persona, page, latency, error state — all queryable."

---

### Close (30 seconds)

**Say:**
> "Five beats, one thesis: **the platform under your flagship product should be doing the AI heavy lifting so your product team can scale.**
>
> What I showed: governed metric views — same number in Genie, dashboards, and SQL; ambient AI on every page with one governed model endpoint; intent-to-proposal-to-confirmation for fiduciary adoption; index builder that drafts new smart-beta from a sentence; and an audit trail that covers both data reads and AI conversations.
>
> What's genuinely Databricks-differentiated for the publisher: UC Metric Views as governed measures in the catalog itself, managed MCP servers over Genie and Vector Search, open Delta Sharing and Iceberg REST for non-Databricks subscribers, and Lakebase for AI chat history under the same governance as the data.
>
> The decision factor isn't features. It's whether your product team ships AI-native capabilities at platform velocity, or hires an engineer per dataset. Questions?"

---

### Quick Q&A Prep

| Question | One-sentence answer |
|---|---|
| "How does the AI know what to do on each page?" | Every AI call goes to one Foundation Model endpoint on Model Serving; each page sends the model its grounding and the typed actions the page can take. |
| "What if the AI's proposal is wrong?" | Human in the loop — the proposal shows every value before Apply; the user can dismiss and ask again, or change any field after applying. |
| "Where do the metric views live?" | In Unity Catalog, next to the tables — `DESCRIBE METRIC VIEW` shows the YAML; Genie, dashboards, and the workbench all query the same object with `MEASURE()`. |
| "Could this be re-skinned as our product?" | Yes — Demo Setup gear → Brand; the topbar, wordmark, and AI responses all switch. |
| "How would we add a new dataset that becomes AI-addressable?" | Land the table in UC, tag it, add it to a Genie space and a Vector Search index if it's unstructured. The engineering work per dataset is the data engineering itself, not the AI integration. |
| "What's the audit story for AI?" | Data access and agent tool calls are recorded in Unity Catalog system audit tables; UC grants gate what any tool can read — change a subscriber's grants and the AI's answers change on the next call. |

---

### Surfaces Available If Asked (Not in the 5-Minute Flow)

- **Companies page:** Full 503-name universe with per-company AI agent panel.
- **Research / Inbox:** Analyst note triage, persona-filtered; semantic search over 50 notes via Vector Search.
- **Markets pages:** Equity, fixed income, banks, macro — inline AI tiles and live SQL panels; embedded AI/BI dashboards on dataset detail pages.
- **Portfolios:** Persona holdings with factor exposures, concentration, and ESG (synthetic).
- **Bundle Builder:** Custom data bundle quotes.
- **Developer page:** API/SDK surface for the developer persona.
- **Workbench:** SQL editor with autocomplete and sample queries against the metric views.
- **Ontology Schema:** Formal W3C OWL view of the ontology.
- **Agents page:** Inventory of each inline agent plus live activity from Lakebase.