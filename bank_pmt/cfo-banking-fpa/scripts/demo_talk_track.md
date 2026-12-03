# Modern FP&A for Banking — 10-Minute Demo Talk Track

**Speaker:** Naeem Rehman, Solutions Architect, Databricks
**Audience:** Bank CFO, Head of FP&A, Treasury, Credit Risk leadership
**Demo URL:** https://fpa-bank-demo-3036928383961086.aws.databricksapps.com
**Format:** 1 min setup → 1.5 min problem → 6 min live demo (3 modules) → 1.5 min close
**Total:** ~10 minutes

---

## Section 1 — Hook & Problem Framing (1.5 min)

> "Before I open the app, let me ground us in the problem this is solving — because if I just show you screens, you'll see another FP&A tool. What I want you to see is a different operating model for the finance function.
>
> A credit-card P&L is one of the most analytically demanding businesses in financial services. Balances move daily with purchase behavior. Losses are a function of borrower behavior 12 to 24 months after origination. Revenue depends on prime, deposit beta, FTP, and rewards mix all moving at different cadences.
>
> The forecast that powers this P&L depends on roughly **40 to 60 individual assumptions** — owned by **5 to 8 different teams**, updated on different cadences, assembled manually in a spreadsheet. There is no single system of record. There is no governed change-management workflow. And when the quarter closes and actuals miss the plan, no one can reconstruct **which assumption was wrong, who set it, or when it changed**.
>
> Three pain points specifically:
>
> **One — performance visibility lags 10 to 15 days post-month-end.** A spike in early delinquencies is detectable in daily payment behavior — but invisible until the month-end roll rate report.
>
> **Two — variance analysis is static.** When the report finally arrives, the analyst spends days manually reconciling actuals to assumptions. Most of FP&A's time goes to assembly, not insight.
>
> **Three — insight doesn't drive action.** A vintage tracking 30 bps above the modeled NCO assumption — that signal exists in the daily data. Today, by the time it routes through Risk, gets reviewed by Credit Policy, and lands as a tightening in originations, it's **4 to 10 weeks** later. The vintage compounds the loss exposure the entire time.
>
> What I'm going to show you is a different operating model: **continuous, governed, AI-augmented**. Built on the Lakehouse — meaning the forecast lives where the transaction data lives. No exports. No reconciliation. Every assumption versioned, every change auditable, every variance explained in plain language."

*(Click to open the app on the Assumption Workspace tab.)*

---

## Section 2 — Module 1: The Assumption Workspace (3 min)

> "This is the assumption workspace. It's the central planning hub. Every assumption that drives the credit card P&L lives here, organized into five categories — Macro, Treasury, Portfolio, Marketing, and Loss."

*(Click through the category toggle: Macro → Treasury → Portfolio → Marketing → Loss.)*

> "Each one tells you who owns it. Macro assumptions come from the Economist team — Unemployment, GDP, DPI, House Price Index, CPI. Treasury owns the rate environment — Fed path, Cost of Funds, deposit beta, funding mix, FTP. Portfolio is Product Finance — attrition, utilization, new accounts, activation rate, interchange. Marketing owns acquisition — channel mix, CPA, activation by channel. Risk owns the loss assumptions — PD, LGD, roll rates, recoveries.
>
> Already in this view, you've solved Problem 1 from the executive narrative — *single version of truth*. There is no second spreadsheet. Everyone — Treasury, Risk, Marketing, Finance — is reading from the same governed table in Unity Catalog."

*(Hover one of the assumption cards.)*

> "On every card I see who submitted it, when, the rationale, the lock state, and a comparison column showing **Plan, Forecast, and Current**. This is what was missing before — when an executive asks 'why has the forecast changed since the plan?', the answer is on the card itself, with a one-line WHY explaining the variance.
>
> Now watch what happens when I change an assumption."

*(Click on the Macro category. Find the Unemployment Rate card. Drag the slider up by ~50 bps.)*

> "I'm moving the unemployment assumption from 4.1% to roughly 4.6 — about 50 basis points higher. Watch the **Forecast Outputs panel** on the left.
>
> *(KPIs in the panel update in real-time: Net Income drops, Losses/NCO rise, Provision rises. NIM% softens.)*
>
> That's the entire P&L recomposing in real time. Net Income tightens. Charge-offs lift. Provision steps up because the macro overlay is feeding the loss model. NIM compresses because the funding curve responds. **No spreadsheet recalc. No emailing assumption files between teams. No reconciliation.**
>
> This is what you couldn't do before — when the Fed surprises the market in March, you don't have to wait for Treasury to email new FTP curves and Risk to email a new loss table. The model is wired. You move the assumption; you see the impact; you decide."

*(Point at the approval pipeline bar above.)*

> "And every change is governed. The approval bar shows the workflow — Macro signs off, then Balance, then Treasury, then Loss, then CFO, and the cycle locks for the close. Every transition is timestamped and audited. Below the workflow you see the assumption discussion thread — when Risk pushes back on the Economist's macro overlay, the conversation lives next to the assumption it's about, not in email.
>
> One more thing — the AI-driven recommended action. *(Point at the brass-colored callout on a card.)* Below the variance, the system is suggesting the action: 'Tighten origination criteria for sub-680 segment given the +30 bps NCO drift.' That's the variance-to-action loop closing in seconds, not weeks."

---

## Section 3 — Module 2: Performance vs Forecast (2.5 min)

*(Click the Performance tab.)*

> "Now switch to the Performance view. This is what the desk sees on a Monday morning at 8 AM."

*(Pause on the KPI tile strip — Net Income, NIM%, NCO%, New Account Spend.)*

> "Top of page — four KPIs against plan and rolling forecast. Already, before I scroll, I know whether the month is on track.
>
> Below that I have two views toggled — **Full P&L** and **vs Key Assumptions**. Let me start with the Full P&L."

### Step 3a — The Full P&L (the *what*)

*(Click Full P&L.)*

> "This is the credit-card P&L the way a CFO would draft it. Revenue at the top — Interest Income, Interchange, Fee Income. Then Contra-Revenue — Rewards & Loyalty, Interest Expense / Cost of Funds. Net Revenue subtotal. Then Operating Expenses — Marketing & Acquisition, Operations, Fraud. Then Risk Provision — Net Charge-Offs, Loan Loss Provision. Net Income at the bottom.
>
> But the columns are what matter. **Plan** — held fixed, set once a year at the start of the cycle. **Forecast** — refreshed monthly. **Actual** — refreshed daily. **Variance** — color-coded. And on the right, **AI insight focused on WHY, not what.**
>
> *(Point at the Interchange Fees row — note the chevron icon on hover.)*
>
> The P&L tells me where the variance is — yield is off, interchange is off — but it doesn't tell me what's *driving* it. Do I have fewer new accounts? Is there a mix shift? Is spend per active down?
>
> **Watch this — every line item here is interactive.** *(Hover the Interchange Fees row; the chevron lights up.)* Instead of switching tabs, scrolling through twenty-four assumptions, and remembering which ones drive interchange — I just click."

### Step 3b — Click-to-investigate → vs Key Assumptions, filtered

*(Click the Interchange Fees row in the P&L.)*

> "One click. The view switches to the assumption bridge — and look at the chip at the top: **'Drivers of: Interchange Fees.'** The system already knows that interchange is a function of interchange rate, spend per active, activation rate, new account volume, and total acquisition. It filtered the bridge to *exactly those five rows*. The other nineteen assumptions are hidden — because for *this* question, they're noise.
>
> This is the moment that matters. Last week, the FP&A analyst would have opened the variance report, then opened the assumption workbook, then ctrl-F'd through forty rows trying to remember which inputs feed interchange. **Now: click → filter → answer. That's the operating-model shift in one gesture.**
>
> Every row I'm looking at is here because the system knows it drives the line I clicked. Same six-month sparkline. Same dashed locked-plan line. Same WHY and recommended action.
>
> **What was locked. What is performance. Where's the delta. How has it tracked against the locked plan over the last six months. What does it cost us in net income. And what's the AI-recommended action.**"

*(Point at the **Trend (last 6 mo)** column — there's a sparkline on every row.)*

> "Before I read the table, look at the column on the right — **Trend, last six months**. Every assumption has a sparkline.
>
> The dashed line is the **locked plan** — what was approved at the start of the cycle. The solid line is the **monthly actual**. So the question this answers in one glance — *'is this assumption tracking above or below the locked plan, and which way is it moving?'* That's the question every CFO and FP&A leader asks first when they look at a variance: not just *'is it off today?'* but *'has it been off for a month or six?'*"

*(Point at the table — focus on three rows: Interchange rate, New accounts, Spend per active.)*

> "Three rows tell the entire story.
>
> **Interchange rate.** Locked at 3.21% of spend. The sparkline shows actual drifting just below the dashed line for the last six months — basically flat to plan. Today's actual is 3.18%. Down 0.93% to plan, $2.1M NI impact. The WHY: *'Premium travel mix slightly lower; merchant category mix shifted toward grocery.'* This isn't the problem.
>
> **New accounts.** Locked at 118,000. Sparkline is climbing — six months above the dashed line. Today's actual is 124,600. **Up 5.6%, +$2.8M tailwind.** Acquisition is *better* than plan, and *consistently* better. So new account volume isn't the problem either.
>
> **Spend per active.** Locked at $2,847. Sparkline is below the dashed line and *trending down* over the last three months. Today's actual is $2,710. **Down 4.8%, NI impact negative $18.5 million.** *'Discretionary spend pulled forward in October promos; BNPL leakage in youth segment.'*
>
> So in 30 seconds, with three sparklines, I've decomposed the interchange variance from the P&L. **It isn't a pricing issue. It isn't an acquisition issue. It's a behavioral spend-per-active issue that's been deteriorating for three months, concentrated in the holiday cohort.** The trend column tells me when it started to slip — which is the question the FP&A team asks next: *'how long has this been happening, and is it getting worse?'*
>
> The recommended action is right next to it — *'Reweight Q4 marketing spend to retention; defer the January acquisition wave by 2 weeks.'* Insight to action, not in 4 weeks, in real time."

*(Click the "Clear" button on the chip, then click "Loss" on the category toggle — or click "Back to P&L" and click the Net Charge-Offs row instead.)*

> "And if my next question is about the provision line — why is net charge-offs above plan? — I clear the filter and pick the Loss category. Or, even faster, I go back to the P&L, click the Net Charge-Offs row, and the bridge filters to PD, LGD, roll rates, recoveries, unemployment, GDP — exactly the inputs that drive that line. Same six-month sparkline pattern. **PD up 7% and the trend is *climbing*. Roll rates up 5%, *climbing*. Recoveries down 5%, *softening*.** Three signals all moving the same direction over six months says: this isn't a one-month blip, it's a vintage signal — exactly what risk leadership needs to act on credit policy now, not at the next quarterly review.
>
> *(Click "Clear" to drop the chip, then point at the "All" toggle option.)*
>
> And if I want the full picture — 'All' shows every assumption grouped by category in one screen — twenty-four assumptions, five categories, every variance with its six-month trend, WHY, and AI-recommended action. **The full story of what's happening within the book — locked plan vs actual performance, month by month, all the way back to the underlying input that's driving net income up or down.**"

### Step 3c — Period toggle on the P&L

*(Switch back to Full P&L. Toggle between "Month (MTD)" and "Annual (12×)".)*

> "Last thing on this view — the period toggle. Monthly is intramonth; annualized shows the full-year impact at this run rate. **Plan stays fixed in both views** — that's the whole point of plan; it doesn't move. Actual and Forecast scale; Plan is the anchor."

---

## Section 4 — Module 3: Channel Performance (1.5 min)

*(Click the Channels tab.)*

> "Last module — channel acquisition. This is where Marketing lives. Five channels — Digital, Direct Mail, Paid Media, Affiliate, Branch. Funnel goes Applications → Booked → Active → New Account Spend. CPA per channel against plan. And blended CPA at the bottom.
>
> *(Point at the CPA panel.)*
>
> Direct Mail CPA is running $158 against a plan of $135. That's a 17% over-spend — and the AI alert at the right is calling it out as a *Critical* tier alert with a recommended action: 'Pause the Q4 cold-list waves; redirect spend to digital pre-approved.'
>
> What you don't see in this view but is happening underneath — every one of these channel numbers is updating from streaming Lakeflow pipelines. Direct mail booking happens overnight; the dashboard refreshes by 6 AM. Digital books in real time. **This is not a monthly report. It's a continuous performance feed that powers FP&A's daily forecast.**"

*(Optional: hover over the per-channel "Spend per active" and "Activation rate" columns.)*

> "And per Round 1 feedback — we surface spend-per-active and activation rate **per channel** so the marketing team can see which channel is buying activated customers vs which channel is buying applications that never activate."

---

## Section 5 — Close: Why Databricks (1.5 min)

*(Return to the index/landing tab or close the app.)*

> "Three things to close on.
>
> **One — this only works because the data, the model, and the app live in one place.** Anaplan, Oracle, Workday — every other FP&A tool is a *workflow tool* sitting on top of a separate data store. They require exporting data into a proprietary environment, which adds latency and breaks the governance chain. What you saw runs **directly on the source transaction data** in the Lakehouse. The credit card processor feed lands in bronze, gets conformed to silver via Lakeflow, and the gold tables you saw on screen are the same tables Risk runs the loss model against, the same tables Treasury runs the FTP curve against, and the same tables Genie answers natural-language questions on top of. **One source of truth, fully governed by Unity Catalog.**
>
> **Two — the audit trail is automatic.** Every assumption change, every lock, every approval is a row in a Delta table. When the regulator asks why the forecast moved between Q3 close and the Q4 reforecast, the answer is a SQL query, not a six-week reconstruction project.
>
> **Three — the AI narrative is native.** The WHY column you saw in the Performance view, the recommended action on every assumption card, the channel alerts — those are not bolt-on integrations. They're LLM calls running directly against the same governed schema. No data movement. No prompt-injection risk. No separate AI environment to license.
>
> The legacy FP&A vendors are workflow-first. **Databricks is data-first.** That's the structural difference, and that's why this operating model — continuous, governed, AI-augmented — is only possible on the Lakehouse.
>
> I'd love to talk through how we make this real for your portfolio. Where would you like to go from here — your card P&L, deposit modeling, or the broader FP&A stack?"

---

## Demo flow timing checkpoint

| Section | Cum. time | Key moment |
|---|---|---|
| Hook + problem | 1:30 | "4 to 10 weeks signal-to-action" |
| Module 1 (Assumptions) | 4:30 | **Slider moves the P&L in real time** |
| Module 2 (Performance — Full P&L) | 5:30 | "P&L tells me *where* the variance is, not *why*" |
| Module 2 (Click-to-drill → vs Key Assumptions filtered) | 7:00 | **Click the Interchange row → bridge filters to its 5 driver assumptions automatically.** Decompose the variance in 30 sec — six-month sparkline answers "above or below plan, and for how long?" ($18.5M spend-per-active, trending down 3 months) |
| Module 3 (Channels) | 8:30 | Critical AI alert with recommended action |
| Close | 10:00 | "Workflow-first vs Data-first" |

## Backup pockets (if you have extra time)

- **Approval workflow audit trail** — open the interaction log endpoint or the `app_interaction_log` Delta table; show that every assumption create/lock/unlock is a row with timestamps and the actor.
- **Unity Catalog data lineage** — open the catalog explorer and show the bronze → silver → gold lineage from card processor feed to assumption_register.
- **Genie query** — natural language: "Show me the 5 assumptions with the largest negative NI impact this quarter" — read off the demo-side simulated genie answer.
- **Customer integration story** — "your TSYS feed lands in bronze, your Treasury system pushes FTP curves to silver, Salesforce/Adobe lands channel data to bronze — the gold tables I showed are the only tables FP&A queries."

## Words to NEVER say in the demo

- "Synthetic data" / "fake data" / "demo data" — call it "the credit-card P&L" instead. The audience knows it's a demo; the language matters.
- "Dashboard" — this is an *operating tool*, not a dashboard. Dashboards are read-only; this is read+edit+govern+lock.
- "Replace your <vendor>" — the message is *operating-model shift*, not vendor swap. They'll ask the vendor question. Answer with: "We work alongside Anaplan/Oracle/Workday today — what we replace is the spreadsheet that sits between them and Finance."

## Customer-specific tweaks

- **For a top-25 issuer**: lead with the Vintage / NCO drift moment — that's where their loss line is most painful.
- **For a regional bank**: lead with the deposit beta moment — they all got burned in 2022-2024 on rate-volatility forecasts.
- **For a payments-first issuer (Cap One, Discover)**: lead with the Channel Performance module — their CPA / activation efficiency is a board-level metric.
- **For a bank already on Anaplan**: the close is the killer — make sure you land "workflow-first vs data-first" cleanly.
