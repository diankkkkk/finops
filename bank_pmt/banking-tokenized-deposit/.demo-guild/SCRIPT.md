# Tokenized Deposit Control Tower — Demo Script

## Overview

**Demo:** Banking Tokenized Deposit Control Tower
**Sub-industry:** Banking & Payments
**Persona:** Solutions Architect presenting to banking executives (CFO, AML officer, Operations lead, Head of Digital Assets)
**Duration:** ~5 minutes
**Core message:** *Tokenization moved the money. It didn't move the hard part.*

---

## What This Demo Shows

Atlas Global Bank (a fictional illustrative bank) operates across **both** payment rails simultaneously — traditional (SWIFT, FEDWIRE, ACH, core deposits) and a tokenized deposit rail (blockchain-settled, 1:1 backed by core deposits). The demo is a **Databricks App** — a React frontend backed by a FastAPI server — that queries a governed **Unity Catalog** lakehouse (bronze → silver → gold medallion architecture), an operational **Lakebase** (managed Postgres) instance for live case state, and a **Genie** space for natural-language analytics. All data is synthetic and deterministic.

Two scripted scenarios anchor every screen:

- **Scenario A — Acme Manufacturing:** A legitimate $50M intragroup tokenized transfer (Singapore → New York). Settled in seconds, reconciled 1:1 to core, AML score LOW. The "good" case.
- **Scenario B — Nova Shipping Ltd:** A CRITICAL cross-rail laundering pattern — $8M → $7.9M → split into a tokenized transfer and a SWIFT wire to a high-risk jurisdiction, all within 27 minutes, via a 4-day-old wallet. Six AML rules fire, composite score 100.

**Databricks products on stage:** Unity Catalog, Delta Lake (bronze/silver/gold), Databricks SQL (serverless warehouse), Mosaic AI / Model Serving (Foundation Model for AML investigation summaries), Genie (natural-language analytics), Lakebase (managed Postgres for operational state), Databricks Apps (the delivery surface).

---

## Pre-Demo Checklist

- [ ] App is open and loaded in the browser (warehouse pre-warmed; the app self-warms on startup)
- [ ] Persona switcher is set to **CFO** (top-right of the header)
- [ ] Transaction 360 tab is pre-loaded with the Acme $50M transaction
- [ ] AML Control Center tab is pre-loaded
- [ ] Ask Genie tab is ready
- [ ] Dark mode is on (cleaner on a projector)
- [ ] No other browser tabs visible

---

## The Talk Track

### Step 1 — Set the Scene (0:00–0:30)

**[Open on the Overview / Executive Dashboard. Persona is set to CFO.]**

> "Good morning. I want to show you something that's been keeping treasury and compliance teams up at night.
>
> Banks are now running two payment rails at the same time. The traditional world — SWIFT, FEDWIRE, ACH — and a new tokenized deposit rail where a commercial bank deposit is represented 1:1 on a programmable ledger and settles in seconds.
>
> The tokenized rail is fast, transparent, and final. But here's the question nobody asks loudly enough: **does it play nicely with your AML engine? Your liquidity model? Your reconciliation team?**
>
> What you're looking at is Atlas Global Bank's Tokenized Deposit Control Tower — built on Databricks. One governed platform for both rails."

**Value to emphasize:** The problem is real and urgent. Tokenization creates a new blind spot unless you unify the data.

---

### Step 2 — The Persona Switcher: One Platform, Every Desk (0:30–1:00)

**[Point to the persona switcher in the top-right header. Click through CFO → AML → back to CFO.]**

> "Before we follow the money, notice this switcher. A new payment rail doesn't land on one team — it lands on every desk simultaneously. The CFO needs the position. The AML officer needs the alerts. Operations needs the reconciliation exceptions.
>
> Watch what happens when I switch roles."

**[Click CFO]** — sidebar shows *Your desk · CFO*: Overview, Liquidity, Payments, Transaction 360. Overview leads with tokenized volume and position.

**[Click AML]** — sidebar regroups to the investigator's tabs: AML Control Center, Transaction 360, Ask Genie. Overview leads with critical and cross-rail alert counts.

> "Same governed data. Same Unity Catalog. The lens changes — the access doesn't. In production, Unity Catalog column masks and row filters enforce this per viewer identity. Here I'm simulating the roles with the switcher.
>
> Let me land back on CFO and follow the money."

**Value to emphasize:** One governed foundation, role-appropriate views. This is the "governed access" story made visible and live.

---

### Step 3 — The Benign Transaction: Acme $50M (1:00–2:00)

**[Navigate to Transaction 360. The Acme $50M transaction loads by default.]**

> "Acme Manufacturing needed to move $50 million from their New York account to Singapore. Same legal entity, same currency, routine intragroup treasury move. They used the tokenized rail.
>
> The blockchain settled it in seconds. Immutable. Final.
>
> But here's what the blockchain *doesn't* tell you."

**[Point to the Customer card.]**

> "The blockchain tells you a wallet address moved $50 million. The governed lakehouse tells you *who* — Acme Manufacturing, KYC verified, risk LOW. *Why* — intragroup treasury transfer. *Risk* — AML score 20, only the large-transaction rule fired, which is expected for a treasury move of this size. *Liquidity impact* — New York USD down $50 million, Singapore USD up $50 million. And *reconciliation* — blockchain SETTLED, core POSTED, status MATCHED, zero exception value."

**[Point to the reconciliation card showing SETTLED = POSTED → MATCHED.]**

> "Blockchain tells us WHAT happened. The governed lakehouse tells us WHO, WHY, RISK, and IMPACT. That's the Transaction 360 experience."

**Value to emphasize:** The lakehouse adds the business context that the blockchain cannot provide. Unity Catalog governs who can resolve wallet-to-customer identity.

---

### Step 4 — The Red Flag: Nova Shipping CRITICAL Alert (2:00–3:00)

**[Switch persona to AML. Navigate to AML Control Center.]**

> "Now the hard part. Same day, different customer: Nova Shipping Ltd. Medium risk on paper — growing shipping company, international operations. Nothing alarming on the surface.
>
> But watch what happened in 27 minutes."

**[Point to the alert queue. Nova Shipping shows AML score 100, band CRITICAL, cross-rail icon.]**

> "One CRITICAL alert. Score 100 — the maximum. Let me open it."

**[Click the Nova row to expand the inline detail.]**

> "Six AML rules fired simultaneously. Large transaction — $8 million exceeded the threshold. Rapid movement — three transfers in under 30 minutes. Structuring — amounts just below the $10 million monitoring threshold. High-risk jurisdiction — a SWIFT wire to a counterparty in a sanctioned-equivalent country. New wallet — the destination wallet was four days old. And the one no single-rail monitor can see: **cross-rail movement** — a tokenized transfer followed by a SWIFT wire to the same counterparty, eleven minutes apart.
>
> Composite score: 130, capped at 100. CRITICAL."

**[Point to the cross-rail movement chain visualization showing the four legs.]**

> "Neither rail alone tells this story. The blockchain monitor sees wallet addresses moving tokens. The SWIFT monitor sees a wire to a high-risk jurisdiction. Only a unified model — one schema, both rails — sees the layering pattern."

**Value to emphasize:** Cross-rail visibility is the differentiator. This is the AML blind spot that tokenization creates and that Databricks closes.

---

### Step 5 — The Lakebase Case and AI Investigation (3:00–3:45)

**[Still on the AML detail. Point to the two cards: AI Investigation Summary and Operational Case — Lakebase.]**

> "The moment this alert fired, two things happened automatically.
>
> First, an AML investigation case was opened in Lakebase — Databricks' managed Postgres operational store. Case status OPEN, priority CRITICAL, assigned to the MLRO queue. The investigator opens it and sees the case notes already populated.
>
> Second, I can generate an AI investigation summary grounded strictly in the computed aggregates — the total amount moved, the elapsed minutes, the velocity multiple, the wallet age, the cross-rail gap. The model never invents evidence."

**[Click Generate on the AI Investigation Summary card. Wait for the response.]**

> "Three sections: assessment, likely typology, recommended next action. And it ends with: *HUMAN REVIEW REQUIRED — this is a decision-support summary, not a filing.*
>
> The machine surfaces the evidence. The compliance officer makes the decision. That's the right division of labor."

**Value to emphasize:** Mosaic AI Foundation Models grounded in governed data. Lakebase as the operational system of record alongside the analytical lakehouse. Human-in-the-loop compliance.

---

### Step 6 — Ask Genie (3:45–4:30)

**[Navigate to Ask Genie. The Genie space is configured with the Atlas Tokenized Banking Intelligence agent over the gold tables and metric views.]**

> "Every screen we've seen so far is pre-built analytics. But what about the question nobody anticipated?
>
> Let me ask Genie something that crosses domains."

**[Type or click the showcase question: "Why did New York liquidity fall and was any of the activity suspicious?"]**

> "This question touches three gold tables simultaneously — liquidity positions, AML alerts, and transaction 360. Genie translates it to governed SQL, runs it against the lakehouse, and returns a grounded answer."

**[Answer returns. Point to the response.]**

> "It tells me the $50 million Acme transfer reduced New York USD liquidity, that the movement was benign — intragroup treasury, AML score LOW — and separately flags the Nova Shipping CRITICAL alert as the suspicious activity on the same day. One question, three tables, one coherent answer.
>
> And notice the tag: answered from governed data, never hardcoded."

**Value to emphasize:** Genie as a governed natural-language interface over the semantic layer. The ontology — 13 business concepts, verified join paths, metric views — is what makes the answers trustworthy.

---

### Step 7 — Close: The Hard Part (4:30–5:00)

**[Navigate back to the Overview. The closing callout is visible: "Tokenization moved the money. It didn't move the hard part."]**

> "Here's what we've proven in five minutes.
>
> Acme moved $50 million on a blockchain. Settled instantly. Reconciled perfectly. Zero false alerts.
>
> Nova Shipping tried something suspicious across two rails. We caught it in 27 minutes — not three days later — because we had one unified schema, one AML engine, and one governed platform.
>
> Tokenization moved the money. It moved it fast, transparent, immutable.
>
> But tokenization didn't move the hard part. The hard part is knowing who is using your infrastructure, understanding what they're doing, detecting when they're breaking the rules, and acting fast.
>
> We didn't build a blockchain app. We built a compliance system that happens to use blockchain. And the same control tower works for SWIFT, FEDWIRE, and ACH.
>
> That's what Databricks does for banking."

**Value to emphasize:** The platform thesis — Unity Catalog, Delta Lake, Mosaic AI, Genie, Lakebase, and Databricks Apps working together as one governed intelligence layer around the payment rail, not as the rail itself.

---

## Anticipated Questions and Responses

| Question | Response |
|---|---|
| "How fast is the AML detection?" | Real-time for the alert; the Genie answer returns in under 10 seconds. The Lakebase case opens automatically. The warehouse is serverless — no cluster to spin up. |
| "What if Genie gets it wrong?" | Genie queries verified data and applies transparent rules. The SQL is auditable. The AI investigation summary is explicitly labeled decision-support, not a filing. The deterministic rule engine score stands independently. |
| "Is this a real blockchain?" | No — all data is synthetic and deterministic. Databricks is the intelligence layer *around* the rail, never the blockchain or token ledger itself. The architecture works with any programmable ledger. |
| "How does identity resolution work in production?" | Unity Catalog column masks and row filters tied to the viewer's Databricks identity enforce it. The persona switcher in this demo simulates that — in production, the AML officer's credentials unlock resolution; the CFO's do not. |
| "What about false positives?" | The seven additive rules are tuned — Nova triggered six simultaneously, which is the signal. A single large-transaction rule at score 20 (Acme) stays LOW. The cross-rail rule only fires when both rails are active within 60 minutes, which is a strong signal. |
| "Can this work with our existing core banking system?" | Yes. The bronze layer ingests raw events from any source — SWIFT messages, core payment postings, blockchain events. The silver normalization layer is where rail-specific schemas are unified. The gold layer and everything above it is rail-agnostic. |

---

## Architecture Reference (for technical follow-up)

```
Banking clients
  → Traditional rails (SWIFT / FEDWIRE / ACH / core)
  → Tokenized rail (wallets / tokens / ledger events)
      → Databricks Lakehouse (bronze → silver → gold)
          → Unity Catalog (governance / lineage / column-level semantics)
          → Genie (natural-language interface over the semantic layer)
          → Analytics (cross-rail, AML, liquidity, reconciliation)
          → Lakebase (operational state: AML cases, notes, exceptions)
          → Databricks Apps (the delivery surface)
```

**Key architectural points to land:**
- **Lakehouse** = historical and analytical system of record; cross-rail intelligence lives here
- **Lakebase** = low-latency operational state alongside the lakehouse, not instead of it
- **Unity Catalog** = one governance domain across chain events, KYC, core payments, and reference data
- **Genie** = governed natural-language access; the ontology (13 concepts, verified join paths, 12 metric views) is what makes answers trustworthy
- **Databricks is never the blockchain** — it is the intelligence layer around the rail