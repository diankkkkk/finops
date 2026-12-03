---
marp: true
title: Meridian Partners — Wealth Advisor Intelligence
description: Field pitch deck for the AWM Wealth Advisor Intelligence demo (art of the possible for wealth)
paginate: true
---

<!--
Pitch deck for the Meridian Partners — Wealth Advisor Intelligence demo.

This is a Marp-compatible Markdown deck: each `---` starts a new slide, and it
renders to slides with `npx @marp-team/marp-cli enablement/PITCH_DECK.md -o deck.html`
(or `--pdf` / `--pptx`). It also reads top-to-bottom as a plain document.

Companion assets:
- Talk track / live walkthrough: ../DEMO_SCRIPT.md
- Deployment runbook: ../DEPLOYMENT.md

Meridian Partners is a FICTIONAL firm. Every household, beneficiary, trust,
document, and figure referenced here is synthetic and fabricated for
illustration — no real client data, names, logos, or PII.
-->

# Wealth Advisor Intelligence

### One governed workspace for the ultra-high-net-worth advisor's day

**Meridian Partners** · Art-of-the-possible for Wealth & Asset Management

*Built on Databricks — the Lakehouse you already run on*

---

## The problem

An UHNW wealth advisor's day is **spread across siloed systems**:

- Portfolio & performance in one tool, CRM notes in another
- Trust & estate structures buried in PDFs and legal review queues
- Held-away assets and wallet-share signals that never surface
- Leadership flying blind across the book until quarter-end

**The cost:** missed opportunities, attrition risk caught too late, and hours
of manual stitching instead of client time.

---

## The opportunity

Meridian Partners serves **complex UHNW households** — multi-generational
wealth, trusts, alternative investments, and layered beneficiary structures.

The advantage goes to the firm that can put **360° household context + AI that
acts on it** in front of every advisor, **governed** end to end.

> Sub-industries in frame: **Wealth & Asset Management (WAM)** and
> **Alternative Investments (AltInv)**.

---

## The solution

**A single Databricks App** that gives the advisor their whole day in one place:

- **360° household view** — managed & held-away assets, wallet share, net worth,
  trust entities, attrition risk
- **AI-surfaced relationship insights** with the evidence behind them
- **Trust & estate complexity** made legible — family maps, review-needed flags
- **Clause-level document intelligence** with source citations
- **A leadership view** across the entire book

All grounded in the firm's **own data**, all governed by **Unity Catalog**.

---

## A day in the life

| Screen | What the advisor gets |
|--------|----------------------|
| **Advisor Cockpit** | Per-household 360°: KPIs, three AI Top-Insight cards, propensity scores |
| **Opportunity Detail** | How the agents built an opportunity — value, probability, next steps, evidence |
| **Agent Orchestration** | Multi-step cascade drafts a client outreach email for human approval |
| **Trust & Estate** | Trust inventory, Family & Beneficiary Map, complex-asset allocation |
| **Clause Intelligence** | Detected clauses cited to article/page/line, plain-English reads |
| **Leadership Dashboard** | Aggregated KPIs across advisors, each with an AI insight + drill-in |
| **Advisor Chat (Genie)** | Natural-language questions over the governed dataset |

---

## The AI story

Insights, opportunities, and clause findings are the output of a
**multi-supervisor agent** that combines:

- **Genie** over the **structured** household data, and
- a **Knowledge Assistant** over the **unstructured** trust & estate documents,

…all **governed by Unity Catalog** — so the AI only ever sees what it's allowed to.

---

## Genuinely generative — not a mockup

The **outreach email** on Agent Orchestration is really LLM-generated:

- Foundation Model API (`databricks-claude-sonnet-4-5`) via the **AI Gateway**
- Cached at most once per household per day in **Lakebase**
- Deterministic fallback so it **always renders** in a live room

The advisor stays in control — the draft is written **for human approval**,
never sent automatically.

---

## Architecture

- **Frontend** — React + TypeScript, Vite, Tailwind, on **Databricks AppKit**
- **Backend** — Express/Node (AppKit); Lakebase CRUD for document/beneficiary edits
- **Data** — Unity Catalog schema; every widget reads a pre-computed `gold_*` table
- **AppKit plugins** — Analytics (SQL Warehouse), **Genie**, **Lakebase** (Postgres),
  **Files** (UC Volume — serves trust PDFs inline), and **Model Serving**
  (the multi-agent supervisor + outreach model)

> Deploys as a **Databricks Asset Bundle** across dev / prod / AWS / Azure / GCP —
> Genie, Vector Search, the Knowledge Assistant, and the Multi-Agent Supervisor
> are all provisioned automatically, no manual UI steps.

---

## Governed & trusted by design

- **Data stays in Unity Catalog** — one governance boundary for structured and
  unstructured data alike
- **Model calls route through the AI Gateway** — central rate-limiting, logging,
  and model management
- **Secrets live in Databricks secret scopes** — nothing hardcoded
- **Role-aware personas** — advisor, trust officer, and leader each see a
  scoped set of screens

*All data in the demo is **synthetic and fabricated** — no real clients or PII.*

---

## Built for three personas

- **Advisor** — the primary seat: Home → Opportunity → Trust & Estate →
  Clause Intelligence → Reports
- **Trust Officer** — Trust & Estate, Clause Intelligence, Activities
- **Leader** — Leadership Dashboard + drill-in report tabs, visibility across
  all advisors

One app, one dataset, three governed points of view.

---

## Why Databricks

- **No new data platform** — it runs on the **same Lakehouse** the firm already has
- **Structured + unstructured, one governance model** — UC over tables *and* documents
- **Real agentic AI**, not slideware — Genie + Knowledge Assistant + Model Serving
- **Portable** — one bundle deploys the entire demo to any cloud with identical
  households and documents

**The art of the possible for wealth — grounded in your own data.**

---

## Demo flow at a glance

1. **Advisor Cockpit** — peel the onion on one household
2. **Opportunity Detail** — the evidence behind an AI opportunity
3. **Agent Orchestration** — watch the cascade draft an outreach email
4. **Trust & Estate** — why a trust needs restructuring
5. **Clause Intelligence** — document review with citations
6. **Leadership Dashboard** — the book-wide view
7. **Advisor Chat (Genie)** — ask in plain English (close)

> Full talk track in [`DEMO_SCRIPT.md`](../DEMO_SCRIPT.md).

---

## Take it for a spin

- **Run the demo:** [`DEMO_SCRIPT.md`](../DEMO_SCRIPT.md) — screen-by-screen walkthrough
- **Deploy it:** [`DEPLOYMENT.md`](../DEPLOYMENT.md) — cloud-neutral runbook
- **Set up the data:** [`setup/`](../setup) — idempotent setup / teardown

**Thank you.** Let's talk about what this looks like on *your* book.
