# Meridian Wealth Partners — AWM Advisor Demo Script

> Live walkthrough of the AWM Advisor Intelligence app: a wealth advisor's
> morning in one governed platform — structured portfolio data, unstructured
> filings, AI-generated alerts, and client IPS targets in a single application.

**App URL:** `https://<your-app-host>.aws.databricksapps.com/`
*(Meridian Wealth Partners is a fictional firm. Client names are synthetic;
issuer/ticker names are public market reference data. No real customer data or
PII appears in this demo.)*

**Total runtime:** ~8–9 minutes · 5 screens · 14 beats

| # | Screen | Time | Beat |
|---|--------|------|------|
| 0 | Portfolio Intelligence Dashboard | ~45s | The advisor's morning, framed |
| 1 | Portfolio Intelligence Dashboard | ~30s | Top KPI row — the first 10 seconds |
| 2 | Portfolio Intelligence Dashboard | ~20s | Asset Allocation donut — plant the private credit seed |
| 3 | Portfolio Intelligence Dashboard | ~25s | Top Holdings — "what's down" vs "why" |
| 4 | Portfolio Intelligence Dashboard | ~40s | Active Alerts — structured + unstructured together |
| 5 | Document Intelligence (FS KKR) | ~10s | Transition into the alert |
| 6 | Document Intelligence (FS KKR) | ~25s | Plain-language synthesis + citation |
| 7 | Document Intelligence (FS KKR) | ~35s | Key Metrics delta table |
| 8 | Document Intelligence (FS KKR) | ~20s | Mixed document sources, one pipeline |
| 9 | Document Intelligence (FS KKR) | ~30s | Management tone — the delta, not the document |
| 10 | Bridge → Orchestration | ~15s | From "what's wrong" to "who's exposed" |
| 11 | Multi-Agent Orchestration | ~90s | Three agents, one analyst workflow |
| 12 | Advisor Chat Interface | ~60s | Ask in plain English, export to PDF |
| 13 | Closing | ~30s | One platform, one governance framework |

---

## 0 · Portfolio Intelligence Dashboard — ~45s
**Action:** No click — stand at the screen.

**Voiceover:** "Before I show you anything — think about what a wealth advisor's
morning actually looks like today. They open four or five systems. They read a
stack of overnight alerts. They scan a spreadsheet someone built in Excel three
years ago. And by the time they actually talk to a client, it's 10 AM and half
their morning is gone. What you're about to see is what that morning looks like
when all of that — structured portfolio data, unstructured filings, AI-generated
alerts, client IPS targets — lives in one governed platform. One application.
One source of truth. Let me show you."

---

## 1 · Portfolio Intelligence Dashboard — ~30s
**Action:** Click/hover the top KPI row — Total AUM → Perf vs Benchmark →
Allocation Drift → Clients at Risk.

**Voiceover:** "This is the advisor's first 10 seconds. $20M AUM for this
advisor. Performance up 6.6% against benchmark. One asset above allocation drift
threshold. One client flagged as needing review. Every number here is live,
pulled directly from governed data in Unity Catalog. Not a snapshot someone
emailed. Not a report that ran last night. Right now."

**Databricks callout:** "And critically — every metric has full lineage. Your
compliance team can trace exactly which data source, which calculation, which
timestamp produced that 6.6%. That's governance built in, not bolted on." Also
note: "You can ask the portfolio assistant questions along the way — but we'll
get back to that later."

---

## 2 · Portfolio Intelligence Dashboard — ~20s
**Action:** Click/hover the Asset Allocation donut chart — call out the Private
Credit 2.1% slice.

**Voiceover:** "Equity-heavy at 50%. Fixed income, alternatives, private credit.
Now — that private credit slice, 2.1%. Small number. But watch what happens when
I cross-reference that with what the AI has already read in the filings."

**Databricks callout:** *(Plant the seed for the Alerts panel — don't explain
yet.)*

---

## 3 · Portfolio Intelligence Dashboard — ~25s
**Action:** Click/hover the Top Holdings table — gesture across the list, pause
on Blackstone −21.1%.

**Voiceover:** "109 holdings. Every wealth platform shows you what's down. The
question is whether it tells you why — and here, when the advisor looks at why
names are down, the system has already read the 10-K, pulled the relevant
language, and cited the exact passage. No analyst hours, no manual research."

**Databricks callout:** *(Build tension toward the Alerts panel — don't rush.)*

---

## 4 · Portfolio Intelligence Dashboard — ~40s
**Action:** Click/hover the Active Alerts panel — point to each alert one by one,
slow down on "FS KKR Capital Corp — Private Credit Health." Click the "Draft
Comms" button on a row.

**Voiceover:** "This is where we turn to the alerts. The AI has already read the
filings. It ingested Adobe's Q1 2026 earnings — flagged a surprise disclosure.
It read BlackRock's 8-K to find a credit event. And it caught UnitedHealth's
earnings miss from the 10-Q. Drift Analysis shows IPS compliance across his
entire book in one view. Standout: Silva Group PWM Discretionary, Private
Credit — Critical, $20K trade to resolve, $37K to target. Click 'Draft Comms' on
any row → fixes are one click away, not one meeting away. But this one — FS KKR
Capital Corp, Private Credit Health, from the Q1 2026 10-K — this is the art of
the possible moment. That's an unstructured document. A 200-page SEC filing. The
AI read it, extracted the covenant health signal, matched it to this client's
portfolio position, and surfaced it here. Without anyone asking. This is not a
chatbot. This is structured and unstructured data — working together,
automatically."

**Databricks callout:** "Every alert you see is grounded. It cites the exact
document, the exact filing date. That's not AI hallucinating — that's AI with a
citation. Your legal and compliance teams can audit every single inference the
system made."

---

## 5 · Document Intelligence (FS KKR) — ~10s
**Action:** Click the FS KKR alert from the dashboard (transition).

**Voiceover:** "I'm going to click directly into that FS KKR alert. And this is
where I want you to pay attention — because what you're about to see is not a
summary someone wrote. The AI read the documents."

---

## 6 · Document Intelligence (FS KKR) — ~25s
**Action:** Hover on the pink alert banner: "Private Credit Health / $61K
exposure / 10-K Q1 2026."

**Voiceover:** "First thing the advisor sees — a plain-language synthesis.
PIK/NII ratio of 33.1%. Nearly a third of FSK's net investment income is
non-cash. That means borrowers are paying interest by issuing more debt instead
of writing a check. The AI didn't just find that number — it interpreted it. It
told the advisor what it means for dividend sustainability and earnings quality.
That paragraph was generated from an unstructured document. No human wrote it. No
analyst spent two hours reading the 10-K."

**Databricks callout:** "And notice the source citation right there — 10-K Q1
2026. Every inference is grounded. Your compliance team can pull that exact
filing and find the exact paragraph. That's the difference between AI you can
trust and AI you have to babysit."

---

## 7 · Document Intelligence (FS KKR) — ~35s
**Action:** Point to the Key Metrics table — Q3 2025 vs Q4 2025 — slow down on
Leverage Ratio, Interest Coverage, Net Debt/EBITDA.

**Voiceover:** "Now look at the delta column on the right. These are the numbers
that matter. EBITDA down 57.8% quarter over quarter. Leverage ratio — this is
the one — jumped from 33.6x to 83.0x. Up 147%. Interest coverage at zero. That
is a company that cannot cover its interest expense from operations. Net
Debt/EBITDA up 146%. Free cash flow down 47%. Every single KPI here was extracted
from the filing automatically — structured and unstructured data reconciled in
one place. The advisor didn't build this table. They didn't ask for it. It was
waiting for them."

---

## 8 · Document Intelligence (FS KKR) — ~20s
**Action:** Gesture to the left sidebar — 10-K 2025, Q3 Earnings Transcript, CIM
2024, Covenant Compliance Report.

**Voiceover:** "Look at the document sources on the left. 10-K. Earnings
transcript. CIM from 2024. Covenant compliance report. These are fundamentally
different document types — public filings, a confidential information
memorandum, an internal compliance certificate. One pipeline. One platform. All
of it governed, all of it searchable, all of it feeding the same intelligence
layer. This is what we mean when we say structured and unstructured data in one
place — not as a marketing line, but as a working system."

---

## 9 · Document Intelligence (FS KKR) — ~30s
**Action:** Point to the Management Tone section — Q4 2025 Earnings Call —
"Deteriorating" badge — Prepared Remarks and Q&A sentiment bars.

**Voiceover:** "This is the piece that no spreadsheet can give you. Management
tone analysis from the earnings call transcript. Prepared remarks — 27%
positive, 38% neutral, 35% negative. Q&A — 23% positive, 42% neutral, 35%
negative. The system flagged the tone as 'Deteriorating' quarter over quarter.
In Q3, management was talking about BDC resilience and a constructive M&A
pipeline. In Q4, they're acknowledging NAV declines, missed NII guidance,
elevated nonaccruals, dividend cuts. The advisor didn't listen to that call. The
AI did. And it told them: the tone shifted. That's a signal. Act before your
client calls you asking why you didn't."

**Land this line hard:** "This is the delta, not the document. The advisor reads
one paragraph and knows everything that changed. That's the time savings. That's
the competitive edge."

---

## 10 · Bridge → Multi-Agent Orchestration — ~15s
**Action:** No click — bridge statement before navigating.

**Voiceover:** "So now the advisor knows — FS KKR is deteriorating. But this
advisor manages 109 holdings across multiple clients. The question isn't just
'what's wrong with this position.' It's 'who else is exposed, and what do I do
about it — right now, at scale.' That's where the agents take over."

---

## 11 · Multi-Agent Orchestration — ~90s
**Action:** Walk through the agent cascade visualization.

**Voiceover:** "Here's where we want to be really clear about what you're looking
at — because this is NOT a chatbot. A chatbot waits for you to ask a question.
What we built here is fundamentally different. We took an entire analyst
workflow — something that used to take hours of manual work — and broke it down
into three purpose-built agents, each owning a discrete step in the process.

- **Agent 1 — Research Agent:** Was already monitoring filings overnight. At 6:47
  AM it flagged a deteriorating credit health signal on KKR — caught in the Q3
  10-K before anyone on the desk opened their laptop. Nobody asked it to pull
  that. It was watching.
- **Agent 2 — Portfolio Construction Agent:** Didn't wait for a prompt. The
  moment Agent 1 flagged the risk, Agent 2 automatically cross-referenced every
  client account in the book — found 4 clients with FSK exposure.
- **Agent 3 — Client Personalization Agent:** Took that output and drafted
  hyper-personalized outreach for each client — in the advisor's tone,
  referencing their specific allocation relative to their IPS target. Not a
  generic template. A real draft, ready to send.

Three agents. Three discrete jobs. Running in sequence, autonomously, before the
advisor touched their keyboard. The advisor's only job at this point is the one
thing AI can't do — make the judgment call. Approve and send, or adjust the
message. That's the difference between a chatbot and an agentic workflow. One
answers questions. The other eliminates the work queue."

---

## 12 · Advisor Chat Interface — ~60s
**Action:** Type/show the query "Across my book, which BDC names have flagged
credit stress in latest filings?" Then point to the Export PDF button.

**Voiceover:** "We've shown you the proactive side — agents running autonomously,
catching risk before the advisor even knows to ask. But the advisor is also in
control whenever they want to be. Watch what happens when the advisor just...
asks a question. Plain English. No SQL. No analyst request. No waiting until
Monday's report. The answer comes back structured, quantitative, and grounded in
the actual data. TCPC — 73.7% depreciation to NAV, 4.14x realized loss
acceleration, 190% cumulative loss to NAV. FSK — 33% PIK reliance, meaning a
third of income isn't being received in cash. GBDC — non-accruals rising, NAV
declining. And it doesn't stop at the numbers — there's qualitative evidence
pulled from earnings call transcripts, analyst commentary, management language
shifts. The whole picture, in one response. And critically — there's an Export
PDF button right there. The advisor can take this straight into a client meeting
or a compliance review. No reformatting. No copy-paste."

**Databricks callout:** "This isn't ChatGPT with a wrapper. This is Genie —
Databricks' natural language to data interface — sitting on top of the firm's own
governed data in Unity Catalog. The model never leaves your environment. Your
client data, your position data, your filing data — none of it is used to train
an external model. None of it touches a public API. And because Databricks is
model agnostic, the firm isn't locked in. You want to run this on Claude today,
switch to a fine-tuned internal model next year, or layer in a specialized
financial LLM for covenant analysis? The platform supports it. You're not married
to one model provider — you're building on infrastructure that lets you evolve as
the model landscape evolves."

---

## 13 · Closing — ~30s
**Action:** No click.

**Voiceover:** "We started this morning talking about what AI could mean for
wealth management at institutional scale. What you've seen today isn't a
prototype. This is production-ready, running on the same Lakehouse architecture
the firm already uses for data. The question isn't whether this is possible — you
just watched it. The question is where you want to start."

**Databricks callout:** "What you just watched across every screen — the
dashboard, the document intelligence, the agent cascade, the client
communication drafts, and the chat — that's all one platform. One data layer. One
governance framework. Unity Catalog ensuring every answer is traceable,
auditable, and compliant."
