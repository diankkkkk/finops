I have comprehensive coverage across all five focus areas. Here is the brief.

---

# TECH & CLOUD SPEND ANALYTICS — Value-Framing Brief for FP&A Demo (Large Financial-Services Firm)

Purpose: give the FP&A demo a CFO/CIO-credible "value story" layer on top of raw spend. The through-line: **move the conversation from "how much are we spending" to "what is that spend buying, per unit, and how much of it grows the business."** Everything below is expressed as concrete taxonomies, ratios, and specific analytical cuts/visuals to add.

---

## 1. FinOps & Cloud Cost Management — Maturity + Unit Economics

**Maturity model (use as a demo "you are here" arc).** Orgs progress through five stages; the demo should visibly cover Levels 1–3 and gesture at 4:

| Level | Stage | Signature capability | KPI that proves it |
|---|---|---|---|
| 0 | Cost ignorance | Central bill only, no tags | Total spend, MoM trend |
| 1 | Visibility / **Showback** | Reliable tagging, per-team dashboards | Cost by team/product, **% untagged spend** |
| 2 | Allocation / **Chargeback** | Cost centers, rate cards, finance integration | Cost per product, budget vs actual, chargeback accuracy |
| 3 | Optimization / **Unit economics** | Cost mapped to business units + unit-cost models | **Cost per transaction/user**, cloud as % of revenue, waste % |
| 4 | Business-aligned / predictive | FinOps in product lifecycle, forecast + auto-rightsizing | Forecast accuracy, optimization ROI, marginal cost of scale |

**Showback vs chargeback (frame explicitly — CFOs care about the accountability mechanism):**
- **Showback** = non-billed attribution for awareness. Low friction, drives transparency, doesn't penalize. Right for early maturity.
- **Chargeback** = internal billing to cost centers via rate cards / internal invoices. Strong incentives + accountability, but operational overhead and disputes. Requires reliable tagging + stable rate model first.
- **Hybrid** is the realistic FSI answer: showback on shared services, chargeback on discretionary/sandbox consumption.

**Unit-economics formulas to bake into the semantic layer:**
- Cost per transaction = infra cost attributable to service ÷ # transactions
- Cost per active user (MAU/DAU/paying) = product cloud COGS ÷ users
- Cost per GB-month, cost per session, cost per API call
- Contribution margin % = (Revenue − variable cost) ÷ Revenue; include cloud COGS in the variable bucket
- **Rule for credibility:** put only *variable/directly-attributable* cost in per-unit metrics; allocate shared infra by driver (CPU-hours, GB-months, request counts) or hold as fixed overhead — never blend fixed + variable silently.

**Allocation methods** (dropdown/toggle in the demo): tag-based → resource-metric-based (CPU-hrs, GB-mo, requests) → apportioned shared cost (by headcount/revenue/utilization) → rate cards ($/vCPU-hr, $/GB-mo).

**AI/compute unit economics** (the modern, differentiated cut — GPU/inference FinOps):
- cost_per_token = GPU_$/hour ÷ (tokens/sec × 3600)
- cost_per_inference = cost_per_token × avg_tokens_per_request + CPU/network/ops share
- **Attribution for multi-tenant serving:** direct (GPU-seconds × price) is best; token-proportional split when per-request GPU time isn't measurable; add a **cold-start / warm-pool tax** to low-latency teams.
- Blended cost for spot/reserved mix; amortize idle warm-pool capacity into fixed cost.
- Worked example to show scale intuition: $3/GPU-hr, 200 tok/sec, 120 tok/request ≈ **$0.001 per query**.

---

## 2. "Run vs Grow vs Transform" IT Spend Taxonomy

**The taxonomy (Gartner), one-liners for the demo legend:**
- **Run** = keep-the-lights-on: operate, maintain, support existing services (in FSI: heavily regulatory, security, resilience, legacy).
- **Grow** = improve the business: efficiency, productivity, incremental capabilities, product enhancements.
- **Transform** = new business models / disruptive, strategic change (new platforms, large-scale digital + AI).

**Typical splits (present as benchmark bands, not laws):**
- Gartner rule-of-thumb baseline: **~70 / 20 / 10** (Run / Grow / Transform).
- FSI-specific "Run-the-Bank vs Change-the-Bank" (RTB/CTB): historically **~60–75% RTB / 25–40% CTB**; leading/modernized banks push toward **~50:50** (best performers mid-to-high 40s% CTB).
- **IT as % of revenue (banks, 2024): ~7–11%**; large universal banks at high end (e.g., JPMorgan ~$17B, ~10–11% of revenue), regional/community banks lower.
- **Innovation spend: traditional banks ~3–7% of revenue; digital challengers ~10–15%.**

**How CFOs actually use it (frame the demo's "so what"):**
1. Common language with CIO — translate technical projects into business-impact buckets for the board.
2. Portfolio targeting — set a target (e.g., protect X% Run, free Y% for Transform), create a **transformation-capital pool**, gate large Grow/Transform via business case.
3. Scenario modeling — "what if we shift 5–10% from Run→Grow over 3 years?" → impact on unit cost.
4. Cost transparency via TBM/chargeback mapped to R/G/T.
5. Risk trade-off — in FSI, high Run often = mandatory regulatory/resilience spend the CFO must *protect*; reclassify borderline "maintenance vs modernization" items with CIO input.
- **Caveat to voice in the demo:** don't optimize R/G/T ratios blindly — foundational cybersecurity/resilience can hide in "Run."

---

## 3. AI/ML "Generates New Business" vs "Keeps the Lights On"

This is the highest-value differentiator for the demo. Frame every AI/ML line item on two axes: **revenue-generating (Grow/Transform) vs KTLO (Run)** and **capitalizable vs opex.**

**Classification decision gates (put in a tooltip / classifier):**
1. Creates a new *priceable/monetizable* customer capability? → Growth
2. Business suffers materially without it? → KTLO
3. Primary measurable impact top-line vs bottom-line? → Growth vs KTLO
4. Replaces manual work driving incremental *sales* (not just cost avoidance)? → Growth
5. Primarily research/prototyping vs production engineering? → expense vs capitalize-candidate
- **Hybrids get an explicit split** (e.g., 60% revenue / 40% cost-avoidance) rather than a binary flag.

**Examples table (great demo content):**
| Category | Revenue-gen (Grow/Transform) | KTLO (Run) |
|---|---|---|
| Example | Paid personalization, ML dynamic pricing, recommendation engine ↑ARPU, new fraud product | Model retraining to hold quality, drift monitoring, infra scaling for reliability, bug fixes |

**ROI / business-value attribution frameworks:**
- **Growth ROI:** incremental revenue = lift × baseline volume × price → apply **incremental gross margin** (not gross revenue) → NPV / payback / IRR. Prove lift with A/B or holdouts; fall back to diff-in-diff / synthetic control / propensity matching. Pre-register metric + attribution window (7/30/90d) to avoid p-hacking.
- **KTLO ROI:** annualized savings = baseline run cost − post-project run cost, plus quantified risk reduction (P(outage)×impact, fraud loss avoided, SLA fines avoided). Report best-case AND conservative (≈50% of measured lift).

**Capitalization vs opex (CFO-grade guidance — flag "confirm with controller"):**
- Research / prototyping / experimentation → **expense (opex/R&D)**
- Application development / productionization (build APIs, integrate model into product, useful life >1yr, intent to complete) → **capitalize-candidate**
- Ongoing retraining, monitoring, tuning, bug fixes → **expense**
- Cloud SaaS / managed-service subscriptions → usually **opex**
- Data acquisition/training costs → usually expensed unless integral to a capitalizable build
- Rule of thumb: if >~30% of effort is production engineering delivering new >1yr functionality → capitalize a portion.
- **Operational requirement:** tag every cost (people hours, cloud, 3rd-party) by **project + phase (research/dev/production/maintenance)** — this is what makes cap-vs-opex and R/G/T real rather than guessed.

---

## 4. Vendor Rationalization, Consolidation, Showback/Chargeback, Spend States

**Anchor on the TBM (Technology Business Management) taxonomy** — cost pools → IT towers → business capabilities. This is the standard CFOs/CIOs use to translate GL/AP into business language.
- **Cost pool** = standardized spend category (Applications, Infrastructure, Network, Cloud, End-User Services, IT Mgmt).
- **IT tower** = operational org (Apps, Infra, Security, Networking, Workplace).
- **Business capability** = business function supported (Payments, Trading, Retail Banking, Wealth, Risk & Compliance, Onboarding).

**Spend-state definitions (three columns to add everywhere):**
- **Committed** = legally contracted / firm obligations (multi-year minimums apportioned to period).
- **Forecast** = committed + expected variable consumption + planned renewals/terminations.
- **Potential** = optimization/consolidation opportunity (savings pipeline).
- Track **Variance = Forecast − Committed** and Variance %.

**Vendor rationalization — consolidation-potential scoring model (0–100):**
- Vendor count per capability (30% weight — more vendors → higher potential)
- Spend concentration (20% — low concentration → higher potential)
- Technical overlap (25% — high overlap → higher potential)
- Business criticality (25% — lower criticality → higher potential)
- Thresholds: **>70 High, 40–70 Medium, <40 Low**. Recommendation field: Consolidate / Replace / Renegotiate / Keep. Attach estimated migration cost, annual savings, **payback (months)**.
- Decision criteria: strategic/architecture fit, TCO, single-vendor risk, contract flexibility/termination cost, integration effort, business dependency.

---

## 5. Specific KPIs + Visual Cuts to Add to the Demo

**KPI cards (top row):**
- Total tech spend (Opex / Capex / Total), YTD + YoY arrow
- **Cloud/tech spend as % of revenue** (and vs 7–11% FSI band)
- **% Innovation spend** (Grow+Transform ÷ total) vs 3–7% (or 10–15% challenger) benchmark
- **Run/Grow/Transform %** split vs 70/20/10 target band
- **Cost per transaction** and **Cost per AUM** (current + trend)
- % untagged / % unallocated spend (data-quality/maturity signal)
- Forecast accuracy (forecast vs actual % error); Waste %

**FSI unit-economics cuts** (the credibility layer): cost per trade, cost per transfer, cost per active customer, cost per FTE, cost per $ AUM, cost per API call, cost per inference/query (AI).

**Signature visuals (map each to a purpose):**
- **KPI card row** — headline efficiency + investment posture.
- **100% stacked bar over time** — Run/Grow/Transform mix trend (is Transform growing?).
- **Treemap / sunburst** — Business Capability → Application → Vendor drilldown (where money goes).
- **Sankey / alluvial** — spend flow: Budget category → Capability → Vendor (or GL → R/G/T → Capability).
- **Waterfall** — variance to plan / budget with major drivers; also Committed → Forecast bridge.
- **Scatter/bubble** — Capability vs cost-per-unit (cost per AUM / per customer), bubble = spend → prioritization quadrant.
- **Heatmap/matrix** — cost intensity by Business Unit × Capability.
- **Line + forecast band** — rolling-12-mo cost per transaction / per AUM with projected range (ties to `ai_forecast()` in the pipeline).
- **Contract-cliff view** — vendors/contracts expiring in next 12/24 months (drives rationalization action).
- **Top-10 vendors table** — by forecast spend, % of total, committed vs forecast, consolidation score, contract end.
- **Consolidation opportunity pipeline** — estimated annual savings vs migration cost vs payback.
- **AI-value quadrant** — revenue-generating vs KTLO on one axis, capitalized vs opex on the other, bubble = spend (directly answers focus area #3).

**Governance/trust affordances to show (these earn CFO confidence):**
- Allocation methodology visible on hover/info panel.
- Capex-inclusion toggle (with amortization note).
- Estimated vs actual tagging on partial/forecast periods.
- Scenario simulator: "reallocate 10% Run → Innovation" → recompute cost-per-transaction and R/G/T mix.
- Single-source-of-truth reconciliation (GL + project system + ops systems) note.

**Common pitfalls to design around (call out in demo narration):** counting gross revenue instead of incremental margin; blending fixed + variable in unit metrics; cost-per-transaction falling only because volume rose (contextualize with capacity/mix); charging teams without reliable tags; over-complex chargeback formulas causing disputes; penalizing innovation/exploratory workloads via chargeback (carve them out).

---

## Sources / grounding
Gartner (Run/Grow/Transform, IT operating model, 70/20/10, cybersecurity caveat); TBM Council taxonomy v4 (cost pools/towers/capabilities); Arthur D. Little (RTB/CTB shift toward 50:50); vendor/industry IT-spend benchmarks (7–11% of revenue, JPMorgan ~$17B 2024); Deloitte/Fast Company + Foundernest innovation-spend benchmarks (3–7% / 10–15%); FinOps Foundation-style maturity + showback/chargeback framing; standard GAAP/IFRS software-cap guidance (research=expense, dev=capitalize, maintenance=expense) — treat capitalization specifics as directional, confirm with controller.

**Note:** No files were written. This brief is the deliverable — feed the taxonomies (Sections 1–4) into the semantic layer/Genie context and the KPI + visual list (Section 5) into the dashboard/app views. The AI-value quadrant, R/G/T stacked-bar trend, consolidation pipeline, and Committed→Forecast waterfall are the four highest-differentiation additions for wow-factor.