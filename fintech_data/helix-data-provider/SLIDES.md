# Helix Demo — Setup Slides

**Audience:** Data publisher business + product executives
**Slot:** 3 slides · ~3 min total · immediately before the 12-min Helix demo
**Goal:** set up the demo by showing (1) what the platform does for a
data publisher, (2) why that matters — naming the failure mode every
publisher has felt, and (3) what they're about to see.

Helix is presented as a **reference implementation** — a working
example of what the platform underneath enables. We are NOT positioning
it as a competitor to the publisher's flagship product. The audience should leave thinking
"that's what we could build on top of Databricks," not "that's better
than what we have."

---

## Slide 1 — Publish once. Govern centrally. Activate everywhere.

**On-slide (architecture diagram, built bottom-up):**

- **Top row — AI Assistants + Agent Workflows:**
  ChatGPT · Claude · Copilot · Glean · Custom Agents · App Workflows
- **Governed AI Access:** MCP Server · AI Gateway
- **Business Semantics:** Metric Views · Definitions · Measures ·
  Dimensions · Relationships · Synonyms
- **Product Activation:** Tables · Views · Genie Spaces · Vector
  Search · Functions · SQL
- **Platform Governance:** Access Controls · Lineage · Discovery ·
  Certification · Audit
- **Open Data Foundation:** Delta Lake · Iceberg · Parquet

**Speaker notes — layer-by-layer build (~55s total):**

*Build 1 — Open Data Foundation reveals:*

> "Start at the bottom. Your data, in open formats. No vendor lock at
> the storage layer — any cloud can read this."

*Build 2 — Platform Governance reveals:*

> "Layer one up: governance built into the platform, not bolted on.
> Access controls, lineage, discovery, certification, audit — all
> queryable, all enforced at the catalog."

*Build 3 — Product Activation reveals:*

> "Now the activation layer. Same data, multiple consumer shapes —
> tables for SQL, Genie rooms for natural-language asks, functions
> for callable tools, semantic search over unstructured content."

*Build 4 — Business Semantics reveals:*

> "Above that, the semantic layer. Metric views, definitions,
> dimensions, synonyms. This is where your YTD return — or your OAS
> spread, or your factor scores — gets defined ONCE. Every consumer
> below references it."

*Build 5 — Governed AI Access reveals:*

> "Now the AI access layer. The MCP server is the standard interface
> every modern AI client speaks. The AI Gateway sits in front of it
> so you control what model handles which question. Both inherit the
> governance from the layers below."

*Build 6 — AI Assistants + Agent Workflows reveal (top row):*

> "And finally — the top. Whatever AI tool your customers prefer —
> ChatGPT, Claude, Copilot, Glean — your data shows up natively.
> Custom agents your customers build, embedded app workflows — same
> access path, same governance, same audit trail."

*Closer — point at the headline:*

> "Three verbs. **Publish once.** Your team commits the data, the
> metrics, the indexes once. **Govern centrally.** Every layer
> inherits the same controls. **Activate everywhere.** Whatever AI
> tool your customer reaches for, your catalog answers."

---

## Slide 2 — Why AI hasn't compounded for data publishers

*The empathy beat. Every exec in the room has shipped AI features in
the last 18 months. None of them feel like they've compounded. Naming
the four failure modes earns the right to point back at Slide 1 as
the answer.*

**On-slide (4 failure modes, each maps to a Slide 1 layer):**

1. **Inconsistent business definitions**
   *YTD return means three different things across three surfaces.*
   → Slide 1 layer: Business Semantics

2. **Fragmented knowledge**
   *Indexes, analyst notes, factor methodologies live in silos that
   don't talk to each other — AI can't reach across.*
   → Slide 1 layer: Product Activation

3. **Governance disconnected from AI workflows**
   *Entitlements applied at the API don't carry through to the AI
   tools customers actually use.*
   → Slide 1 layer: Governed AI Access + Platform Governance

4. **No lineage on outputs**
   *Customer asks AI a question, can't trace back to which dataset,
   model, or version answered.*
   → Slide 1 layer: Platform Governance (Lineage + Audit)

**Speaker notes (~60s):**

> "Every data publisher in this room has shipped AI features in the
> last 18 months. Press releases went out. Demos were built. And yet
> — be honest — those features haven't compounded. The next dataset
> still feels like a one-off. The next AI capability still needs a
> separate engineering team. Customers still can't reach across your
> products from their AI client of choice.
>
> Four reasons that happens, and we see them at every publisher we
> work with.
>
> **One — inconsistent business definitions.** YTD return means one
> thing in the dashboard, something slightly different in the API,
> and a third thing when your AI agent computes it on the fly. That's
> the Business Semantics layer of the platform you just saw.
>
> **Two — fragmented knowledge.** Your indexes don't know about your
> analyst notes. Your factor methodology doesn't know about your ESG
> overlay. AI can't reach across silos that don't share a catalog.
> That's the Product Activation layer.
>
> **Three — governance disconnected from AI workflows.** Your API
> entitlements don't carry through to Claude or ChatGPT. Every new
> AI client becomes a new permissions surface to maintain. That's
> the Governed AI Access and Platform Governance layers — same grants
> all the way through.
>
> **Four — no lineage on outputs.** A customer's AI answered a
> question. Which dataset? Which model? Which version? If you can't
> answer that for a regulator, you can't ship AI to fiduciaries.
> Audit and lineage are platform features here, not a separate
> system.
>
> The platform you saw a minute ago isn't AI infrastructure bolted
> onto a data product. It's a data product where the AI infrastructure
> is the platform."

---

## Slide 3 — Position the demo

**On-slide:**

- **Helix:** a working reference app modeled on a publisher's catalog
  (datasets, models, indexes, analyst notes)
- Real platform, real market data, real governance, not a deck
- The wrapper UI came together in days. The **platform underneath**
  is what the demo is about
- 5 beats · 12 minutes · honest about what's differentiated vs.
  parity

**Speaker notes (~40s):**

> "What you're about to see is a working app we built called **Helix**.
> Not slides, not a mockup — a real Databricks Apps deployment,
> running against a real workspace, with a slice of data shaped like
> a publisher's catalog. The market data is real and current; the
> client data, portfolios and analyst notes are synthetic, and every
> client and note is fictitious.
>
> We built Helix as a reference implementation so your team can see —
> in a working surface — what the platform underneath enables.
> **Helix isn't something the publisher ships.** It's the proof that when the
> platform owns the AI infrastructure, the wrapper around it comes
> together in days, not quarters. Your own product surfaces would
> replace this UI; the data, the metrics, the AI tools all stay.
>
> Twelve minutes, five beats. I'll be honest where Databricks is
> genuinely differentiated and where parity exists — because an exec
> audience deserves the parity story, not just the marketing one.
> Let's go."

---

## Handoff to demo (DEMO_SCRIPT.md)

After slide 3, switch to the deployed app (URL from the installer, or
`databricks apps get <app-name> -p <profile>`) and run the 12-min demo
in DEMO_SCRIPT.md, beats 1-5. Run the DEMO_SCRIPT.md pre-flight first.
