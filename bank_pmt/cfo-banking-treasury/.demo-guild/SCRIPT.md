# CFO Treasury Command Center — Demo Script

## Overview

This is a "day in the life of a Treasurer" demo for a fictional ~$70B US super-regional bank. The application is a **Databricks App** — a Flask + React single-page application deployed on Databricks Apps infrastructure, backed by governed **Unity Catalog** tables, with embedded **Genie** natural-language chat, real-time payment telemetry, and an agentic ALCO pre-read generator. The entire data estate flows through a bronze → silver → gold medallion architecture, and every number the app shows is traceable to a governed Unity Catalog table.

---

## Databricks Products Featured

| Product | Role in Demo |
|---|---|
| **Databricks Apps** | Hosts the Flask + React application; service principal auth, user-forwarded tokens |
| **Unity Catalog** | Single governed data estate; bronze/silver/gold medallion; lineage tracking |
| **Genie (AI/BI)** | Embedded natural-language chat over treasury tables; scripted and live Q&A |
| **Databricks Marketplace** | Live Federal Reserve H.15 yield curve data (external data product) |
| **Lakeflow / Structured Streaming** | Real-time FedNow & Fedwire event ingestion (referenced in architecture panel) |
| **Declarative Pipelines** | Continuous reconciliation with data-quality expectations (architecture panel) |
| **Mosaic AI** | Intraday position forecasting and dynamic buffer sizing (architecture panel) |
| **AI/BI Dashboards** | Governance and limit-utilization views |
| **Databricks Asset Bundles** | CI/CD deployment of the app, jobs, and data setup |
| **SQL Warehouses** | Powers all dashboard queries and Genie conversations |

---

## Demo Script (~5 Minutes)

### Opening Hook — Set the Scene (30 seconds)

> "Imagine it's 9:45 AM on a Monday. You're the Treasurer of a $70B super-regional bank. The Fed just moved rates, your uninsured deposit mix is creeping toward the board ceiling, and CCAR submission is 47 days away. Your team used to spend the first two hours of every morning reconciling three spreadsheets across three teams before anyone could answer a single risk question. This is what that morning looks like on Databricks."

**Navigate to:** The app's default landing page — the **Command Center** tab.

---

### Step 1 — Command Center: One Governed View (60 seconds)

**What to show:** The Command Center tab — the default view on load.

> "The first thing Sarah Chen — our Treasurer — sees is a single governed view. Every number here traces back to Unity Catalog. There's no copy-paste, no overnight batch, no 'which version is right.' The market ticker at the top is pulling live Federal Reserve H.15 yield curve data directly from **Databricks Marketplace** — a real external data product installed into the same catalog."

Point to the **six KPI tiles** across the top:

> "Six tiles, six risk dimensions — Fed Reserve balance, LCR, CET1, NSFR, uninsured deposits, and NIM. Notice the uninsured deposits tile is yellow. That's not a hardcoded color — it's computed at query time against the board ceiling stored in the governed table. The sparkline trend shows it's been climbing all week."

Point to the **Fed Reserve intraday chart**:

> "Below that, the Fed master account balance plotted intraday — actual versus projected to end of day, with the daylight overdraft floor as a hard reference line. This is live off the Fedwire and FedNow event stream."

Point to the **AI alert rail** on the right:

> "On the right, four AI-generated alerts — severity-ranked, narrated in plain English, and routed to the right owner. Alert A-2041 is the watch item: uninsured deposits just crossed the 40% board ceiling. The alert tells Sarah *why* it happened — three specific institutional relationships rotating out — and what to do about it. That's not a threshold ping. That's a reasoned, actionable insight grounded in the governed data."

**Value to emphasize:** One governed view replaces three teams reconciling three spreadsheets. Every metric is live, traceable, and actionable.

---

### Step 2 — Genie: Ask the Data Anything (60 seconds)

**Navigate to:** The **Genie One** link in the sidebar (or the embedded Genie panel at the bottom of the Command Center).

> "Now here's where it gets interesting. Sarah doesn't need to know SQL. She types a question."

**Type or show the pre-loaded prompt:**

> *"If the Fed cuts 50bps and 12% of non-maturity deposits run off, what happens to NIM and where does LCR land?"*

> "Genie runs that against the governed gold tables — the same tables behind every tile you just saw. It comes back: NIM compresses about 9 basis points, 12-month NII falls roughly $140 million, and LCR draws to around 116% — still well above the 100% floor. The largest drag is retail MMDA. And it arms an alert if runoff crosses 15%."

> "This isn't a canned response. Genie is generating SQL against `{catalog}.{schema}` in real time, and the app surfaces the ontology — which governed entities the answer was grounded in — right alongside the response. Every answer is traceable."

**Value to emphasize:** Natural-language access to governed data. No BI analyst in the loop. The answer is as trustworthy as the data it came from — and you can see exactly which tables it used.

---

### Step 3 — ALCO / Governance: Limits, Decisions, and the AI Pre-Read (60 seconds)

**Navigate to:** The **ALCO / Governance** tab.

> "Every week, the Asset-Liability Committee meets. Historically, the pre-read took three people two days to assemble. Here's what that looks like now."

Point to the **limit utilization table**:

> "Seven board limits, live. Five green, one yellow — deposit beta at 92% of ceiling — and one breach: uninsured deposits at 102% utilization. Every limit has an owner, a threshold, and a current value, all computed from the same gold tables."

Point to the **decision log**:

> "Below that, the decision log. DEC-118: the Treasurer approved a $1.5 billion received-fixed swap overlay this morning to defend NIM — that's the hedge that shows up in the ALM tab. DEC-117: retention pricing launched on the three rotating-out relationships. Every decision is linked to the alert that triggered it. Full audit trail, in the governed layer."

Click **Draft pre-read**:

> "Now watch this. One click. Genie reads every governed section — liquidity, capital, IRR, deposit stability, limit utilization, decisions — and assembles a full ALCO committee document. Pack ID stamped, ready to export to PDF. One page that used to take three teams two days. And because it's grounded in Unity Catalog, every number in it is the same number on the dashboard."

**Value to emphasize:** Governance automation. The pre-read is not a template — it's a live document assembled from governed data at generation time.

---

### Step 4 — FedNow Control Tower: Real-Time Settlement Intelligence (45 seconds)

**Navigate to:** The **Liquidity & FedNow** tab, then scroll to the FedNow Control Tower section.

> "One more capability that's unique to this demo. Real-time payment settlement."

Point to the **payment rails status cards**:

> "Four rails — Fedwire, FedNow, RTP, ACH — status updated on every settlement event. FedNow is showing elevated today: 2.1 times normal weekend velocity."

Point to the **buffer sizing slider**:

> "Here's the interesting part. The system is recommending an $820 million intraday buffer — down from the defensive $900 million default. Why? Because at the current outflow velocity, $820 million holds settlement risk under 2% while releasing about $80 million of idle cash. That's roughly 0.6 basis points of NIM. Drag the slider and watch the risk and NIM drag numbers update in real time."

> "This is Mosaic AI running an intraday forecast off the Lakebase-backed event stream — the same governed lakehouse, now operating at payment-event latency."

**Value to emphasize:** The settlement window is gone. Treasury operations, liquidity risk, and payments are now one governed, real-time view — not three separate systems.

---

### Closing — The Platform Story (30 seconds)

**Navigate to:** The **Platform & Architecture** tab (optional, or describe verbally).

> "Everything you just saw runs on a single Databricks platform. Bronze subledgers ingested via Lakeflow Structured Streaming. Silver facts cleaned through Declarative Pipelines with data-quality expectations. Gold KPIs computed and served to the app. Genie sitting on top of the same Unity Catalog tables. The app itself deployed as a Databricks App — one bundle, one deploy command, reproducible in any workspace."

> "The CFO doesn't need a data warehouse, a BI tool, a separate AI platform, and a payments system. It's one governed lakehouse. And the Treasurer gets her morning back."

**Final value statement:**

> "One governed view. Natural-language access to every risk metric. Automated governance documentation. Real-time settlement intelligence. All on Databricks — and all traceable to the same Unity Catalog tables."

---

## Key Value Points by Persona

| Persona | Key Message |
|---|---|
| **Treasurer / CFO** | One governed view replaces three teams reconciling three spreadsheets; morning risk review in minutes, not hours |
| **Head of Liquidity** | LCR, NSFR, deposit stability, and intraday position in one place; stress scenarios run on demand |
| **Head of ALM** | NII sensitivity, repricing gap, and hedge positions grounded in the same gold tables as the regulatory ratios |
| **Capital Planning** | Nine-quarter CCAR projection runs continuously on the live book; trough and headroom always current |
| **Treasury Operations** | Real-time FedNow/Fedwire telemetry; AI-optimized buffer sizing; no manual reconciliation |
| **CRO / Risk Committee** | Every limit has an owner, a threshold, and a live value; breaches surface automatically with recommended actions |

---

## Demo Tips

- **Mock vs. live data:** The app can run entirely on a governed snapshot (no warehouse required for the demo) or against live Unity Catalog tables. The data story is identical either way — the snapshot is seeded from the same governed tables.
- **Genie questions that work well:** "What is the binding liquidity constraint right now?", "Are we CCAR-safe under severely adverse?", "Who is driving the uninsured deposit increase?", "What defends NIM if the Fed starts cutting?"
- **The FedNow slider** is the most interactive element — drag it left and right to show risk/NIM tradeoff updating live.
- **The ALCO pre-read** takes about 3 seconds to generate — let it run; the step-by-step progress animation reinforces the "reading governed tables" narrative.
- **Lineage:** After a Genie response, point to the ontology panel that appears below the answer — it shows which Unity Catalog entities the SQL touched, with links to the catalog explorer.