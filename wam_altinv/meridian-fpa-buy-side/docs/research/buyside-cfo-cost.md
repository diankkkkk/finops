I have sufficient research across all five areas. Compiling the brief.

---

# Cost Management & Unit Economics — Brief for a Buy-Side CFO ($180B AUM Active Manager)

*Context: active manager facing fee compression and structural outflows to passive. Sources: Strategy&/PwC Asset Management Study 2024, Casey Quirk/Deloitte YE2024, Morningstar 2024 US Fund Fee Study, McKinsey North American Asset Management 2024, Barclays CIO Survey 2024, IANS 2024, ASC 350-40. All figures 2024 unless noted.*

---

## 0. The one-slide macro backdrop (why this matters now)

- **Revenue is flat, costs and complexity are up.** McKinsey pegs a **~2 ppt decline in pretax operating margin** into 2023/24 for North American managers. Revenue growth has been almost entirely market-beta-driven, not organic flows.
- **Active fee compression is structural, not cyclical.** Asset-weighted expense ratio for active US equity funds is **~0.60%**, vs. passive equity at **~0.08–0.11%** — an order-of-magnitude gap that keeps pulling blended fee realization down as mix shifts to passive.
- **Consequence for a $180B active house:** revenue per AUM (fee realization) is declining faster than you can cut cost, so the burden falls on the **expense ratio (OpEx/AUM in bps)** and on **operating leverage**. This is the number the board will fixate on.

---

## 1. The expense ratio: OpEx as % of AUM (bps)

### Benchmarks
- **Industry-average OpEx/AUM ≈ 30 bps (2024, Strategy&/PwC).** This is the single most-cited efficiency benchmark for the buy side.
- **Cost-to-income ratio (CIR) ≈ 66% industry average** — i.e., two-thirds of revenue consumed by operating cost. Best-in-class run materially below.
- **Operating margin:** median listed manager **~31%**; scale players / large diversified managers (AUM concentration >$200B) **>37%**; midsize active managers typically land in the **~20–35%** band depending on flows, fee level, and performance-fee mix.
- For a $180B active manager with **no large alternatives franchise**, expect CIR in the **high-50s to high-60s (%)** and margin near/below the **25–35%** band.

### What drives the expense ratio (typical cost stack, as % of *revenue*)
| Cost bucket | Typical % of revenue | Notes |
|---|---|---|
| **Compensation & benefits** | **45–55%** | Dominant lever; PMs, analysts, distribution, incentive/deferred comp. The comp ratio is *the* number to defend. |
| **Distribution / marketing / client acquisition** | 8–15% | Treated as AUM-acquisition cost; multi-year payback. |
| **Technology** (run + change, cloud, data, compliance tooling) | 3–8% of revenue (~6–9% of OpEx) | Fastest-growing cost line. |
| **Occupancy & facilities** | 1–4% | Semi-fixed; hybrid/sublease optimization lever. |
| **G&A** (finance, HR, legal, non-tech compliance) | 6–12% | |
| **Other** (third-party research/MiFID, outsourced admin, one-offs) | 0–5% | |

### How a CFO decomposes and defends it to the board
- **Decompose two ways simultaneously:** (a) OpEx/AUM in **bps** (efficiency vs. peers), and (b) each cost line as **% of revenue** (margin bridge). Present a **3-year trend**, not a point estimate.
- **Defend comp with productivity ratios, not absolute dollars:** revenue per producer, **AUM per employee/per PM**, comp as % of *producer revenue*, incremental revenue per $1 of comp, attrition by cohort, and a scenario for losing top-10% producers. The argument: comp is the revenue engine and variable comp self-corrects when revenue falls (clawbacks, deferral, comp-committee oversight).
- **Defend distribution as investment:** CAC by channel, client LTV, **payback period (acceptable ~24–36 months)**, meetings→mandates conversion.
- **Defend tech by splitting run vs change** (see §4) and showing 3-yr TCO / break-even.
- **Frame the ask around operating leverage:** show what happens to margin if flows accelerate (comp fixed → margin expands) vs. flat vs. downside (lose producers).

---

## 2. Run-the-business vs grow-the-business (KTLO vs change-the-business)

- The framing splits spend into **"run/keep-the-lights-on" (maintain current capability)** vs **"change/grow-the-business" (new capability, new revenue)**.
- **Typical IT/spend split guidance:**
  - **Mature / steady-state programs:** ~**60–75% run / 25–40% change** (often quoted as the classic ~70/30 rule).
  - **Growth-stage or major transformation:** ~**35–60% run / 40–65% change**.
- **Steady-state activity split (illustrative, tech budget):** development & new features 25–35%; data engineering/platform 10–20%; production ops/MLOps/infra 35–45%; governance/compliance/security 5–10%; experimentation/research 5–10%.
- **CFO use:** the run/change ratio is a board narrative for "we are not just feeding the machine." A high and *rising* change share signals reinvestment; a run share creeping up signals technical debt and margin drag. Track the ratio over time and tie change-spend to specific revenue/efficiency outcomes.

---

## 3. Cost-to-serve & contribution margin by fund / strategy / asset class

### Definitions
- **Cost-to-serve** = direct fund costs + allocated share of indirect/support costs, expressed per-fund and **per $1m AUM (bps)**.
- **Contribution margin (fund level)** = fund revenue (mgmt fee + performance fee) − cost-to-serve, *before* corporate overhead. Report in **$, %, and bps of AUM**.

### Cost buckets
- **Direct/variable (assign straight to fund):** custody & fund admin, transfer agency, sub-advisor fees, trading commissions/exchange fees, per-fund distribution/12b-1, performance fees.
- **Indirect/shared (pooled, then allocated):** ops/middle office, PM & research support, legal/compliance/risk, distribution/marketing, core technology, finance/HR/exec.

### Allocation methodology (cost-causation principle — pick the driver that explains the cost)
| Cost pool | Best allocation driver |
|---|---|
| Custody / fund admin | AUM or number of holdings |
| Trading / settlement | **Trade / order count** (not AUM) |
| PM & research | PM/analyst **time tracking** or strategy AUM |
| Distribution | Fee revenue or number of investors/flows |
| Core technology/infra | Blend: AUM + number of accounts + **complexity factor** |

- **Two-tier approach:** start simple (allocate by **AUM or fees**) to get a defensible baseline, then move the **largest pools to Activity-Based Costing (ABC) / Time-Driven ABC** for accuracy.
- **Key insight — allocation choice changes the answer.** Trading-intensive and alternatives/private strategies get *subsidized* under pure-AUM allocation because their real activity/complexity cost is higher. Worked example: an equity fund can show ~53% margin / ~40 bps while a core FI fund shows ~24% / ~11 bps under the same AUM-based indirect allocation — the FI fund is near break-even once activity is properly loaded.

### What to report
Contribution margin ($/%/**bps of AUM**) by fund, strategy, and asset class; **cost-to-serve per $1m AUM**; **break-even AUM** (AUM needed at current fee to cover cost — critical under fee compression); margin per investor/account; revenue→direct→allocated-indirect→contribution **waterfall**; sensitivity to fee compression and net flows. Reconcile allocated total back to the GL monthly; refresh drivers quarterly.

---

## 4. Technology & cloud spend, and separating AI/revenue-generating from maintenance

### Benchmarks (2024)
- **IT/tech spend for asset & wealth managers: ~4–6% of revenue.**
- **Tech as share of OpEx: ~6–9%** (derived: 4–6% of revenue ÷ ~66% CIR). Technology was the **fastest-growing cost line** in 2024.
- **Cloud = ~20–30% of IT spend** (Barclays CIO Survey: ~27% to public cloud in 2024).
- **Security = ~13% of IT budget** (IANS 2024).
- Dispersion is wide: scale/global managers run *lower* IT-as-%-revenue (economies of scale); quant/alternative and digital-native firms run materially higher and skew budget toward cloud compute/AI.

### Distinguishing AI / revenue-generating investment from KTLO maintenance
Use both an **operational lens (change vs run)** and an **accounting lens (capitalize vs expense, ASC 350-40)**:

- **"Change / grow" and potentially capitalizable (internal-use software, application-development stage):** building production AI features, inference pipelines, new platform components, qualifying cloud *implementation* costs, directly attributable payroll/contractor dev cost. Amortize typically **3–5 years** straight-line.
- **"Run / KTLO" and expensed (OpEx):** production inference compute, model monitoring, routine retraining that adds no functionality, MLOps, security, incident fixes, and **recurring cloud/SaaS subscription & hosting fees**.
- **Expense immediately regardless (preliminary-project/research stage):** POCs, prototyping, algorithm R&D, data exploration, training experiments. Be conservative capitalizing GPU/training compute and data — auditors demand reproducible, objective cost-to-asset allocation.

### How to operationalize the split (so the CFO can *report* it credibly)
- **Project-code taxonomy + tags:** research/prototype | capital-development | run/ops | cloud-implementation vs hosting — applied to tickets, commits, invoices, timesheets, and **cloud resource tags**.
- **Time tracking** for engineers/data scientists by tag; **cloud cost allocation** via mandatory tags mapping compute to project codes; **split vendor invoices** between capital and maintenance lines.
- **Milestone/sign-off gate** (sponsor + finance) to move a project into the capitalization window at POC→production transition.
- **Board reporting cut:** show tech spend as **run vs change**, and within change, **AI/revenue-generating vs efficiency**, each tied to a business outcome (revenue enabled, FTEs redeployed, risk avoided).

---

## 5. Budget-vs-actual variance, reforecasting cadence, and board reporting norms

### Variance thresholds (set BOTH % and absolute $/bps)
- **Illustrative RAG bands:** Green ≤ ±5%; Amber ±5–10%; Red > ±10% — paired with an absolute floor (e.g., >$1M) so trivial % swings on small lines don't escalate.
- **Widen bands for volatile lines** (performance fees, trading/markets revenue); **tighten to ±2–3%** for stable lines (comp base, rent, occupancy).
- **Ratio/margin metrics in bps:** e.g., CIR / operating margin — Green ±10–25 bps, Amber 25–75, Red >75.
- **Materiality:** management materiality is *finer* than audit materiality. Rule of thumb: material if variance >5% of budget **and** >$X. Document thresholds in FP&A policy; align with audit and risk.

### Reforecasting cadence
- **Rolling forecast horizon:** minimum **12 months**, preferred **18–24 months** for capital/product-cycle planning.
- **Monthly:** actuals refresh + top-line/AUM/flows "flash" + driver-assumption update + management pack; red variances trigger remediation.
- **Quarterly comprehensive reforecast:** full P&L, balance sheet, liquidity, and key metrics; CFO-led with business/risk/treasury heads; **finalize 2–3 weeks before the board packet** so board materials reflect the new outlook.
- **Ad hoc reforecast triggers:** market shock (rate/equity drawdown that moves AUM and fee run-rate), large mandate win/loss, regulatory change, M&A.
- Rolling forecast **complements** (doesn't replace) the annual budget; it drives the mid-year reforecast.

### Variance & remediation process
- Standard pack: **prior forecast vs actual vs budget**, variance $ and %, **top 5 drivers**, named owner, action plan, expected impact.
- Root-cause taxonomy: **controllable vs non-controllable; one-off vs structural; timing vs flow** (critical for asset managers — market-driven AUM variance is non-controllable and should be flagged separately from cost overruns).
- Escalation: any Red → owner submits remediation plan within ~5 business days, CFO/CEO notified; remediation log with owners/dates/status.

### Board reporting norms
- **Cadence:** quarterly comprehensive board pack; monthly/bi-monthly for finance/audit committee.
- **Format:** tight 6–10 page main pack + appendices; distribute **3–5 business days ahead**; forward-looking and decision-oriented.
- **Contents:** 1-page exec summary (P&L, AUM/flows, margin, CIR, 5 priority items); KPI dashboard; **variance summary with root causes and actions**; margin/waterfall bridge; scenario analysis (base/upside/downside on markets and flows); explicit asks/decisions; appendix reconciled to statutory accounts with assumptions log.
- **Asset-manager-specific KPIs to surface:** net flows and organic growth rate, blended fee realization (bps), **OpEx/AUM (bps)**, CIR, operating margin, AUM per employee, comp ratio, run-vs-change tech split, contribution margin by strategy, and break-even AUM.

---

## Quick-reference benchmark table

| Metric | Benchmark (2024) | Source |
|---|---|---|
| OpEx / AUM | **~30 bps** industry avg | Strategy&/PwC |
| Cost-to-income ratio | **~66%** avg; best-in-class lower | Strategy&/PwC |
| Operating margin | median **~31%**; scale **>37%**; midsize active **20–35%** | Casey Quirk/Deloitte |
| Active US equity fee (asset-wtd) | **~0.60%** vs passive ~0.08–0.11% | Morningstar |
| Comp / revenue | **45–55%** | industry practice |
| Distribution / revenue | 8–15% | industry practice |
| Tech / revenue | **4–6%**; ~6–9% of OpEx | ITBudget / Strategy& |
| Cloud / IT spend | **~20–30%** (~27% public cloud) | Barclays CIO 2024 |
| Security / IT budget | ~13% | IANS 2024 |
| Run vs change (steady state) | ~60–75% run / 25–40% change | industry practice |
| Internal-use software amortization | 3–5 years | ASC 350-40 practice |
| Pretax margin trend | ~-2 ppt into 2023/24 | McKinsey |

---

### Research note
All five focus areas were covered via web search. Two searches timed out / were rate-limited during the run and were re-executed successfully. Figures are drawn from the sources named inline; the tech-as-%-of-OpEx figure is a derived estimate (IT/revenue ÷ CIR), flagged as such above.