# Helix Demo Script - 12 min · Data Publisher Business + Product Executives

**Total time:** 12 minutes live + Q&A
**Audience:** data publisher business + product execs (not engineers)
**Goal:** Show what Databricks does *under the product surfaces the publisher
already ships*, so the publisher's product team can **scale the move to AI**
without rebuilding the platform underneath. The pitch is platform
velocity: every new dataset becomes AI-addressable on day one, every
governed metric resolves identically across Genie, dashboards and SQL,
and every custom index an analyst builds is a configuration step, not an
engineering project.

Helix is presented as a **reference implementation**: a working example
of what the platform underneath enables. We are NOT positioning it as a
competitor to the publisher's flagship product. The audience should
leave thinking "that's what we could build on top of Databricks," not
"that's better than what we have."

---

## What's real and what's illustrative (read before you present)

Say these out loud if asked. Don't claim more.

| Real (live on the platform) | Illustrative (mocked in the app) |
|---|---|
| Market data: S&P 500 prices, bond ETFs, FRED series, bank Q2 2026 statements, real EPS for 40 curated names. Topped up from Yahoo / FRED before each demo. | Mid-cap fundamentals, earnings for the ~460 non-curated names, persona portfolios, news, analyst notes. All synthetic, all fictitious. |
| Unity Catalog tables + 6 metric views, Genie spaces, AI/BI dashboards, Vector Search, the AI model (Databricks Foundation Model API), Lakebase chat history. | Index Builder backtest chart, scorecard and constituents (same numbers whatever the methodology). |
| AI action pills (screener filter, index methodology) authored live by the model. | Saved screeners, submitted indexes, licenses: stored in the browser, not in Unity Catalog. |
| Live AI turns on `/audit` (from Lakebase). | Data-read rows on `/audit`, Clean Room flow, Delta Sharing to other platforms (architecture talk track only). |

Known data gaps: AVB, BK, EA, EQR, SATS, WBD have no recent Yahoo
prices (they stop in May); PSKY is skipped; banks BK, CMA, DFS keep older
statements. Research note text mentions spring 2026 events.

---

## Pre-flight (about 10 min, before the meeting)

Get the app URL from whoever installed Helix, or run
`databricks apps get <app-name> -p <profile>` (the URL is also printed at
the end of `scripts/deploy.sh`). Paths below are relative to that URL.

- [ ] **Fresh data.** If the latest close is more than a few days old,
      have the installer run `scripts/refresh-data.sh` (~3-4 min, laptop
      only). Check on the home page or with `scripts/smoke.sh`.
- [ ] **Persona.** Avatar (top right) > **Switch persona**. Default is
      **Alice Park, Acme Asset Management (Enterprise)**. Use **Sarah
      Koh, Beacon Hill Pension Fund** for asset-owner / pension audiences;
      **Marcus Feld, Helios Capital Partners** for cross-asset / macro.
- [ ] **Demo Setup gear** (top right):
       1. **Brand**: leave as "Helix" unless you plan to show a re-skin.
       2. **AI Agents > Refresh All**: pre-generates every inline AI tile
          so pages render instantly. Takes **~5 min**. Saved tiles are
          thrown away automatically after a data refresh, so run this
          *after* the data is fresh.
       3. **Reset demo state** resets brand + persona only (not tiles,
          screeners or indexes).
- [ ] **New dock conversation.** The Ask Helix dock carries one
      conversation across pages; start a new one so the audience doesn't
      see your rehearsal.
- [ ] **Warm Genie.** On `/genie` (Bond Risk Insights tab) ask the Beat 2
      question once. The first question after the warehouse sleeps is slow.
- [ ] **Check the dashboard embed**: open a dataset from `/data-explorer`
      (e.g. Equity Universe) and its Dashboard tab. If it says embedding
      isn't available, the installer needs to re-run `scripts/setup.sh`.
- [ ] **Rehearse the screener pill** on `/assets` (see Beat 3) so you know
      how many names it returns today.
- [ ] **Browser tabs in order:** `/` · `/data-explorer` · `/genie` ·
      `/assets` · `/index-builder` · `/indexes` · `/connect-ai` · `/audit`
- [ ] **Quit notifications**, close Slack pings.

---

## Opening - 60 seconds

> "What I want to show you isn't a competitor to your flagship product.
> It's a **reference implementation of what the platform underneath
> your product surfaces can deliver** when Databricks is doing the AI
> heavy lifting. We call it **Helix**. The visual brand is intentionally
> generic; the point is the platform underneath, not the wrapper.
>
> We've populated it with a slice shaped like a publisher's catalog:
> datasets, models, indexes, analyst notes. The market data is real and
> current; the client-side data (portfolios, notes, mid-cap fundamentals)
> is synthetic, and every client and note is fictitious.
>
> Five beats, twelve minutes. The thread: **every new product on the
> catalog is AI-addressable on day one, without your engineering team
> building one-off integrations per dataset, per metric, per index.**
> That's the platform velocity story."

---

## Beat 1 - Foundation: Data Explorer > Ontology > Metric Views (3 min)

> "Before any AI surface, let's start with the data. This is the
> substrate everything else in the demo runs on. In a real deployment
> this would be your catalog: same shape, your data."

**Click:** `/data-explorer`

> "Data Explorer. Ten datasets: equity universe and daily prices,
> corporate actions, bond ETFs, FRED macro series, banks and their
> quarterly financials, stress scenarios, analyst research. Each is a
> governed Unity Catalog table with grants applied. **A subscriber sees
> only what their entitlements allow**, gated at the catalog, not at an
> API layer the publisher has to maintain.
>
> Each dataset routes to a detail page with the schema, sample SQL and
> lineage, generated from the same catalog metadata Genie and the
> dashboards read."

**Click one dataset** (e.g., Equity Universe) **to show the detail
page briefly**, then back.

> "That's the catalog layer. Now: how do you tell a subscriber what
> these datasets MEAN, not just what columns they have?"

**Click:** `/ontology`

> "This is the ontology. Concepts above the data: *Total Return*,
> *OAS*, *Treasury Constant Maturity*, *Net Income*. Each concept has a
> canonical definition and points to its **physical implementation** in
> the catalog: a Unity Catalog metric view.
>
> Why this matters for AI: when a subscriber's agent asks 'what's the
> YTD return,' it needs to resolve that to the RIGHT measure. Without an
> ontology and governed measures, every consumer surface invents its own
> calculation. With them, every consumer hits the same governed object."

**Click into a concept** (e.g., *OAS*) **to show the metric-view
binding.**

> "OAS resolves to the `ig_hy_oas_spread` metric view. That's a real
> Unity Catalog object, `CREATE METRIC VIEW ... WITH METRICS LANGUAGE
> YAML`. The YAML declares dimensions (date, series) and measures (IG
> OAS, HY OAS, HY minus IG). Six metric views are deployed: spreads,
> curve, policy rate, sector YTD, dividend yield, bank net income.
> **Each is one source of truth, queryable by every downstream surface.**"

**(Optional, if time):** open `/workbench` and run:
```sql
SELECT date, MEASURE(ig_oas_bp), MEASURE(hy_oas_bp), MEASURE(hy_minus_ig_bp)
FROM ig_hy_oas_spread
WHERE date >= DATEADD(MONTH, -3, CURRENT_DATE)
GROUP BY date ORDER BY date DESC LIMIT 5;
```
(The workbench defaults to the install's catalog and schema, so the
unqualified name resolves.)

> "Same metric view, queried with `MEASURE()`. This is the baseline
> number every later surface returns."

**Pitch hook:** "Datasets in Unity Catalog. Concepts in the ontology.
Measures in metric views. **Three layers, one governance model.** From
here, every consumer surface hits this same foundation. There are no
separate 'AI definitions' that drift from the SQL ones."

---

## Beat 2 - Genie: ask the same data in English (2 min)

**Click:** `/genie` > make sure the **Bond Risk Insights** tab is active.

> "Same data, different consumer surface. Subscribers who want to ask
> instead of write SQL use Genie. The space is grounded on the bond risk
> tables plus the metric views from beat 1."

**Type into Genie:** *"What's the IG-HY OAS spread over the last 6
months?"*

**Expand the SQL panel** (collapsed by default).

> "Watch the SQL Genie writes. See `MEASURE(hy_minus_ig_bp)` from the
> `ig_hy_oas_spread` metric view? Genie isn't writing its own
> aggregation; it resolves to the **exact metric view** we just looked
> at. Same number the workbench returns. If the credit team changes the
> calculation, Genie picks it up on the next ask. No retraining, no
> second copy of the definition."

Point at the **result table**, not Genie's text summary. The summary
has misread its own dates before.

**Optional follow-up:** *"Now break that down by asset class: Treasury
vs IG Corporate vs High Yield."* Genie declines this about half the
time. If it does, say "it's telling me the metric isn't defined at that
grain, which is the governance working" and move on.

**Honest pitch hook:** "NL-to-SQL isn't the differentiator. The
differentiator is that the metric view Genie resolves to is the SAME
catalog object the workbench queries and the SAME object an AI/BI
dashboard tile renders. **One definition. Every surface. Shipped
today.**"

---

## Beat 3 - Embedded AI: intent > action > human applies (2.5 min)

**Click:** `/assets` (Equities Screener)

> "Now the subscriber-side workflow. A screener over the equity
> universe: sector, market cap, factor exposures, ESG. The dock on the
> right is where the workflow actually happens.
>
> Watch what the AI does when the analyst describes intent in English
> instead of clicking through dropdowns."

**Click the dock's *"Defensive names that should hold up in a
selloff"* starter prompt.**

> "What comes back isn't a paragraph telling the analyst how to set the
> filter. It's a structured **action proposal**: filter values the model
> authored, packaged as a typed action, waiting for confirmation."

**Hover the action pill so the proposed values show.**

> "Two design choices for governance. **One: the AI proposes; the human
> applies.** Nothing runs without a click. **Two: this isn't chat
> output.** It's a typed object the page knows how to consume, same shape
> as a form submission, with the parameters authored from natural
> language."

**Click Apply.** The table updates.

The model sets its own thresholds, so the count varies; in testing it
has returned as few as one name. If the list is very short, say
"that's a strict screen; I'll loosen it" and type *"loosen the
thresholds, I want 10 to 15 names"*. Don't promise a sector mix.

**(Optional) Click *Save Screener*, name it "Defenders", save.** The chip
lands in "My Screeners". It's stored in the browser for the demo; in
production this would be a governed table. Don't say it wrote to Unity
Catalog.

**Pitch hook - slowly:** "Analyst described an investment intent. AI
proposed a filter spec. Human confirmed. Analyst never wrote SQL. AI
never executed without consent. **That arc, intent to proposal to
confirmation, is what AI in financial services has to look like for
fiduciaries to adopt it.**"

---

## Beat 4 - Index Builder: scale the publisher's move to AI (2.5 min) - CLIMAX

> "We just showed how a CUSTOMER uses the catalog. Now flip to the
> publisher side: your team. Today, launching a new index is a
> months-long project. Researchers design the rules, engineering builds
> the feed, sales lines up the contract. What if the first draft took a
> sentence?"

**Click:** Build > Index Builder (`/index-builder`)

> "Five screens. I'm not going to fill them in by hand; watch the AI do
> it."

**On Screen 1, click the *"Classic defensive smart-beta"* starter
prompt.**

> "I just asked for an index of high-quality, low-risk US large caps
> that doesn't drift too far from the S&P 500, compared against two
> reference indexes."

**Wait for the apply-methodology pill with its proposed values.**

> "The AI read that one sentence and filled in the setup: universe,
> signals, weighting, rebalance, risk limits, benchmarks. The page lets
> it set up to 13 choices; it fills the ones the sentence implies,
> usually around six. **Same pattern as before: the AI proposed it,
> nothing happens until the human clicks Apply.**"

**Click Apply.** Factor checkboxes light up. **Continue** > walk briefly
through Methodology (pre-filled dropdowns) > **Continue** > Constituents
> Backtest.

> "This is the backtest screen: the chart compares our index with the
> benchmarks, and the scorecard below is what a research team checks
> before publishing. In this demo the backtest is illustrative; in
> production this step runs on the platform against your history."

(The chart, scorecard and constituents are the same whatever the
methodology. If someone asks "what if we add momentum?", say it's
illustrative rather than changing inputs live.)

**Clean Room talk track (architecture, not clicked):**

> "In production this runs in a **Clean Room**. Two things stay private
> at once. The recipe behind the index, your proprietary signals, never
> leaves your side; the customer gets constituents and weights, not the
> secret sauce. And if a customer compares the index with their own
> portfolio, **their holdings never leave their side either**. Only the
> result comes back. **Neither side sees the other's data.**"

**Click through to Factor Lab. On a variant, click *Flag for
submission*, then *Submit flagged (1) to Index Committee*.** (The submit
button stays disabled until a variant is flagged.)

> "The researcher names the index, *Mid-Cap Defenders* or whatever, and
> writes a short description. **This is where the human signs off**: the
> AI did the draft, the human commits to the name and the intent."

**Click Submit for committee approval > "View in Indexes catalog".**

> "Now it's in the catalog, status *Submitted, awaiting approval*. It's
> not live until your committee signs off, same as today. **A sentence
> to a listed product in minutes, not months.**"

**Click back to `/indexes`.**

> "And here's what a customer sees: they discover the index in the
> catalog and click License. On the platform, that's a Delta Share,
> which also reaches clients who aren't on Databricks (Snowflake,
> BigQuery, on-prem) through open protocols. **One artifact powers both
> sides: the team that built it and the customer that licenses it.**"

**Pitch hook:** "If your index team ships new smart-beta in an
afternoon instead of a quarter, and each new product is AI-addressable
from day one, **that's how Databricks lets your product team scale the
move to AI**. Same story for custom data bundles and scenarios."

---

## Beat 5 - Open distribution + audit: the closer (2 min)

**Click:** `/connect-ai` (talk track only; no external client)

> "How does this reach a customer's own AI tools? Every surface you've
> seen (datasets, governed metrics, Genie spaces, semantic search over
> the research notes) is also something an agent can call as a tool.
> Inside the workspace, AI surfaces call them today. Databricks also
> exposes managed MCP servers, the open protocol Claude, ChatGPT and
> others use to reach outside tools, so the publisher doesn't write
> connector code per dataset. Same permissions as the data itself, all
> the way through to the AI."

Point at the example questions on the page. Don't open or claim
individual tool counts, and don't promise a Claude Desktop demo; the
page says external agent integration is coming.

**Click `/audit` in the side nav.**

> "Last piece. Audit. Every AI turn in the dock lands in Lakebase,
> Databricks' managed Postgres, next to the data-read log, in one
> timeline."

**Before this beat, ask the dock one question.** Then point at the newest
entry.

> "That entry is the question I asked the dock a moment ago: persona,
> page, latency, error state, all queryable. If compliance asks 'what
> did this client read this quarter, and what did they ask the AI about
> it?', that's a query, not a project. **AI without an audit trail is a
> non-starter for fiduciaries.**"

(Known: the user column shows "anonymous" and the route shows
"helix-ai-supervisor". The data-read rows are seeded for the demo.)

---

## Close - 60 seconds

> "Five beats, one thesis: **the platform under your flagship product
> should be doing the AI heavy lifting so your product team can scale.**
>
> What I showed:
>
> 1. **Governed metric views**: same number in Genie, dashboards and
>    SQL. Edit once, every consumer follows. The boring magic compliance
>    rewards.
> 2. **Ambient AI**: inline agent tiles and a persistent dock on every
>    page, all on one governed model endpoint. Product teams ship AI
>    features without per-feature engineering.
> 3. **Intent > action > human applies**: analysts describe intent, AI
>    authors typed proposals, humans confirm. Adoption-safe for
>    fiduciaries.
> 4. **Index Builder + catalog > license**: your index team drafts new
>    smart-beta from a sentence, listed as a licensable product on day
>    one. *This is the scale-your-move-to-AI beat.*
> 5. **Open distribution + audit trail**: every surface is an agent
>    tool, and every AI conversation is logged.
>
> What's genuinely Databricks-differentiated for the publisher:
> - **UC Metric Views** as governed, queryable measures in the catalog
>   itself, not a semantic-layer add-on.
> - **Managed MCP servers** over Genie and Vector Search.
> - **Open Delta Sharing + Iceberg REST**: reach non-Databricks
>   subscribers without forcing them onto Databricks.
> - **Lakebase** for AI chat history under the same governance as the
>   data.
>
> Where parity exists: Marketplace listings, per-recipient sharing,
> general SQL access.
>
> The decision factor isn't features. It's whether your product team
> ships AI-native capabilities at platform velocity, or hires an engineer
> per dataset. Questions?"

---

## Backup material - Q&A prep

### "How does the AI know what to do on each page?"
> "Every AI call goes to one Databricks Foundation Model endpoint (Claude
> Sonnet on Model Serving). Each page sends the model its grounding: the
> persona, the page's data, and the actions the page can take. The model
> either answers from that grounding or proposes one of the page's typed
> actions. Genie handles natural-language questions over tables on the
> `/genie` page; Vector Search powers the research search."

### "How does Index Builder author all those fields from one sentence?"
> "The page registers an `apply-methodology` action with a schema
> declaring every field the model may set: universe, weighting,
> rebalance, benchmarks, risk constraints. The model returns an object
> matching the schema; the pill renders it; the user applies. **The page
> is the source of truth for what's authorable.** Same pattern works for
> any catalog object."

### "What if the AI's proposal is wrong?"
> "Human in the loop. The proposal shows every value before Apply. The
> user can dismiss and ask again, or change any field after applying.
> The AI speeds up the analyst; it doesn't replace their judgment."

### "Where do the metric views live, and how are they kept in sync with the dashboards?"
> "In Unity Catalog, next to the tables. `DESCRIBE METRIC VIEW` shows
> the YAML. Genie spaces include them alongside source tables; the
> dashboards and the workbench query them with `MEASURE()`. **There's
> no sync.** The metric view IS the definition; everything else reads
> it."

### "What's the audit story for AI and data access?"
> "On the platform, data access and agent tool calls are recorded in
> Unity Catalog's system audit tables, and UC grants gate what any tool
> can read: change a subscriber's grants and the AI's answers change on
> the next call. In this demo, the AI turns on `/audit` are live from
> Lakebase; the data-read rows are seeded."

### "Could this be re-skinned as the publisher's flagship product?"
> "Yes: Demo Setup > Brand. The topbar, wordmark and AI responses all
> switch. We left it generic on purpose; the publisher's design team
> would own the wrapper."

### "What about per-customer customization beyond the catalog?"
> "Two patterns. Custom indexes via Index Builder, which we just saw.
> Custom data bundles via `/bundle-builder`: pick columns, universe and
> refresh, and on the platform each contract becomes a SQL view plus a
> per-recipient Delta Share. No copy, no per-contract pipeline. (The
> page shows the quote; it doesn't create the share.)"

### "How would my product team add a new dataset that becomes AI-addressable?"
> "Land the table in UC. Tag it. Add it to a Genie space so
> natural-language questions can hit it, and to a Vector Search index if
> it's unstructured. **The engineering work per dataset is the data
> engineering itself, not the AI integration.**"

### "Where does the chat history live, and who can see it?"
> "Lakebase, Databricks-managed Postgres, schema `helix_chat`: a
> conversations table and a messages table with persona, page, latency,
> error and timestamp per row. The app reads it with its own service
> principal. The `/agents` Live Activity panel and `/audit` read from
> it directly."

### "What's the migration cost if the publisher is on a different stack today?"
> "Depends on the layer. The catalog layer (Delta tables in UC) is the
> heaviest move. The publishing layer (Delta Sharing, Marketplace,
> agent tools) is additive: keep your stack and add Databricks as a
> publication channel. Customers on Snowflake consume via Iceberg REST
> without a Databricks account."

### "How do the inline agents compare to a chatbot?"
> "A chatbot puts AI in a destination: go to a tab, type, get an answer.
> Inline agents put AI in the workflow: the briefing, the flags and the
> follow-ups are already on the page as tiles, persona-tuned. The dock
> covers the gaps."

---

## Surfaces NOT in the demo (available if asked)

- **`/companies`**: the full 503-name universe. Sector / watchlist /
  sort. Click a ticker for its per-company agent panel.
- **`/research/inbox`**: analyst note triage, persona-filtered.
- **`/research`**: the 50-note research library.
- **`/portfolios`**: persona holdings with factor exposures,
  concentration and ESG (synthetic holdings).
- **`/markets`**, **`/markets/equity`**, **`/markets/fixed-income`**,
  **`/markets/banks`**, **`/markets/macro`**: workspace pages with
  inline tiles and live SQL panels. Embedded AI/BI dashboards are on the
  dataset pages' Dashboard tab.
- **`/bundle-builder`**: custom data bundle quotes.
- **`/developer`**: API / SDK surface for the developer persona.
- **`/licenses`**: the persona's entitlements.
- **`/ontology/schema`**: formal W3C OWL view of the ontology.
- **`/agents`**: inventory of each inline agent, plus live activity.
- **`/workbench`**: SQL editor with autocomplete and sample queries.
- **Demo Setup gear**: brand re-skin, AI tile refresh.
