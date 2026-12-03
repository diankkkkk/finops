"""Render each demo document as a FULL document page (the clean style approved in
the harness), with the SPECIFIC confidential numbers and names redacted INLINE —
client/target names, people, dollar figures, multiples, percentages, dates — plus
a chart whose bars stay while its value labels are redacted. One page per doc,
sized to its content.

Content now flows across as many uniform US-Letter-proportioned pages as it
needs, so the in-app Anonymize viewer pages through the WHOLE document (Prev /
Next, "Page N of M") instead of showing a single cropped sample.

Outputs:
  1. PNG page renders → {VOL}/previews/<id>_before_<VER>_p{N}.png, one image per
     page (versioned filename so the browser can never serve a stale image).
  2. Per-doc inline redaction boxes (each tagged with its page) + per-doc page
     count → app/server/db/queries/demoBoxes.ts.
  3. Downloadable PDFs → data_generation/demo_docs/<id>.pdf.

Run:
  DATABRICKS_TOKEN= DATABRICKS_CONFIG_PROFILE=fe-vm-knowledge python3 \
    data_generation/generate_engagement_pages.py
"""
import io
import json
import os
import re

from PIL import Image, ImageDraw, ImageFont

CATALOG = "proserv"
SCHEMA = "knowledge_intelligence_hub"
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data"
VER = "v6"
TS_OUT = os.path.join(os.path.dirname(__file__), "..", "app", "server", "db", "queries", "demoBoxes.ts")

W = 1000
NAVY = (12, 32, 51)
INK = (28, 40, 54)
MUTED = (110, 124, 138)
LINE = (214, 223, 232)
AMBER = (192, 96, 44)
BARCOL = (60, 105, 151)
PAPER = (255, 255, 255)

# Generic confidential-value patterns (money, multiples, percentages, dates, big
# numbers) — these are the "specific numbers" that get redacted inline.
FIN_RE = re.compile(
    r"(?:\$|€|£)\s?\d[\d,]*(?:\.\d+)?\s?(?:M|B|K|bn|m)?"   # money
    r"|\b\d+(?:\.\d+)?x\b"                                   # multiples (7.7x)
    r"|\b\d+(?:\.\d+)?\s?%"                                  # percentages
    r"|\b\d{1,2}\s+[A-Z][a-z]+\s+20\d{2}\b"                  # dates
    r"|\b\d{1,3}(?:,\d{3})+\b"                               # 3,200
)


def font(size, bold=False):
    paths = (["/System/Library/Fonts/Supplemental/Arial Bold.ttf", "/System/Library/Fonts/Helvetica.ttc"]
             if bold else
             ["/System/Library/Fonts/Supplemental/Arial.ttf", "/System/Library/Fonts/Helvetica.ttc",
              "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"])
    for p in paths:
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            continue
    return ImageFont.load_default()


def wrap(draw, text, fnt, max_w):
    out, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if draw.textlength(t, font=fnt) <= max_w:
            cur = t
        else:
            out.append(cur); cur = w
    if cur:
        out.append(cur)
    return out or [""]


DOCS = [
    dict(id="AST-FALCON-CDD", title="Commercial Due Diligence", tag="RESTRICTED · TIER 3",
         client="Halcyon Foods Group", people=["Marcus Feldman", "Elena Rodriguez"],
         orgs=["Cedar Beverage Co.", "MetroMart", "FreshLine Grocers", "Summit Provisions", "Riverside Bottling"],
         paras=[
             ("h", "1. Executive summary"),
             ("p", "Halcyon Foods Group is evaluating the acquisition of Cedar Beverage Co., a North American premium non-alcoholic beverage maker headquartered in Austin, Texas. Cedar reported FY25 revenue of $612M, growing at an 11% three-year CAGR, with a 47% gross margin and a 19% EBITDA margin. Management projects $740M revenue by FY27. Our overall assessment is favorable, subject to the risks in Section 12. Prepared by Marcus Feldman and Elena Rodriguez, 14 March 2026."),
             ("h", "2. Market attractiveness"),
             ("p", "The U.S. premium non-alcoholic beverage segment is expanding at roughly 9% annually, outpacing the broader category at 3%. Cedar competes primarily against Summit Provisions and, to a lesser extent, Evergreen Drinks. Distribution is concentrated in grocery at 61%, club at 24%, and e-commerce at 15%, and the direct-to-consumer channel has grown from a standing start to 6% of revenue in eighteen months."),
             ("h", "3. Market growth drivers"),
             ("p", "Category growth is driven by premiumization, health-and-wellness demand, and the durable shift to at-home consumption. Within the premium tier, sparkling and functional lines are growing 12% and 15% respectively, while legacy juice declines 4% a year. Cedar indexes above the market in the two fastest-growing sub-segments, and third-party scan data confirm 14% volume growth over the trailing 52 weeks. We see the demand backdrop as durable through at least FY28."),
             ("h", "4. Customer and channel"),
             ("p", "The top five customers represent 38% of revenue — a concentration risk led by MetroMart at 16% and FreshLine Grocers at 9%. Contract reviews show MetroMart's agreement renews in Q3 2027 with a most-favored-nation clause that would compress margin if triggered. Net revenue retention with the top 20 accounts is 104%, and the pipeline of regional grocers adds an estimated $40M of addressable revenue over two years."),
             ("h", "5. Pricing and margin"),
             ("p", "Cedar realized a 6% net price increase in FY25 with negligible volume elasticity, evidence of genuine pricing power in the premium tier. Gross margin of 47% sits roughly 300 bps above the peer median, supported by an efficient co-manufacturing footprint and favorable input hedging through Q2 2027. Trade spend runs at 14% of gross sales, in line with the category, though promotional depth in the club channel has crept up 180 bps. We see a further 100–150 bps of margin available from mix and revenue-growth-management discipline."),
             ("h", "6. Competitive position"),
             ("p", "Summit Provisions has been discounting aggressively in the club channel, compressing Cedar's promotional margins by an estimated 120 bps over 12 months. Cedar's brand strength and innovation cadence, with nine SKUs launched in FY25, remain clear differentiators, and unaided brand awareness in the target demographic is 34%, ahead of Evergreen Drinks at 21%."),
             ("h", "7. Product and innovation"),
             ("p", "Cedar's innovation engine launched nine SKUs in FY25, of which three now exceed $10M in annualized revenue — a hit rate well above the category norm. The pipeline for FY26–27 includes a functional-wellness platform and a single-serve convenience format. R&D spend of 2.1% of sales is modest but productive, and the innovation calendar is protected by the CedarPure trademark, subject to the dispute noted in the risk section."),
             ("h", "8. Management and organization"),
             ("p", "The management team is experienced and largely intact, with the CEO and CFO having led the business through two prior growth phases. Bench strength below the top team is thinner, particularly in supply chain and digital commerce, and we recommend a targeted retention plan for roughly 15 key individuals. Culture diligence surfaced strong engagement scores, an eNPS of 41, and low voluntary attrition of 8%."),
             ("h", "9. Operations and supply chain"),
             ("p", "Cedar operates one owned plant in Austin at 82% utilization and relies on Riverside Bottling for roughly 30% of volume under a co-packing agreement expiring December 2027. On-time-in-full has averaged 96%, and the single flavor-house dependency is the most material supply risk. A second co-manufacturer and an owned second line are both viable mitigations, at an estimated $40M of capital over two years."),
             ("h", "10. Regulatory and ESG"),
             ("p", "The regulatory environment is stable, with standard FDA labeling and no open enforcement matters. ESG diligence found a credible packaging-recyclability roadmap and a 2030 emissions target, though Scope 3 data is immature. No material litigation exists beyond the CedarPure trademark dispute, and insurance coverage is adequate."),
             ("h", "11. Growth pipeline and value creation"),
             ("p", "Beyond the base plan, the pipeline of regional grocers adds an estimated $40M of addressable revenue over two years, and an untapped foodservice channel could add a further $25M. Post-close value creation centers on three levers: revenue-growth-management to capture the available margin, insourcing co-packing to remove the Riverside dependency, and accelerating direct-to-consumer to lift contribution. Together these support a mid-teens return before any multiple expansion."),
             ("h", "12. Key diligence risks"),
             ("p", "Principal risks: customer concentration; a co-packing dependency with Riverside Bottling expiring December 2027; an unresolved trademark dispute over the CedarPure mark; and reliance on a single flavor-house supplier. Each risk carries a diligence action and, where relevant, a proposed indemnity or escrow. None is, on current evidence, a deal-breaker at the right price."),
             ("h", "13. Recommendation and next steps"),
             ("p", "We recommend proceeding to confirmatory diligence with a revised offer band of 7.5x–8.0x EBITDA, specific indemnities for the trademark and deferred-tax matters, and a $35M escrow. Confirmatory workstreams should prioritize the co-packing dependency, the quality-of-earnings adjustments, and management retention, targeting a signed agreement by 30 June 2026."),
             ("t", "Reusable takeaway: a segment-mix and customer-concentration lens for consumer-goods targets — the structure carries over, the client's specific figures do not."),
         ],
         chart=("Revenue by segment", "%", [("Sparkling", 54), ("Wellness", 22), ("Juice", 24)])),
    dict(id="AST-FALCON-FDD", title="Financial & Operational DD", tag="RESTRICTED · TIER 3",
         client="Cedar Beverage Co.", people=["Priya Anand", "Robert Klein"],
         orgs=["Halcyon Foods Group", "MetroMart", "Riverside Bottling", "Summit Provisions"],
         paras=[
             ("h", "1. Valuation"),
             ("p", "Enterprise value indication of $2.4B implies 7.7x FY25 EBITDA of $312M and 3.9x revenue. The bridge normalizes $18M of one-off co-packing costs, $6M of owner compensation, and $4M of discontinued-line losses to a run-rate EBITDA of $340M. Prepared by Priya Anand and Robert Klein, 21 March 2026."),
             ("h", "2. Quality of earnings"),
             ("p", "The QoE review flagged $9M of revenue recognized early in FY25 under a bill-and-hold arrangement with MetroMart, and a $22M deferred-tax exposure tied to the Austin facility. Adjusted gross margin is 45.8% after reclassifying freight, roughly 120 bps below the reported figure. We recommend a purchase-price adjustment for these items."),
             ("h", "3. Revenue quality and recognition"),
             ("p", "Revenue is 78% grounded in recurring retail replenishment orders, with the balance in promotional and seasonal volume. Beyond the $9M bill-and-hold item, testing of the top 50 customer accounts found no further recognition concerns. Rebate and trade-spend accruals are adequately reserved, and the FY25 audit was unqualified."),
             ("h", "4. Working capital and cash"),
             ("p", "Net working capital averaged $74M with a seasonal Q2 peak of $96M, and the cash conversion cycle is 61 days. We recommend a peg of $74M with a true-up at close. Free cash flow conversion has averaged 78% of EBITDA over the trailing three years."),
             ("h", "5. Debt and off-balance-sheet items"),
             ("p", "Cedar carries $180M of term debt at SOFR plus 300 bps and $40M of finance leases on the Austin facility. We identified $12M of off-balance-sheet purchase commitments to Riverside Bottling through 2027. Net debt at close is estimated at $205M, and no financial covenants are at risk in the trailing period."),
             ("h", "6. Capex and operations"),
             ("p", "Capex has run at 4.1% of sales; the Riverside plant requires an estimated $40M upgrade by 2028 to remove the co-packing dependency. Capacity utilization is 82%, leaving modest headroom for the projected volume ramp without a second line."),
             ("h", "7. Cost structure and margin bridge"),
             ("p", "Fixed costs represent 38% of the cost base, giving meaningful operating leverage as volume scales. The margin bridge from a reported 45.8% to a normalized 47% reflects freight reclassification and the roll-off of dual-running co-packing costs. Input inflation in resin and citrus concentrate added 210 bps of COGS pressure in FY25, partly offset by hedges running through Q2 2027."),
             ("h", "8. Tax"),
             ("p", "Beyond the $22M deferred-tax exposure tied to the Austin facility, the effective tax rate of 24% is sustainable, and R&D credits of $2M per year are appropriately claimed. Transfer-pricing risk is immaterial given the domestic footprint. We recommend a tax indemnity for the deferred-tax matter and a pre-close ruling where feasible."),
             ("h", "9. Financial projections"),
             ("p", "Management projects $740M revenue and a 20% EBITDA margin by FY27. Our base case moderates this to $700M and 19%, reflecting a slower direct-to-consumer ramp and continued club-channel promotion. The projection is most sensitive to net price realization and trade-spend efficiency, both of which we model conservatively."),
             ("h", "10. Valuation sensitivity"),
             ("p", "At a 7.0x–8.5x multiple, equity value ranges $1.9B–$2.7B assuming 3.5x leverage at SOFR plus 375 bps. A one-turn move in the multiple shifts equity value by roughly $310M. Competitor Summit Provisions is rumored to be a second bidder; we recommend a disciplined ceiling of 8.2x."),
             ("h", "11. Financing structure"),
             ("p", "A structure of 3.5x leverage at SOFR plus 375 bps supports the indicated valuation while preserving covenant headroom of at least 25%. A $50M revolver covers the seasonal Q2 working-capital peak of $96M. An equity contribution of roughly 55% aligns with recent precedent transactions in the premium beverage space."),
             ("h", "12. Recommendation"),
             ("p", "We recommend proceeding to a binding offer with a purchase-price adjustment for the quality-of-earnings findings, a $35M escrow against the trademark matter, and a working-capital true-up at close. Confirmatory diligence should focus on the co-packing dependency and the deferred-tax exposure, with a target signing date of 30 June 2026."),
             ("t", "Reusable takeaway: an EBITDA-bridge and quality-of-earnings framework — the structure carries over, the client's figures do not."),
         ],
         chart=("EBITDA bridge", "$M", [("Reported", 312), ("Co-pack", 18), ("Owner", 6), ("Run-rate", 340)])),
    dict(id="AST-FALCON-SYN", title="Synergy & Integration Thesis", tag="RESTRICTED · TIER 3",
         client="Halcyon Foods Group", people=["Marcus Feldman", "Sarah Nguyen", "James Whitaker", "Dana Osei"],
         orgs=["Cedar Beverage Co.", "Summit Provisions"],
         paras=[
             ("h", "1. Synergy envelope"),
             ("p", "Total run-rate synergies are estimated at $85M by year three — $52M cost and $33M revenue — with 40% realized in year one. Cost synergies break down into procurement at $21M, co-packing insourcing at $17M, and SG&A consolidation at $14M. Revenue synergies come from cross-selling Cedar's sparkling line into the acquirer's 14,000 doors. Prepared by Marcus Feldman, 28 March 2026."),
             ("h", "2. Cost synergies in detail"),
             ("p", "Procurement synergies of $21M come from combining spend on packaging, ingredients, and logistics across the two organizations, with 60% addressable in the first 18 months. Co-packing insourcing of $17M removes the Riverside dependency by bringing volume onto Halcyon's under-utilized lines. SG&A consolidation of $14M reflects duplicate corporate functions, net of the capability the combined business must retain."),
             ("h", "3. Revenue synergies in detail"),
             ("p", "Revenue synergies of $33M are anchored in cross-selling Cedar's sparkling line into Halcyon's 14,000 doors and extending Halcyon's wellness brands into Cedar's club relationships. We have risk-adjusted the gross opportunity of $52M down to $33M to reflect channel conflict and execution risk. Revenue synergies phase in more slowly than cost, reaching run-rate only in year three."),
             ("h", "4. Integration approach"),
             ("p", "A clean-team model operates pre-close; a joint Integration Management Office chaired by Halcyon COO Sarah Nguyen owns a 100-day plan post-close. Priority workstreams are commercial, supply chain, finance, IT and ERP, and people. Each workstream reports to the IMO weekly against a value-capture baseline."),
             ("h", "5. Integration Management Office"),
             ("p", "The IMO operates a single value-capture tracker with 140 initiatives, each with a baseline, an owner, and a monthly milestone. A clean-team handles competitively sensitive planning pre-close under counsel supervision. Decision rights and escalation paths are defined before day one to avoid the drift that erodes value in the first 100 days."),
             ("h", "6. Retention"),
             ("p", "Retention packages for the Cedar leadership team — CEO James Whitaker, CFO Dana Osei, and the VP of Sales — are recommended, with 24-month vesting. Modeling shows that sales-force attrition above 12% would erode roughly $8M of revenue synergy, so retention of the commercial organization is the single highest-value integration lever."),
             ("h", "7. Culture and change"),
             ("p", "Cultural diligence identified differences in decision speed and risk appetite between the entrepreneurial Cedar team and Halcyon's more structured environment. A joint values exercise and clear operating principles are recommended in the first 30 days. Change fatigue is a real risk given two acquisitions in three years, so communications cadence and visible early wins matter."),
             ("h", "8. ERP and systems"),
             ("p", "Cedar runs NetSuite; Halcyon runs SAP S/4HANA. We recommend an 18-month ERP consolidation with a temporary integration layer to avoid a big-bang cutover. One-time integration cost is estimated at $60M, of which $22M is systems and the balance is people and process."),
             ("h", "9. Day-one readiness"),
             ("p", "Day-one priorities are uninterrupted order-to-cash, payroll continuity, and a single external narrative for customers and the 14,000 doors. A day-one checklist of 85 items is owned by the IMO, with legal, IT, and commercial sign-offs. Transitional service arrangements cover any capability not ready at close."),
             ("h", "10. Synergy phasing and cost to achieve"),
             ("p", "Realizing $85M of run-rate synergy requires roughly $60M of one-time cost to achieve, weighted to ERP consolidation and severance. Net synergy is cash-positive from month nine, and the payback on integration spend is under two years. Phasing assumes 40% of synergy in year one, 75% by year two, and full run-rate in year three."),
             ("h", "11. Risks"),
             ("p", "The top risks are channel conflict with Summit Provisions, retention of the sales force, and ERP consolidation slippage. Each has a named owner and a mitigation in the 100-day plan. We recommend board approval to proceed at the indicated valuation with the safeguards set out in the financial DD workpaper."),
             ("h", "12. Governance and next steps"),
             ("p", "We recommend the board approve the transaction at the indicated valuation, with synergy delivery governed by a monthly steering committee chaired by COO Sarah Nguyen. A 100-day plan and a locked value-capture baseline should be in place before close. The integration budget and retention packages should be ring-fenced from business-as-usual pressures."),
             ("t", "Reusable takeaway: a synergy-phasing and 100-day integration framework, generalized away from this deal's numbers."),
         ],
         chart=("Synergy phasing", "$M", [("Year 1", 34), ("Year 2", 68), ("Year 3", 85)])),
    dict(id="AST-BLUE-ASSESS", title="Current-State Infrastructure Assessment", tag="INTERNAL · TIER 1",
         client="Northwind Logistics", people=["Tomas Lindqvist", "Aisha Karim", "Sofia Berg"],
         orgs=["OrionWMS"],
         paras=[
             ("h", "1. Scope"),
             ("p", "Northwind Logistics runs 42 on-premise applications across two datacentres in Rotterdam and Frankfurt, supporting 3,200 orders per hour at peak across 14 distribution centres. Prepared by Tomas Lindqvist and Aisha Karim, 3 February 2026."),
             ("h", "2. Methodology"),
             ("p", "The assessment combined interviews with 22 stakeholders, a review of architecture and runbook documentation, and automated discovery across the two datacentres. Application dependencies were mapped from network-flow data and validated with system owners. Cost data was reconciled to the FY25 general ledger. Confidence is high for the 30 most critical applications and moderate for the long tail."),
             ("h", "3. Core systems"),
             ("p", "The critical hub is OrionWMS, a warehouse-management platform on legacy Oracle 11g that is out of vendor support as of July 2026. Surrounding systems include a custom .NET transport-management system, a monolithic billing engine, and an EDI gateway integrating 60 carrier partners. OrionWMS carries 17 upstream and downstream integrations."),
             ("h", "4. Application portfolio"),
             ("p", "The 42 applications split into 8 business-critical, 19 important, and 15 low-criticality systems. Twelve are commercial off-the-shelf and the remainder bespoke. Half were last materially updated more than five years ago, and six have no current vendor support path. The portfolio shows the classic logistics pattern of a stable core surrounded by tactical point solutions."),
             ("h", "5. Integration and data flows"),
             ("p", "OrionWMS carries 17 integrations, most point-to-point and several undocumented. The EDI gateway exchanges 1.2M messages per day with 60 carrier partners across nine formats. There is no central integration platform, so change is slow and fragile. A managed integration layer is a prerequisite for safe migration."),
             ("h", "6. Technical debt"),
             ("p", "Debt is concentrated in nightly batch jobs, undocumented Oracle stored procedures, and a hand-rolled scheduler maintained by a single engineer, Sofia Berg. Test automation covers under 20% of the codebase, and two applications still run on Windows Server 2012, which is itself out of support."),
             ("h", "7. Security posture"),
             ("p", "Security review found unpatched operating systems, shared service accounts, and inconsistent logging. Two applications run on Windows Server 2012, out of support, and privileged access is not centrally governed. No breach is known, but the exposure is material and should be remediated in parallel with migration rather than after it."),
             ("h", "8. Resilience and operations"),
             ("p", "Recovery objectives are undocumented and untested; the last full disaster-recovery test was in 2023. Batch dependencies create a fragile nightly critical path, and a single engineer holds undocumented knowledge of the scheduler. Mean time to recover from the two Sev-1 incidents in FY25 exceeded eight hours."),
             ("h", "9. Cost baseline"),
             ("p", "Current annual run cost is €4.6M, roughly 60% infrastructure and 25% licensing. Oracle licensing alone is €0.9M per year. The cost base has grown 7% annually for three years, driven mainly by licensing and datacentre power."),
             ("h", "10. Cloud-readiness scoring"),
             ("p", "Of 42 apps, 12 are rehost candidates, 9 replatform, 6 refactor, and 15 retire or replace. Data classification found no PCI data but personal data for 240,000 customers subject to GDPR, so target regions must stay within the EU. We recommend a wave-based migration beginning with low-dependency workloads."),
             ("h", "11. Migration options"),
             ("p", "Three options were assessed: lift-and-shift for speed, selective replatforming for balance, and full refactor for long-term value. We recommend selective replatforming, which removes the Oracle 11g and Windows 2012 risks within the support window while deferring deeper modernization. A full refactor is not justified for the low-criticality tail."),
             ("h", "12. Recommendation and roadmap"),
             ("p", "We recommend proving the OrionWMS replatform with a thin slice before committing the full programme, and decommissioning Oracle 11g ahead of the July 2026 support cliff. The migration should proceed in five waves over roughly 22 weeks, sequenced to retire the highest-risk technical debt first while holding steady-state run cost below the current €4.6M baseline."),
             ("t", "Reusable takeaway: a cloud-readiness scoring and cost-baseline framework — the client's cost figures are removed."),
         ],
         chart=("Run cost by tower", "€M", [("Infra", 2.8), ("License", 1.1), ("Ops", 0.7)])),
    dict(id="AST-BLUE-ARCH", title="Target Cloud Architecture", tag="INTERNAL · TIER 1",
         client="Northwind Logistics", people=["Aisha Karim", "Viktor Novak"],
         orgs=["OrionWMS"],
         paras=[
             ("h", "1. Landing zone"),
             ("p", "A hub-and-spoke network with three environments — dev, test, and prod — and centralized identity via single sign-on, plus a shared-services hub for logging, secrets, and DNS. All regions are EU, with Frankfurt primary and Dublin secondary. Prepared by Aisha Karim, 17 February 2026."),
             ("h", "2. Network and connectivity"),
             ("p", "The hub-and-spoke topology centralizes egress, inspection, and hybrid connectivity to the remaining on-prem estate over redundant links. Micro-segmentation isolates the WMS, billing, and EDI domains from one another. Private endpoints keep data-plane traffic off the public internet, and DNS is resolved through the shared-services hub."),
             ("h", "3. Application target state"),
             ("p", "OrionWMS is replatformed onto managed PostgreSQL; the billing monolith is refactored into four services — rating, invoicing, collections, and disputes — behind an API gateway. The transport-management system is rehosted first, then modernized in a later phase to limit cutover risk."),
             ("h", "4. Data architecture"),
             ("p", "A single customer and product master replaces today's fragmented copies, with a governed lakehouse for analytics and reconciliation. Operational data stays in managed PostgreSQL close to each service; analytical data flows to the lakehouse via change-data-capture. Data contracts define ownership and quality at each boundary."),
             ("h", "5. Integration architecture"),
             ("p", "A managed integration platform replaces the point-to-point sprawl, exposing carrier EDI, WMS, and billing through versioned APIs and an event backbone. The 60 carrier integrations migrate onto standard adapters, cutting the cost of onboarding a new carrier from weeks to days. Idempotent messaging and a dead-letter pattern protect against the reconciliation drift seen on-prem."),
             ("h", "6. Design principles"),
             ("p", "Infrastructure-as-code governs every resource, deployments are immutable, identity is least-privilege, and a landing-zone guardrail policy set is enforced centrally. The resilience target is 99.9% with multi-AZ failover and a 15-minute recovery point objective."),
             ("h", "7. Identity and access"),
             ("p", "Identity is centralized on single sign-on with least-privilege roles and just-in-time elevation for administrators. Service-to-service authentication uses short-lived workload identities rather than shared secrets. Access is reviewed quarterly, and all privileged actions are logged to the shared-services hub. The security owner is Viktor Novak."),
             ("h", "8. Resilience and disaster recovery"),
             ("p", "The resilience target is 99.9% with multi-AZ failover and a 15-minute recovery point objective, with Frankfurt primary and Dublin secondary. Backups are immutable and tested monthly, and a documented runbook covers regional failover. Chaos testing is introduced once the WMS replatform is stable."),
             ("h", "9. Cost and capacity"),
             ("p", "Steady-state cloud cost is estimated at €3.1M per year, a 33% reduction versus the €4.6M baseline, with a further 15% available through reserved capacity. Migration one-time cost is €1.8M. Throughput is sized for 1.5x current peak to absorb seasonal demand."),
             ("h", "10. Observability and operations"),
             ("p", "Centralized logging, metrics, and tracing give the end-to-end visibility the on-prem estate lacks. Service-level objectives are defined per service with error budgets, and alerting is routed to the owning team. Capacity autoscales within guardrails, sized for 1.5x the current peak of 3,200 orders per hour."),
             ("h", "11. Security and compliance"),
             ("p", "Data residency stays within EU regions; customer personal data is encrypted at rest and in transit, and access is reviewed quarterly. The security owner is Viktor Novak. We recommend a thin-slice proof of the WMS replatform before committing the full programme."),
             ("h", "12. FinOps and cost governance"),
             ("p", "Cloud spend is governed with resource tagging, per-team budgets, and monthly showback to each service owner. Reserved and spot capacity are used where workloads allow, targeting the further 15% saving beyond the €3.1M steady state. Anomaly alerts flag unexpected spend within a day, and a quarterly review rightsizes the estate against actual demand."),
             ("h", "13. Environments and delivery pipeline"),
             ("p", "Dev, test, and production are provisioned identically from the same infrastructure-as-code modules, eliminating configuration drift. A CI/CD pipeline promotes changes through the environments with automated policy checks and approval gates. Blue-green deployment keeps the WMS available during releases, and rollback is a single pipeline action."),
             ("h", "14. Migration approach and next steps"),
             ("p", "The architecture is delivered incrementally, proving the WMS replatform on a thin slice before committing the full programme. Infrastructure-as-code and a landing-zone pipeline make each wave repeatable and auditable. We recommend a 22-week phased rollout aligned to the runbook, holding steady-state cost at the projected €3.1M."),
             ("t", "Reusable takeaway: a target-architecture and landing-zone framework, generalized away from the client's cost projections."),
         ],
         chart=("Cost projection", "€M", [("Current", 4.6), ("Year 1", 3.8), ("Steady", 3.1)])),
    dict(id="AST-NS-DECK", title="Growth Strategy — Final Readout", tag="CONFIDENTIAL · TIER 2",
         client="Cascade Consumer Brands", people=["Priya Nair", "Dana Whitfield"],
         orgs=["Summit Provisions", "Evergreen Drinks"],
         paras=[
             ("h", "1. Executive summary"),
             ("p", "This readout sets out a three-year growth strategy for Cascade Consumer Brands in the North America premium beverage market, a $48B category growing 9% annually. The recommended plan targets $612M of revenue by FY27 at a 47% gross margin, concentrated in sparkling water and functional wellness, and is projected to deliver a 22% internal rate of return. Prepared by Priya Nair and Dana Whitfield, 12 June 2026."),
             ("h", "2. Market opportunity and segment priorities"),
             ("p", "The premium segment is expanding at 9% annually versus 3% for the broader category. We recommend prioritizing sparkling water and functional wellness, where Cascade holds a right-to-win, and de-prioritizing the declining juice line. Customer concentration should be held under 38% across the top five accounts to limit revenue risk as the business scales."),
             ("h", "3. Consumer and demand trends"),
             ("p", "Premium consumers are trading up on health, provenance, and experience, and at-home consumption remains structurally higher than before the pandemic. Sparkling water is growing 12% and functional wellness 15%, while legacy juice declines 4%. Cascade's brand equity indexes highest with the 25–44 premium household, the segment driving category growth."),
             ("h", "4. Competitive positioning and strategic choices"),
             ("p", "Cascade should compete on a premium brand position and product innovation rather than price, taking measured share from Summit Provisions and Evergreen Drinks. Three sequential growth horizons target $85M of incremental revenue: horizon one scales sparkling water in grocery and club, horizon two extends into functional wellness, and horizon three evaluates adjacent categories."),
             ("h", "5. Brand and product strategy"),
             ("p", "Cascade should invest behind a focused premium brand architecture, retiring three tail SKUs and concentrating innovation on sparkling and functional wellness. A refreshed pack design and a clear good-better-best ladder support the 6% net price realization assumed in the plan. Innovation cadence targets six meaningful launches a year with a disciplined stage-gate."),
             ("h", "6. Route to market and channel strategy"),
             ("p", "Grocery remains the anchor channel at 61% of volume, with club at 24% and e-commerce at 15% and rising. The direct-to-consumer channel is the priority investment, targeting 12% of revenue by FY27 at a materially higher contribution margin, funded by a 300 bps reallocation from trade promotion into brand and digital."),
             ("h", "7. Direct-to-consumer build"),
             ("p", "Direct-to-consumer is the priority investment, targeting 12% of revenue by FY27 at a materially higher contribution margin. The build requires a commerce platform, a subscription proposition, and a customer-data capability, funded by the 300 bps reallocation from trade promotion. It also provides the consumer insight that sharpens the rest of the portfolio."),
             ("h", "8. Operating model and capabilities"),
             ("p", "Delivering the plan requires a strengthened revenue-growth-management capability, a consumer-insights engine, and category leadership with the top three retail accounts. A small central growth office holds decision rights over pricing, promotion, and assortment. Roughly 20 targeted hires close the most acute capability gaps."),
             ("h", "9. Investment case and projected returns"),
             ("p", "The plan requires $120M of cumulative investment over three years, weighted toward brand building and DTC infrastructure. On the base case it delivers a 22% internal rate of return and reaches run-rate profitability in year two, with the top five accounts held under 38% concentration throughout to preserve pricing power."),
             ("h", "10. Financial plan and scenarios"),
             ("p", "The base case reaches $612M of revenue and a 47% gross margin by FY27, delivering a 22% internal rate of return. An upside case of $690M assumes faster DTC adoption; a downside of $548M assumes share loss to Summit Provisions. The plan clears the investment hurdle even in the downside, at a 16% internal rate of return."),
             ("h", "11. Governance and value tracking"),
             ("p", "A monthly growth council chaired by the Chief Commercial Officer tracks the value-capture baseline, with a quarterly stage-gate before each horizon. Every initiative carries an owner, a value target, and a leading-indicator dashboard. The plan is managed against outcomes rather than activity, with clear rules for reallocating spend."),
             ("h", "12. Key risks and recommended next steps"),
             ("p", "The principal risks are competitive response from Summit Provisions, execution capacity in the direct-to-consumer build, and input-cost inflation, each with a named mitigation. We recommend board approval of horizon-one funding and a stage-gate review before horizon two, with a go/no-go decision checkpoint by Q4 2026."),
             ("t", "Reusable takeaway: a where-to-play / how-to-win growth-strategy framework for consumer-goods market entry — the structure carries over, the client's figures do not."),
         ],
         chart=("Revenue by segment", "$M", [("Sparkling", 480), ("Wellness", 360), ("Juice", 150)])),
    dict(id="AST-BLUE-RUNBOOK", title="Migration Runbook & Cutover Plan", tag="INTERNAL · TIER 1",
         client="Northwind Logistics", people=["Tomas Lindqvist", "Sofia Berg"],
         orgs=["OrionWMS"],
         paras=[
             ("h", "1. Wave plan"),
             ("p", "Migration proceeds in five waves over 22 weeks. Wave 1 moves low-dependency web apps, Wave 2 the EDI gateway, Wave 3 replatforms OrionWMS, Wave 4 the billing services, and Wave 5 decommissions the Oracle 11g estate. The critical path runs through the WMS replatform. Prepared by Tomas Lindqvist, 2 March 2026."),
             ("h", "2. Roles and responsibilities"),
             ("p", "A single migration lead, Tomas Lindqvist, owns the end-to-end plan, with a named owner for each wave and each application. A change-advisory board approves every cutover window, and business owners sign the go/no-go. On-call rotas and an incident bridge are staffed for each wave and its hypercare period."),
             ("h", "3. Standard runbook per wave"),
             ("p", "Each wave follows the same sequence: pre-migration validation, data-sync setup, a dress rehearsal in the test environment, the cutover window, smoke tests, and a hypercare period. Every step has a named owner, a duration estimate, and a rollback trigger recorded in the runbook."),
             ("h", "4. Pre-migration validation"),
             ("p", "Each wave begins with a validation gate: dependency confirmation, data-quality checks, and a capacity review of the target environment. A dress rehearsal in the test environment must pass twice consecutively before a production window is scheduled. Any open Sev-1 or Sev-2 defect blocks progression."),
             ("h", "5. Data migration and reconciliation"),
             ("p", "Data migrates via change-data-capture with dual-write for two weeks, allowing continuous reconciliation against the on-prem source. Reconciliation variance must stay under 0.1% at both the record and financial-control levels. A signed reconciliation report is a precondition for decommissioning any source system."),
             ("h", "6. WMS cutover"),
             ("p", "The OrionWMS cutover uses a weekend freeze with a 6-hour window beginning 02:00 Saturday. Data migration is dual-write for two weeks to allow reconciliation. Rollback restores the on-prem snapshot if smoke tests fail; the rollback owner is Sofia Berg."),
             ("h", "7. Carrier EDI cutover"),
             ("p", "The 60 carrier integrations migrate onto the new gateway in grouped waves, with the highest-volume carriers moved last. Each carrier receives 10 business days' notice and a test window before its production switch. A parallel-run period keeps the legacy gateway available for rollback until reconciliation confirms parity."),
             ("h", "8. Go / no-go criteria"),
             ("p", "The go criteria are zero P1 defects, reconciliation variance under 0.1%, throughput validated at 1.5x peak, and business sign-off from operations lead Sofia Berg and the Northwind COO. A no-go on any single criterion triggers the documented rollback."),
             ("h", "9. Rollback procedures"),
             ("p", "Every wave has a tested rollback that restores the on-prem snapshot within the cutover window, owned by Sofia Berg. Rollback triggers are pre-agreed: any P1 defect, reconciliation variance above 0.1%, or throughput below 1.5x peak. Rollback is rehearsed alongside the forward cutover so it is never first exercised under pressure."),
             ("h", "10. Hypercare and comms"),
             ("p", "Hypercare runs four weeks after each wave with a dedicated bridge and a daily stand-up. A communications plan notifies the 60 carrier partners 10 business days ahead of any EDI change. Top residual risks are reconciliation drift, carrier EDI incompatibility, and freeze overrun, each with a named contingency."),
             ("h", "11. Cutover schedule and freeze windows"),
             ("p", "Cutovers are scheduled in weekend freeze windows to minimize business impact, sequenced so that no two critical systems move on the same weekend. A calendar freeze applies to unrelated changes during each window. The full programme spans 22 weeks, ending at Wave 5 with the Oracle 11g decommission."),
             ("h", "12. Communications and stakeholder plan"),
             ("p", "A stakeholder map identifies the operations, finance, and carrier audiences for each wave, with tailored messages and a named owner. Internal updates run on a weekly cadence, stepping up to daily during cutover and hypercare. The 60 carrier partners receive 10 business days' notice of any EDI change, with a named contact for issues."),
             ("h", "13. Post-implementation review"),
             ("p", "After each wave, a structured review captures what went well and what to improve, feeding the next wave's runbook. A final review after Wave 5 confirms the Oracle 11g estate can be safely decommissioned and records lessons for future programmes. Benefits realization is tracked against the throughput and reconciliation targets for six months after go-live."),
             ("h", "14. Risks and contingency"),
             ("p", "Each residual risk carries a named owner, an early-warning signal, and a decision deadline inside the cutover window. If reconciliation variance exceeds 0.1% or any P1 defect is open at the go/no-go, the wave rolls back to the on-prem snapshot and reschedules. A post-implementation review after Wave 5 captures lessons before the Oracle 11g estate is decommissioned."),
             ("t", "Reusable takeaway: a cutover runbook and go/no-go framework — the client's schedule specifics are removed."),
         ],
         chart=("Migration waves (end week)", "wk", [("W1", 3), ("W2", 6), ("W3", 13), ("W4", 18), ("W5", 22)])),
]


# Fixed page geometry — uniform US-Letter-proportioned pages (8.5 × 11) so the
# in-app viewer pages through the doc like a real PDF, one page image per page.
PAGE_H = round(W * 11 / 8.5)          # 1294 px
FOOTER_TOP = PAGE_H - 52              # hairline + page number sit below this
USABLE_BOTTOM = PAGE_H - 74           # content must stop above the footer


def render(doc):
    """Flow the document's content across as many uniform pages as it needs,
    returning (list-of-page-images, list-of-redaction-boxes-with-page)."""
    pages = []            # list of (canvas, ImageDraw) — one per page
    px_boxes = []         # (page_no, x0, y0, x1, y1, etype), page-relative pixels

    # name → entity type map for inline detection
    names = [(doc["client"], "client_name")] + [(p, "person_pii") for p in doc["people"]] \
        + [(o, "client_name") for o in doc["orgs"]]
    names.sort(key=lambda t: -len(t[0]))  # longest first

    def cur():
        return pages[-1][1]

    def page_no():
        return len(pages)

    def new_page(first):
        canvas = Image.new("RGB", (W, PAGE_H), PAPER)
        dd = ImageDraw.Draw(canvas)
        if first:
            dd.rectangle([0, 0, W, 120], fill=NAVY)
            dd.text((40, 30), "MERIDIAN ADVISORY", font=font(15, True), fill=(150, 170, 190))
            dd.text((40, 58), doc["title"], font=font(30, True), fill=PAPER)
            tf = font(13, True)
            dd.text((W - 40 - dd.textlength(doc["tag"], font=tf), 46), doc["tag"], font=tf, fill=AMBER)
            top = 160
        else:
            dd.rectangle([0, 0, W, 60], fill=NAVY)
            dd.text((40, 20), f"MERIDIAN ADVISORY  —  {doc['title']} (cont.)",
                    font=font(14, True), fill=(150, 170, 190))
            top = 96
        pages.append((canvas, dd))
        return top

    def box_line(x, y, line, fnt):
        dd = cur()
        pno = page_no()
        h = sum(fnt.getmetrics())
        claimed = []
        def add(s, e, et):
            if any(s < ce and e > cs for cs, ce, _ in claimed):
                return
            claimed.append((s, e, et))
            pre = dd.textlength(line[:s], font=fnt)
            w = dd.textlength(line[s:e], font=fnt)
            px_boxes.append((pno, x + pre - 2, y - 1, x + pre + w + 2, y + h + 1, et))
        for term, et in names:
            i = 0
            while (j := line.find(term, i)) >= 0:
                add(j, j + len(term), et); i = j + len(term)
        for m in FIN_RE.finditer(line):
            add(m.start(), m.end(), "financials")

    y = new_page(True)

    # Client line (page 1 only)
    cur().text((40, y), "Client:", font=font(19, True), fill=MUTED)
    cur().text((150, y), doc["client"], font=font(19, True), fill=INK)
    box_line(150, y, doc["client"], font(19, True))
    y += 62

    body = font(18)
    head = font(21, True)
    take = font(16)
    for kind, text in doc["paras"]:
        if kind == "h":
            head_h = sum(head.getmetrics())
            # keep the heading with at least one body line — else start a page
            if y + 26 + head_h + 14 + (sum(body.getmetrics()) + 18) > USABLE_BOTTOM:
                y = new_page(False)
            y += 26
            cur().text((40, y), text, font=head, fill=NAVY)
            y += head_h + 16
        else:
            fnt = take if kind == "t" else body
            fill = AMBER if kind == "t" else INK
            line_h = sum(fnt.getmetrics()) + 18
            for line in wrap(cur(), text, fnt, W - 100):
                if y + line_h > USABLE_BOTTOM:
                    y = new_page(False)
                cur().text((50, y), line, font=fnt, fill=fill)
                if kind != "t":
                    box_line(50, y, line, fnt)
                y += line_h
            y += 28

    # chart — bars stay, value labels redacted; kept whole on one page
    ctitle, unit, data = doc["chart"]
    ch = 300
    chart_block = 10 + 30 + ch + 30
    if y + chart_block > USABLE_BOTTOM:
        y = new_page(False)
    dd = cur()
    y += 10
    dd.text((50, y), f"{ctitle} ({unit})", font=font(16, True), fill=INK)
    y += 30
    cx, cw = 50, W - 100
    dd.rectangle([cx, y, cx + cw, y + ch], outline=LINE, width=1)
    n = len(data); gap = 26
    bw = (cw - gap * (n + 1)) / n
    mx = max(v for _, v in data) or 1
    base = y + ch - 38
    cpage = page_no()
    for i, (lbl, v) in enumerate(data):
        bx = cx + gap + i * (bw + gap)
        bh = (v / mx) * (ch - 80)
        dd.rectangle([bx, base - bh, bx + bw, base], fill=BARCOL)
        dd.text((bx, base + 10), lbl, font=font(13), fill=MUTED)
        vf = font(15, True); vs = str(v)
        vx = bx + (bw - dd.textlength(vs, font=vf)) / 2; vy = base - bh - 26
        dd.text((vx, vy), vs, font=vf, fill=INK)
        px_boxes.append((cpage, vx - 3, vy - 2, vx + dd.textlength(vs, font=vf) + 3,
                         vy + sum(vf.getmetrics()) + 2, "financials"))

    # footers with "Page N of M" on every page (drawn once total is known)
    M = len(pages)
    for idx, (_, dd) in enumerate(pages, start=1):
        dd.line([40, FOOTER_TOP, W - 40, FOOTER_TOP], fill=LINE, width=1)
        dd.text((40, FOOTER_TOP + 10),
                f"Confidential — Meridian Advisory · Page {idx} of {M} · sanitized for governed reuse on Databricks",
                font=font(12), fill=MUTED)

    imgs = [c for (c, _) in pages]
    boxes = [dict(page=pno, x=round(x0 / W, 4), y=round(y0 / PAGE_H, 4),
                  w=round((x1 - x0) / W, 4), h=round((y1 - y0) / PAGE_H, 4), entity_type=et)
             for (pno, x0, y0, x1, y1, et) in px_boxes]
    return imgs, boxes


def chart_png(doc):
    img = Image.new("RGB", (760, 360), PAPER); d = ImageDraw.Draw(img)
    ctitle, unit, data = doc["chart"]
    d.text((16, 12), f"{ctitle} ({unit})", font=font(16, True), fill=INK)
    cx, cy, cw, ch = 20, 50, 720, 270
    d.rectangle([cx, cy, cx + cw, cy + ch], outline=LINE, width=1)
    n = len(data); gap = 24; bw = (cw - gap * (n + 1)) / n; mx = max(v for _, v in data) or 1
    base = cy + ch - 34
    for i, (lbl, v) in enumerate(data):
        bx = cx + gap + i * (bw + gap); bh = (v / mx) * (ch - 80)
        d.rectangle([bx, base - bh, bx + bw, base], fill=BARCOL)
        d.text((bx, base + 8), lbl, font=font(12), fill=MUTED)
        d.text((bx, base - bh - 20), str(v), font=font(13, True), fill=INK)
    b = io.BytesIO(); img.save(b, "PNG"); return b.getvalue()


def build_pdf(doc, out_path):
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.lib.colors import HexColor
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Image as RLImage
    styles = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=styles["Title"], textColor=HexColor("#0C2033"), fontSize=20)
    meta = ParagraphStyle("meta", parent=styles["Normal"], textColor=HexColor("#6E7C8A"), fontSize=10)
    hd = ParagraphStyle("hd", parent=styles["Heading2"], textColor=HexColor("#0C2033"), fontSize=13)
    body = ParagraphStyle("body", parent=styles["Normal"], fontSize=11, leading=16)
    dt = SimpleDocTemplate(out_path, pagesize=LETTER, topMargin=0.7 * inch)
    flow = [Paragraph(f"Project — {doc['title']}", h1),
            Paragraph(f"{doc['tag']} &nbsp;|&nbsp; Client: {doc['client']}", meta), Spacer(1, 12)]
    for kind, text in doc["paras"]:
        flow.append(Paragraph(text, hd if kind == "h" else body))
        flow.append(Spacer(1, 6))
    flow += [Spacer(1, 10), RLImage(io.BytesIO(chart_png(doc)), width=5.8 * inch, height=2.75 * inch)]
    dt.build(flow)


def main():
    demo_dir = os.path.join(os.path.dirname(__file__), "demo_docs")
    os.makedirs(demo_dir, exist_ok=True)
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    all_boxes = {}
    all_pages = {}
    for doc in DOCS:
        imgs, boxes = render(doc)
        # One image per page: <id>_before_<VER>_p{N}.png (page 1 is the base URI).
        for idx, img in enumerate(imgs, start=1):
            buf = io.BytesIO(); img.save(buf, "PNG"); buf.seek(0)
            w.files.upload(f"{VOL}/previews/{doc['id']}_before_{VER}_p{idx}.png", buf, overwrite=True)
        all_boxes[doc["id"]] = boxes
        all_pages[doc["id"]] = len(imgs)
        build_pdf(doc, os.path.join(demo_dir, f"{doc['id']}.pdf"))
        print(f"rendered {doc['id']}  {len(imgs)} page(s) {imgs[0].size}  ({len(boxes)} inline redactions)")
    ts = ("// AUTO-GENERATED by data_generation/generate_engagement_pages.py — do not edit.\n"
          f"export const DEMO_PREVIEW_VERSION = '{VER}';\n"
          "export type DemoBox = { page: number; x: number; y: number; w: number; h: number; entity_type: string };\n"
          "export const DEMO_BOXES_BY_ID: Record<string, DemoBox[]> = " + json.dumps(all_boxes, indent=2) + ";\n"
          "export const DEMO_PAGE_COUNT_BY_ID: Record<string, number> = " + json.dumps(all_pages, indent=2) + ";\n")
    with open(os.path.abspath(TS_OUT), "w") as f:
        f.write(ts)
    print("wrote", os.path.abspath(TS_OUT))


if __name__ == "__main__":
    main()
