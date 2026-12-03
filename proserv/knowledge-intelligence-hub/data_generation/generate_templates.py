"""
Generate realistic, MULTI-PAGE page screenshots — one document per artefact kind
(slide, document, contract, invoice, spreadsheet, microsite, notebook,
publication) — for the Discover and Sanitize viewers.

Each kind now flows real, professional engagement content across several uniform
US-Letter-proportioned pages, so the in-app Anonymize viewer pages through the
WHOLE document (Prev / Next, "Page N of M") instead of showing a single cropped
sample. Client / target names, people, and dollar / percentage / date values are
detected inline and emitted as redaction zones (each tagged with its page), plus
a chart whose bars stay while its value labels are redacted.

Every AST-000xxx queue asset maps to its kind's template, so the vast majority of
assets a reviewer opens now render as a real multi-page document.

Output:
  data_generation/templates/<kind>_p{N}.png   -> uploaded to the UC Volume
  app/client/src/shared/redactionTemplates.json  -> per-kind box manifest
                                                     (each box carries its page)

Run:
  DATABRICKS_TOKEN= DATABRICKS_CONFIG_PROFILE=fe-vm-knowledge python3 \
    data_generation/generate_templates.py
"""
import io
import json
import os
import re

from PIL import Image, ImageDraw, ImageFont

OUT = os.path.join(os.path.dirname(__file__), "templates")
os.makedirs(OUT, exist_ok=True)
CATALOG = "proserv"
SCHEMA = "knowledge_intelligence_hub"
VOL = f"/Volumes/{CATALOG}/{SCHEMA}/raw_data/templates"

W = 1000
NAVY = (12, 32, 51)
INK = (28, 40, 54)
MUTED = (110, 124, 138)
LINE = (214, 223, 232)
AMBER = (192, 96, 44)
BARCOL = (60, 105, 151)
PAPER = (255, 255, 255)

# Generic confidential-value patterns (money, multiples, percentages, dates, big
# numbers) — the "specific numbers" that get redacted inline.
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


# ----------------------------------------------------------------------------
# Per-kind documents. Each is a realistic, generic engagement artefact of that
# kind — no single real client, so it can stand in for any of the hundreds of
# assets that share the kind. Content is long enough to span several pages.
# ----------------------------------------------------------------------------
KINDS = [
    dict(kind="slide", title="Growth Strategy — Final Readout", tag="CLIENT-CONFIDENTIAL · TIER 2",
         label="Strategy readout deck",
         client="Brightline Consumer Brands", people=["Priya Nair", "Dana Whitfield", "Aisha Bello"],
         orgs=["Summit Provisions", "Evergreen Drinks"],
         paras=[
             ("h", "1. Executive summary"),
             ("p", "This readout sets out a three-year growth strategy for the client in the North America premium consumer market, a $48B category growing 9% annually. The recommended plan targets $612M of revenue by FY27 at a 47% gross margin and is projected to deliver a 22% internal rate of return. Prepared by Priya Nair and Dana Whitfield, 12 June 2026."),
             ("h", "2. Where to play"),
             ("p", "We recommend prioritizing the premium snacking and functional-wellness segments, where the client holds a right-to-win, and de-prioritizing the declining value tier. The premium segment is expanding at 9% annually versus 3% for the broader category, and the top five accounts should be held under 38% concentration to limit revenue risk as the business scales."),
             ("h", "3. How to win"),
             ("p", "The client should compete on brand and product innovation rather than price, taking measured share from Summit Provisions and Evergreen Drinks. Three sequential growth horizons target $85M of incremental revenue: horizon one scales the core in grocery and club, horizon two extends into functional wellness, and horizon three evaluates adjacent categories."),
             ("h", "4. Route to market"),
             ("p", "Grocery remains the anchor channel at 61% of volume, with club at 24% and e-commerce at 15% and rising. The direct-to-consumer channel is the priority investment, targeting 12% of revenue by FY27 at a materially higher contribution margin, funded by a 300 bps reallocation from trade promotion into brand and digital."),
             ("h", "5. Investment case"),
             ("p", "The plan requires $120M of cumulative investment over three years, weighted toward brand building and DTC infrastructure. On the base case it delivers a 22% internal rate of return and reaches run-rate profitability in year two. Downside sensitivities model a 300 bps demand shortfall and a 150 bps input-cost increase."),
             ("h", "6. Operating model and capability"),
             ("p", "Delivering the plan requires a strengthened revenue-growth-management capability, a consumer-insights engine, and a category-management partnership with the top three retail accounts. We recommend a small central growth office reporting to the Chief Commercial Officer, with clear decision rights over pricing, promotion, and assortment."),
             ("h", "7. Governance and cadence"),
             ("p", "A monthly growth council chaired by the CCO tracks the value-capture baseline, with a quarterly stage-gate before each horizon. Each initiative carries a named owner, a value target, and a leading-indicator dashboard, so the plan is managed against outcomes rather than activity."),
             ("h", "8. Key risks and next steps"),
             ("p", "The principal risks are competitive response from Summit Provisions, execution capacity in the DTC build, and input-cost inflation, each with a named mitigation. We recommend board approval of horizon-one funding and a stage-gate review before horizon two, with a go/no-go decision checkpoint by Q4 2026."),
             ("h", "9. Market context and demand drivers"),
             ("p", "Category demand is driven by premiumization, health and wellness, and a shift to smaller, more frequent baskets. The premium tier now represents 31% of category value and is growing at 9% annually, while private label has plateaued at 18% share. We expect these drivers to persist through the plan window, supported by demographic tailwinds in the 25-44 cohort that over-indexes on premium purchases."),
             ("h", "10. Consumer segmentation and target cohorts"),
             ("p", "We identify three priority cohorts that together represent $4.2B of addressable spend: aspirational young families, health-focused professionals, and premium empty-nesters. The client's brand equity is strongest with health-focused professionals, where unaided awareness reaches 34% against Summit Provisions at 21%. The plan concentrates 60% of brand investment against these three cohorts and retires spend against low-conversion audiences."),
             ("h", "11. Brand and portfolio architecture"),
             ("p", "The recommended architecture leads with a premium masterbrand, supported by two functional sub-brands and a disciplined tail of 40 SKUs, down from 71 today. Rationalizing the tail releases $6M of complexity cost and improves shelf productivity by an estimated 12%. Nine planned innovations over three years extend the masterbrand into functional wellness without diluting the premium position."),
             ("h", "12. Pricing and revenue-growth management"),
             ("p", "A revenue-growth-management reset moves the client from cost-plus to value-based pricing, targeting 300 bps of net price realization over the plan. Trade-promotion efficiency is currently 48%; tightening the calendar and shifting to fewer, deeper events lifts efficiency toward 60%. The RGM capability is the single highest-return investment in the plan, funding roughly a third of the brand build."),
             ("h", "13. Digital and direct-to-consumer build-out"),
             ("p", "Direct-to-consumer is targeted to reach 12% of revenue by FY27 from 6% today, at a contribution margin roughly 900 bps above the grocery channel. The build requires a subscription platform, a first-party data foundation, and a fulfilment partnership, at a one-time cost of $22M. DTC also serves as an innovation test-bed, shortening the launch-to-scale cycle from 18 months to under 9."),
             ("h", "14. Financial projections by year"),
             ("p", "Revenue grows from $472M today to $520M in FY25, $565M in FY26, and $612M in FY27, a 9% CAGR. Gross margin expands 210 bps to 47% as mix shifts to premium and DTC, and EBITDA margin reaches 19% by the final year. Cumulative free cash flow over the plan is $148M after the $120M investment, clearing the client's 15% hurdle rate comfortably."),
             ("h", "15. Value-creation summary and board ask"),
             ("p", "The plan creates an estimated $310M of incremental enterprise value at the client's current 7.7x EBITDA multiple. We ask the board to approve horizon-one funding of $48.0M, appoint the growth-office leadership, and commit to the quarterly stage-gate cadence. A go/no-go review before horizon two is scheduled for Q4 2026, with clear leading indicators defined for each initiative."),
             ("t", "Reusable takeaway: a where-to-play / how-to-win growth-strategy structure for consumer-goods market entry — the framework carries over, the client's specific figures do not."),
         ],
         chart=("Revenue by segment", "$M", [("Snacks", 480), ("Wellness", 360), ("Frozen", 250), ("Dairy", 150)])),

    dict(kind="document", title="Operating Model Design", tag="CONFIDENTIAL · TIER 2",
         label="Engagement report",
         client="Brightline Consumer Brands", people=["Helen Marchetti", "Tomas Vidal", "Aisha Bello"],
         orgs=["Northwind Retail"],
         paras=[
             ("h", "1. Purpose and scope"),
             ("p", "This report sets out the recommended operating model for the client's North America entry. It covers organization design, the governance cadence, the technology backbone, and the investment envelope agreed with the client sponsor. Prepared for Chief Strategy Officer Helen Marchetti; finance lead Tomas Vidal; program lead Aisha Bello. Issued 3 February 2026."),
             ("h", "2. Design principles"),
             ("p", "Five principles anchor the design: clear end-to-end accountability, decisions taken at the lowest capable level, a lean center focused on standards and shared services, capability built in-house where it is a source of advantage, and a governance model that manages against outcomes. Each principle is translated into a concrete organizational choice in the sections that follow."),
             ("h", "3. Organization structure"),
             ("p", "We recommend a category-led structure with three P&L-owning business units supported by shared commercial, supply-chain, and finance functions. The three-year plan assumes a capital commitment of $48.0M with a projected payback inside 26 months at the base case. Spans and layers are set at a maximum of seven layers from the CEO to the front line."),
             ("h", "4. Roles and decision rights"),
             ("p", "A RACI across the top forty decisions removes the current ambiguity between the center and the units. Pricing and promotion move to the units within a centrally set guardrail; brand architecture and capital allocation stay central. The change reduces the number of decisions requiring executive-committee sign-off by roughly 40%."),
             ("h", "5. Technology and data"),
             ("p", "The target platform consolidates three ERP instances onto one, with a single customer and product master and a governed analytics layer. A phased data-migration plan de-risks the cutover, and a lakehouse foundation supports the revenue-growth-management use cases without a separate warehouse build."),
             ("h", "6. Cost and investment"),
             ("p", "The redesign is broadly cost-neutral in year one and delivers a net $12.5M annual saving from year two, after $18.0M of one-time investment in systems, severance, and change. Savings come from delayering, shared-service consolidation, and procurement leverage across the consolidated units."),
             ("h", "7. People and change"),
             ("p", "The transition affects roughly 220 roles, of which 40 are net new capability hires and 60 are redeployed. A structured selection process, a retention plan for critical talent, and a 90-day communications cadence manage the people risk, which the report identifies as the single largest threat to the timeline."),
             ("h", "8. Implementation roadmap"),
             ("p", "Implementation runs over four quarters: design sign-off and leadership appointments in Q1, shared-service stand-up in Q2, unit go-live in Q3, and stabilization in Q4. A program management office tracks 120 milestones against the value-capture baseline, escalating any red milestone within one week."),
             ("h", "9. Current-state assessment"),
             ("p", "The current operating model carries eleven layers between the CEO and the front line, duplicated commercial functions across regions, and unclear ownership of pricing. Decision latency averages 6 weeks for cross-functional choices, and 40% of executive-committee agenda time is spent on decisions that should sit two levels down. These findings, validated with Chief Strategy Officer Helen Marchetti, frame the redesign priorities."),
             ("h", "10. Shared-services design"),
             ("p", "Finance, HR operations, procurement, and analytics consolidate into a shared-services organization serving all three units. The design targets a 25% efficiency gain against today's fragmented functions, worth $7.5M annually at steady state. Service-level agreements and a light chargeback model preserve unit accountability while capturing scale."),
             ("h", "11. Governance and decision forums"),
             ("p", "Three standing forums replace the current fourteen committees: an executive committee for strategy and capital, an operating review for performance, and a talent council for key appointments. Each forum has a defined charter, membership, and decision-rights boundary, reducing meeting load by an estimated 30%. Tomas Vidal owns the transition of the finance-related forums."),
             ("h", "12. Performance management and KPIs"),
             ("p", "A single performance scorecard cascades from enterprise objectives to unit and function KPIs, with no more than seven measures per level. Incentives are re-based to reward cross-unit value creation, correcting today's siloed metrics. The scorecard is reviewed monthly in the operating review and reset annually in the planning cycle."),
             ("h", "13. Risk and controls"),
             ("p", "The redesign preserves segregation of duties and strengthens controls over pricing and trade spend, the two areas flagged in the last internal audit. A RACI for financial controls is embedded in the shared-services design, and a 90-day stabilization period runs parallel controls before the old structure is retired. Program lead Aisha Bello owns the controls-transition checklist."),
             ("h", "14. Sequencing and dependencies"),
             ("p", "The critical path runs through the ERP consolidation, which gates the shared-services go-live. Leadership appointments must complete before unit design is finalized, and the data-migration dress rehearsal must pass before any cutover. The plan holds a four-week contingency against the highest-risk dependency, the ERP cutover."),
             ("h", "15. Financial summary and approval"),
             ("p", "The redesign requires $18.0M of one-time investment and delivers $12.5M of recurring annual saving from year two, a payback inside 26 months. Net enterprise value created is estimated at $95M over five years. We recommend the executive committee approve the design, the investment, and the appointment of the transition leadership at the 3 February 2026 review."),
             ("t", "Reusable takeaway: an operating-model design and value-capture framework — the structure and roadmap carry over; the client's cost figures are removed."),
         ],
         chart=("Annual saving by lever", "$M", [("Delayering", 4.5), ("Shared svc", 5.0), ("Procurement", 3.0)])),

    dict(kind="contract", title="Statement of Work", tag="CONTRACT · TIER 2",
         label="Master services agreement — Schedule A",
         client="Brightline Consumer Brands", people=["Helen Marchetti", "Robert Castellano", "Dana Whitfield"],
         orgs=["Meridian Advisory"],
         paras=[
             ("h", "1. Parties and background"),
             ("p", "This Statement of Work is entered into between Meridian Advisory and the client under the Master Services Agreement dated 9 January 2026. It sets out the services, fees, and terms for the strategy and operating-model engagement described below. The client contact is Chief Strategy Officer Helen Marchetti."),
             ("h", "2. Services"),
             ("p", "Meridian will deliver three phases: a market and growth-strategy assessment, an operating-model design, and an implementation-readiness review. Each phase concludes with a defined deliverable and a client decision point. Services begin on the Effective Date and continue for nine months unless extended by written change order."),
             ("h", "3. Fees"),
             ("p", "Total professional fees of $1,250,000 are billed monthly in arrears against a blended rate card of $4,200 per day. Expenses are capped at 8% of fees and billed at cost. A 10% holdback on each invoice is released on acceptance of the final deliverable."),
             ("h", "4. Payment terms"),
             ("p", "Invoices are payable within 30 days of receipt. Late amounts accrue interest at 1.5% per month. The client's billing contact is accounts payable, and the authorised signatory for change orders is General Counsel Robert Castellano."),
             ("h", "5. Responsibilities and dependencies"),
             ("p", "The client will provide timely access to data, systems, and decision-makers, and will nominate a single accountable sponsor for the engagement. Meridian's estimates assume no more than a two-week delay in aggregate across client dependencies; material delays beyond that are handled by change order."),
             ("h", "6. Confidentiality and data"),
             ("p", "Each party protects the other's confidential information and processes personal data only as needed to deliver the services. All client data is held within governed, access-controlled environments and returned or destroyed at the end of the engagement on written request."),
             ("h", "7. Intellectual property"),
             ("p", "Deliverables prepared for the client are owned by the client on payment; Meridian retains ownership of its pre-existing methods, frameworks, and tools, and grants the client a perpetual licence to use them within the deliverables. Anonymized, generalized know-how may be reused across engagements."),
             ("h", "8. Term, termination, and signatures"),
             ("p", "Either party may terminate for convenience on 30 days' written notice, with fees due for services performed to the termination date. This Schedule is executed by Senior Partner Dana Whitfield for Meridian Advisory and by General Counsel Robert Castellano for the client, effective 21 March 2026."),
             ("h", "9. Scope exclusions"),
             ("p", "This Statement of Work excludes software implementation, change-management delivery beyond the readiness review, and any work in jurisdictions outside North America. Regulatory filings, tax advice, and audit services are expressly out of scope and, if required, are contracted separately. Any expansion of scope is handled under the change-control clause below."),
             ("h", "10. Change control"),
             ("p", "Either party may request a change in writing; Meridian will assess the impact on schedule and fees within five business days. No change is effective until countersigned by authorised representatives of both parties. Approved changes are appended to this Schedule and billed at the rate card in Section 3, at $4,200 per day."),
             ("h", "11. Warranties and limitation of liability"),
             ("p", "Meridian warrants that services will be performed with reasonable skill and care by suitably qualified personnel. Except for confidentiality breaches and gross negligence, each party's aggregate liability is capped at the fees paid under this Schedule, $1,250,000. Neither party is liable for indirect or consequential loss."),
             ("h", "12. Data protection and security obligations"),
             ("p", "Meridian processes personal data only on the client's documented instructions and maintains technical and organizational measures appropriate to the risk. All client data is held within governed, access-controlled environments, encrypted in transit and at rest. A data-processing addendum, executed 9 January 2026, governs cross-border transfers and sub-processor approvals."),
             ("h", "13. Subcontracting and key personnel"),
             ("p", "Meridian may engage approved subcontractors but remains responsible for their performance. The client has approved the named key personnel, and Meridian will not replace them without consent except for illness or departure. The engagement partner is Senior Partner Dana Whitfield, and the client relationship is governed by the sponsor, Helen Marchetti."),
             ("h", "14. Dispute resolution and governing law"),
             ("p", "The parties will attempt to resolve disputes through good-faith escalation to senior sponsors within fifteen business days before pursuing other remedies. This Schedule is governed by the laws of the State of New York, and the parties submit to the exclusive jurisdiction of its courts. The Master Services Agreement dated 9 January 2026 prevails in the event of conflict."),
             ("h", "15. Acceptance and deliverables schedule"),
             ("p", "Each phase deliverable is deemed accepted if the client does not provide written objection within ten business days of submission. The three deliverables — the strategy assessment, the operating-model design, and the readiness review — are due at months three, six, and nine respectively. Final acceptance releases the 10% holdback and closes the engagement, authorised by Robert Castellano."),
             ("h", "16. Insurance and indemnities"),
             ("p", "Meridian maintains professional-indemnity cover of $10M and commercial general liability of $5M for the duration of this Schedule. Each party indemnifies the other against third-party claims arising from its own breach of confidentiality or infringement of intellectual-property rights. Certificates of insurance are available to the client on request."),
             ("h", "17. Force majeure"),
             ("p", "Neither party is liable for delay or failure caused by events beyond its reasonable control, including natural disaster, industrial action, or failure of public infrastructure. The affected party will notify the other promptly and use reasonable efforts to mitigate. If a force-majeure event continues beyond 60 days, either party may terminate the affected work on written notice."),
             ("h", "18. Entire agreement and notices"),
             ("p", "This Schedule, together with the Master Services Agreement dated 9 January 2026, constitutes the entire agreement between the parties on its subject and supersedes prior discussions. Amendments must be in writing and signed by both parties. Formal notices are delivered to the authorised representatives, Dana Whitfield for Meridian and Robert Castellano for the client."),
             ("t", "Reusable takeaway: a Statement-of-Work structure and standard commercial terms — the clauses carry over; the client's fees and signatories are removed."),
         ],
         chart=("Fees by phase", "$K", [("Assess", 380), ("Design", 520), ("Readiness", 350)])),

    dict(kind="invoice", title="Fees & Billing Pack", tag="FINANCE · TIER 2",
         label="Invoice + supporting schedule",
         client="Brightline Consumer Brands", people=["Helen Marchetti", "Tomas Vidal"],
         orgs=["Meridian Advisory"],
         paras=[
             ("h", "1. Invoice summary"),
             ("p", "Invoice MA-2026-0488 is issued to the client for strategy advisory services rendered in the period. The total amount due is $252,000, payable within 30 days to Meridian Advisory. Billing contact: Chief Strategy Officer Helen Marchetti; purchase order BL-INT-4471."),
             ("h", "2. Line items"),
             ("p", "Strategy advisory Phase 1 covers 30 days at $4,200 per day for $126,000; the market-model build covers 12 days for $50,400; and the operating-model design covers 18 days for $75,600. The subtotal is $252,000 with no tax applicable to cross-border professional services in this period."),
             ("h", "3. Rate card and basis"),
             ("p", "Fees are billed against the blended rate card agreed in the Statement of Work at $4,200 per day. Partner time is billed at $6,800 per day and manager time at $4,200 per day; the blended rate reflects the actual mix of seniority on the engagement this period."),
             ("h", "4. Expenses"),
             ("p", "Reimbursable expenses this period total $9,400, within the 8% cap, comprising travel of $6,100 and data-subscription costs of $3,300. Itemized receipts are attached in the expense schedule and billed at cost with no markup."),
             ("h", "5. Payment instructions"),
             ("p", "Remit to Meridian Advisory, account 8841-220-03, IBAN GB29 NWBK 6016 1331 9268 19. Please quote the invoice number MA-2026-0488 with payment. Queries should be directed to the engagement finance lead, Tomas Vidal."),
             ("h", "6. Aged balance"),
             ("p", "The client's aged balance is current, with the prior invoice MA-2026-0402 of $198,000 settled on 14 February 2026. No amounts are past due, and the 10% holdback of $28,000 will be released on acceptance of the final deliverable."),
             ("h", "7. Terms"),
             ("p", "Payment is due within 30 days of the invoice date. Late amounts accrue interest at 1.5% per month. This invoice is issued under the Master Services Agreement dated 9 January 2026 and is subject to its terms."),
             ("h", "8. Time detail by consultant"),
             ("p", "Partner time totals 6 days at $6,800 per day; two managers contribute 44 days at $4,200 per day; and an analyst contributes 10 days at $2,100 per day. The blended effective rate for the period is $4,200 per day across 60 billed days. Timesheets are approved by the engagement finance lead, Tomas Vidal, and reconciled to the project plan weekly."),
             ("h", "9. Expense detail"),
             ("p", "Travel expenses of $6,100 cover four client-site visits, booked in economy in line with the client's travel policy. Data-subscription costs of $3,300 cover the syndicated retail panel used in the market model. All expenses are billed at cost with itemized receipts attached, within the 8% cap agreed in the Statement of Work."),
             ("h", "10. Purchase-order reconciliation"),
             ("p", "This invoice draws against purchase order BL-INT-4471, which carries an approved value of $1,250,000. Cumulative billing to date, including this invoice, is $450,000, leaving $800,000 of PO headroom. The client's procurement contact has confirmed the PO remains open through the engagement term."),
             ("h", "11. Tax treatment"),
             ("p", "Cross-border professional services in this period are zero-rated for value-added tax under the applicable treaty, so no tax is added to the $252,000 total. Should the client's tax status change, Meridian will re-issue with the correct treatment. Withholding, if any, is the client's responsibility and does not reduce the amount due to Meridian."),
             ("h", "12. Holdback and retention schedule"),
             ("p", "A 10% holdback of $28,000 is retained against each invoice pending acceptance of the final deliverable. The cumulative holdback balance is $45,000 as of this invoice. The full balance is released within 30 days of final acceptance, expected in the month following the readiness review."),
             ("h", "13. Cumulative fees to date"),
             ("p", "Including this invoice, cumulative professional fees are $450,000 against the $1,250,000 engagement value, or 36% of the total. Cumulative expenses are $21,400, within the running 8% cap. The engagement remains on budget, with finance lead Tomas Vidal confirming no forecast overrun."),
             ("h", "14. Remittance and contact summary"),
             ("p", "Please remit $252,000 within 30 days to Meridian Advisory, account 8841-220-03, IBAN GB29 NWBK 6016 1331 9268 19, quoting invoice MA-2026-0488. Billing queries should be directed to the client sponsor, Helen Marchetti, or the engagement finance lead. This invoice is issued under the Master Services Agreement dated 9 January 2026."),
             ("h", "15. Dispute and adjustment process"),
             ("p", "Any queried line item should be raised within 15 days of the invoice date, and undisputed amounts remain payable in the meantime. Meridian will investigate and issue a credit or adjustment note within 10 business days of a validated query. Adjustments are reconciled against purchase order BL-INT-4471 and reflected on the next statement."),
             ("h", "16. Payment methods accepted"),
             ("p", "Payment is accepted by bank transfer to the account shown above; card payment is available for amounts under $25,000 subject to a processing fee. Please remit the full $252,000 in a single transfer where possible, quoting invoice MA-2026-0488. Partial payments are applied oldest-invoice-first across the account."),
             ("h", "17. Statement of account"),
             ("p", "As of the invoice date the account shows $450,000 billed, $198,000 paid, and $252,000 now due, with a $45,000 holdback retained. The next invoice is scheduled for the following month on the same cycle. A full statement of account is available from the engagement finance lead, Tomas Vidal."),
             ("t", "Reusable takeaway: an invoice and billing-schedule structure — the layout carries over; the client's amounts, account numbers, and contacts are removed."),
         ],
         chart=("Amount by line item", "$K", [("Phase 1", 126), ("Model", 50), ("Op model", 76)])),

    dict(kind="spreadsheet", title="Market Sizing & Growth Model", tag="INTERNAL · TIER 1",
         label="Model workbook — read-out",
         client="Brightline Consumer Brands", people=["Tomas Vidal", "Priya Nair"],
         orgs=["Summit Provisions"],
         paras=[
             ("h", "1. Model purpose"),
             ("p", "This workbook sizes the client's addressable market and models the revenue impact of the recommended growth plan across five segments. It is a driver-based model: volume, price, and share assumptions flow to revenue, and revenue less cost-to-serve flows to contribution. Model owner Tomas Vidal; reviewed by Priya Nair."),
             ("h", "2. Market sizing"),
             ("p", "Total addressable market across the five segments is $13.6B, with a serviceable available market of $5.6B and a serviceable obtainable market of $1.36B over the plan window. Snacks is the largest segment at $4,800M TAM, followed by beverages at $3,600M and frozen at $2,500M."),
             ("h", "3. Share and growth assumptions"),
             ("p", "The base case assumes the client grows share from 8% to 11% in snacks, holds share in beverages, and exits the lowest-margin dairy line. Category CAGRs range from 3.0% in dairy to 9.2% in snacks. Each assumption is sourced and flagged, and a data-quality note records the confidence level."),
             ("h", "4. Revenue build"),
             ("p", "The revenue build reaches $612M by FY27 on the base case, a 9% CAGR from the current $472M. The bridge decomposes growth into $84M from share gain, $46M from category growth, and $10M from price, net of a $12M planned exit of the value tier."),
             ("h", "5. Cost-to-serve and contribution"),
             ("p", "Contribution margin improves 210 bps over the plan as mix shifts to premium and DTC. Cost-to-serve is modeled at the channel level, with DTC carrying higher fulfilment cost but a materially higher gross margin, netting to a favourable contribution per unit."),
             ("h", "6. Sensitivities"),
             ("p", "A tornado analysis ranks the value drivers: share gain in snacks, DTC penetration, and input-cost inflation dominate the outcome. A 150 bps miss on snacks share reduces FY27 revenue by roughly $28M; a 300 bps input-cost increase reduces contribution by roughly $18M."),
             ("h", "7. Scenarios"),
             ("p", "Three scenarios frame the decision: a base case at $612M, an upside at $690M assuming faster DTC adoption, and a downside at $548M assuming competitive share loss to Summit Provisions. The plan is robust to the downside, still clearing the investment hurdle at a 16% internal rate of return."),
             ("h", "8. Assumptions register"),
             ("p", "The model's twelve key assumptions are logged in a register with an owner, a source, and a confidence rating. The highest-sensitivity assumptions — snacks share reaching 11% and DTC reaching 12% of revenue — are rated medium confidence and flagged for validation. Model owner Tomas Vidal reviews the register at each planning checkpoint."),
             ("h", "9. Data sources and quality"),
             ("p", "Inputs draw on three years of client shipment data, a syndicated retail panel, and an internal cost-to-serve extract. Each source carries a quality note; the retail panel is rated high, while the cost-to-serve extract is rated medium pending a finance reconciliation. Reviewer Priya Nair signs off the data-quality section before the model is used in the readout."),
             ("h", "10. Segment detail — snacks"),
             ("p", "Snacks carries a $4,800M TAM, a $2,100M SAM, and a $480M SOM at the target 11% share. The build assumes 6% volume growth and 3% price growth, net of a 1% mix effect. Snacks contributes $84M of the plan's incremental revenue, the single largest source, and is the most sensitive line in the model."),
             ("h", "11. Segment detail — beverages and frozen"),
             ("p", "Beverages carries a $3,600M TAM and a $360M SOM at a held 8% share, contributing stable rather than growth revenue. Frozen carries a $2,500M TAM and a $250M SOM at 5% share, with modest 4.1% category growth. Together the two segments provide the cash base that funds the snacks and DTC investment."),
             ("h", "12. Channel economics"),
             ("p", "The model computes contribution by channel: grocery at a 42% gross margin, club at 38%, and DTC at 51% before fulfilment. After channel cost-to-serve, DTC still leads on contribution per unit, justifying the channel-shift strategy. A 300 bps reallocation of trade spend from grocery to DTC is modeled with a two-quarter lag."),
             ("h", "13. Investment and returns"),
             ("p", "The plan absorbs $120M of cumulative investment and returns a 22% internal rate of return on the base case, falling to 16% on the downside and rising to 28% on the upside. Payback is inside 30 months across all three scenarios. The model's returns are most sensitive to snacks share and DTC penetration, per the tornado analysis."),
             ("h", "14. Model governance and versioning"),
             ("p", "The workbook is version-controlled, with a change log recording every assumption update and its author. Circular references are disabled, inputs are colour-coded, and outputs are locked to prevent accidental edits. The current version, reviewed by Priya Nair on 14 March 2026, is the single source of truth for the readout."),
             ("h", "15. Output tabs and structure"),
             ("p", "The workbook is organized into an inputs tab, a driver tab, five segment tabs, and a summary tab feeding the readout charts. Named ranges connect the driver assumptions to every downstream calculation, so a single change propagates cleanly. The summary tab is the only sheet exported to the deck, holding the $612M revenue build and the returns bridge."),
             ("h", "16. Reconciliation to finance"),
             ("p", "The current-year base of $472M is reconciled to the finance actuals within a 0.5% tolerance before any projection is trusted. A reconciliation tab documents the bridge between the model's revenue definition and the statutory figures. Reviewer Priya Nair signs off the reconciliation at each planning checkpoint."),
             ("h", "17. Known limitations"),
             ("p", "The model does not capture competitive price response beyond a first-order assumption, and it treats input-cost inflation as a single blended rate. These limitations are documented so the reader interprets the 22% internal rate of return with the right caveats. A future version will add an explicit competitor-response module and a commodity-level cost build."),
             ("t", "Reusable takeaway: a driver-based market-sizing and scenario model — the structure and driver tree carry over; the client's figures and share positions are removed."),
         ],
         chart=("SOM by segment", "$M", [("Snacks", 480), ("Bev", 360), ("Frozen", 250), ("Dairy", 150)])),

    dict(kind="microsite", title="Consumer Goods Growth Playbook", tag="KNOWLEDGE · TIER 1",
         label="Practice microsite",
         client="Brightline Consumer Brands", people=["Aisha Bello", "Helen Marchetti"],
         orgs=["Meridian Advisory"],
         paras=[
             ("h", "1. About this playbook"),
             ("p", "This microsite is a reusable framework for consumer-goods market-entry and growth engagements, maintained by the Strategy practice. It distills the approach used across recent engagements into a repeatable set of modules, tools, and client-ready templates. Maintained by Aisha Bello; sponsor Helen Marchetti."),
             ("h", "2. Module one — market sizing"),
             ("p", "The market-sizing module provides a driver-based model, a sourcing checklist, and a data-quality rubric. A worked example based on a recent engagement lifted projected share to 11% within the plan window and is included as a reference, with the client's specific figures generalized."),
             ("h", "3. Module two — competitive map"),
             ("p", "The competitive-map module frames rivals on two axes — breadth of range and price position — and provides a share-of-shelf tracker. It helps teams identify where a client holds a right-to-win and where a competitor such as Summit Provisions is most exposed to a targeted attack."),
             ("h", "4. Module three — operating model"),
             ("p", "The operating-model module carries the standard organization archetypes, a decision-rights RACI template, and a delayering calculator. Teams use it to translate a growth strategy into the structure, roles, and governance needed to deliver it."),
             ("h", "5. Tools and templates"),
             ("p", "The site hosts twelve downloadable tools, including the growth model, the value-capture tracker, and the readout template. Each is versioned, owned, and reviewed on a quarterly cadence, so teams always start from the current best version rather than a stale copy."),
             ("h", "6. Case examples"),
             ("p", "Six anonymized case examples show the framework applied end to end, each with the client name and figures removed. The deal sizes range from $1.25M to $4.2M, and every example links to the reusable artefacts it produced so a new team can start from proven material."),
             ("h", "7. How to use and contribute"),
             ("p", "Teams should start each engagement from the playbook, tailor the modules to the client context, and contribute anonymized improvements back at close. A short governance note explains what may be reused, what must be generalized, and how to submit a new template for review."),
             ("h", "8. Module four — pricing and RGM"),
             ("p", "The pricing module carries a value-based pricing toolkit, a promotion-efficiency calculator, and a price-pack-architecture template. A worked example shows 300 bps of net price realization achieved without volume loss. The module links to the growth model so pricing assumptions flow straight into the revenue build."),
             ("h", "9. Module five — route to market"),
             ("p", "The route-to-market module compares channel economics and provides a channel-shift planner. It draws on benchmarks across grocery, club, and DTC, with contribution margins ranging from 38% to 51%. Teams use it to build the funding case for a DTC investment, as in the reference engagement's $22M build."),
             ("h", "10. Module six — value capture"),
             ("p", "The value-capture module provides the tracker, the cadence templates, and the leading-indicator library used to manage a launch. It encodes the weekly-cadence discipline that separates realized value from planned value. The tracker is the most-downloaded tool on the site, with 260 downloads this quarter."),
             ("h", "11. Accelerators and tooling"),
             ("p", "The site hosts accelerators that shorten common tasks: a market-model starter, a competitor-map builder, and an automated readout generator. Each accelerator is maintained by a named owner and carries a short how-to guide. Sponsor Helen Marchetti reviews the accelerator roadmap quarterly."),
             ("h", "12. Training and certification"),
             ("p", "A short certification path — three modules and a case assessment — qualifies consultants to lead a growth engagement using the playbook. Roughly 120 practitioners are certified to date, with a target of 200 by year end. Certification ensures the framework is applied consistently and that anonymization standards are understood before client work begins."),
             ("h", "13. Contribution and review process"),
             ("p", "Teams contribute anonymized improvements at engagement close through a lightweight submission form. A monthly review board, chaired by Aisha Bello, curates contributions and retires stale material. Every asset carries an owner and a review date, so the playbook stays current rather than accreting."),
             ("h", "14. Metrics and adoption"),
             ("p", "Adoption is tracked by module downloads, engagements started from the playbook, and contributions returned. This quarter the site recorded 790 tool downloads and 14 engagements started from a template. The governance note sets a target of 90% of new engagements starting from the playbook by FY27."),
             ("h", "15. Access and permissions"),
             ("p", "The playbook is open to all practice members, while client-example artefacts carry tiered access controlled by the knowledge platform. Anonymized templates are unrestricted; anything referencing an engagement is gated and logged. Sponsor Helen Marchetti approves any elevation of access beyond the default."),
             ("h", "16. Roadmap"),
             ("p", "The next release adds a pricing-analytics accelerator, two new case examples, and a refreshed readout template. The roadmap is reviewed quarterly and prioritized by practitioner demand, measured through the 790 downloads recorded this quarter. Contributions from live engagements feed directly into the backlog."),
             ("h", "17. Support and feedback"),
             ("p", "Each module lists a named owner who answers questions and reviews improvement requests. A feedback form routes suggestions to the monthly review board chaired by Aisha Bello. Response time on a support request averages under two business days."),
             ("t", "Reusable takeaway: a knowledge-microsite structure for a practice playbook — the modules and governance carry over; client names and deal sizes are removed."),
         ],
         chart=("Tool downloads by module", "n", [("Sizing", 320), ("Comp map", 210), ("Op model", 260)])),

    dict(kind="notebook", title="Growth Model — Analysis Notebook", tag="INTERNAL · TIER 1",
         label="Analytics notebook write-up",
         client="Brightline Consumer Brands", people=["Tomas Vidal", "Priya Nair"],
         orgs=["Meridian Advisory"],
         paras=[
             ("h", "1. Overview"),
             ("p", "This notebook documents the analysis behind the growth model for the client engagement. It loads the revenue and share data, builds the segment-level projections, and produces the charts used in the final readout. Author Tomas Vidal; reviewed by Priya Nair, 2 March 2026."),
             ("h", "2. Data sources"),
             ("p", "The analysis draws on the client's shipment data, a syndicated retail-panel feed, and an internal cost-to-serve extract. Personal and account-identifying fields are handled in a governed environment; the contacts and credentials referenced in early cells are placeholders and must be redacted before any sharing."),
             ("h", "3. Method"),
             ("p", "Segment revenue is projected as volume times price times share, with share modeled by a logistic curve fit to three years of history. The deal value used to scale the investment case is $1.25M, and the rate card of $4,200 per day feeds the cost side of the return calculation."),
             ("h", "4. Key transformations"),
             ("p", "The notebook computes share as SOM over TAM by segment, applies the planned exit of the dairy line, and reconciles the revenue build to the finance actuals within a 0.5% tolerance. Each transformation is unit-tested against a small fixture to guard against silent regressions."),
             ("h", "5. Results"),
             ("p", "On the base case the model projects FY27 revenue of $612M and an 11% share in snacks. The output cell reports projected share by segment — snacks 0.11, beverages 0.08, frozen 0.05 — and a blended deal value of $1.25M for the investment case."),
             ("h", "6. Validation"),
             ("p", "Results are cross-checked against an independent top-down estimate and against the prior year's out-turn. The two methods agree within 3%, and the residual is explained by the planned value-tier exit, which the top-down view does not capture."),
             ("h", "7. Reproducibility and next steps"),
             ("p", "The notebook is parameterized and version-controlled, so the full analysis reruns from raw data in under five minutes. Next steps are to add the upside and downside scenarios as parameters and to schedule a monthly refresh against the finance feed."),
             ("h", "8. Environment and dependencies"),
             ("p", "The notebook runs on a governed cluster with pandas, numpy, and the internal analytics library pinned to fixed versions. Secrets are resolved from a managed scope rather than hard-coded; the api_key and contact strings in the early exploration cells are placeholders that must be redacted before sharing. The environment is reproducible from a single requirements file."),
             ("h", "9. Data ingestion"),
             ("p", "Ingestion reads three sources into governed tables: client shipment data, a syndicated retail panel, and a cost-to-serve extract. Each read is schema-validated and row-counted against an expected range, failing fast on drift. Personal and account-identifying columns are dropped or hashed at ingestion, before any analysis touches the data."),
             ("h", "10. Feature engineering"),
             ("p", "The notebook derives share as SOM over TAM, a three-year moving average of volume, and a price index by segment. Features are computed in a single, tested transformation step and cached to avoid recomputation. A data dictionary documents every derived field and its source column."),
             ("h", "11. Model fit and diagnostics"),
             ("p", "Share is modeled with a logistic curve fit by segment, with diagnostics reporting an R-squared above 0.9 on the snacks series. Residuals are inspected for autocorrelation, and the fit is cross-validated on a held-out year. The diagnostics cell flags any segment where the fit degrades below threshold."),
             ("h", "12. Scenario parameters"),
             ("p", "Three scenarios are parameterized: base, upside, and downside, each a small dictionary of share and penetration assumptions. The base case projects $612M of FY27 revenue; the downside projects $548M. Parameterization lets the analyst rerun any scenario in seconds and keeps assumptions out of the code body."),
             ("h", "13. Output and visualization"),
             ("p", "The final cells produce the charts used in the readout: revenue by segment, projected share, and the value bridge. Outputs are written to a governed table and exported as static images for the deck. The blended deal value of $1.25M and the rate card of $4,200 per day feed the return calculation shown in the last figure."),
             ("h", "14. Testing and continuous integration"),
             ("p", "Each transformation carries a unit test against a small fixture, and the notebook runs end-to-end in continuous integration on every change. A reconciliation test asserts the revenue build matches finance actuals within 0.5%. The pipeline, reviewed by Priya Nair, must pass before results are used in any client-facing material."),
             ("h", "15. Performance and runtime"),
             ("p", "The full analysis runs end-to-end in under five minutes on a single-node cluster, with the segment fits parallelized. Intermediate results are cached so an analyst iterating on one scenario does not recompute the ingestion. Runtime is monitored, and a regression above 20% fails the continuous-integration check."),
             ("h", "16. Data governance and lineage"),
             ("p", "Every table read and written is registered in the catalog, so lineage from raw source to readout chart is fully traceable. Access is governed by the platform's controls, and personal data never leaves the governed environment. The lineage view is the evidence that the $612M projection derives only from approved sources."),
             ("h", "17. Handover and documentation"),
             ("p", "The notebook is documented cell-by-cell with a README describing inputs, parameters, and outputs, so a new analyst can run it unaided. Ownership transfers with a short walkthrough recorded at handover. Reviewer Priya Nair confirms the documentation is current before the notebook is archived for reuse."),
             ("t", "Reusable takeaway: an analysis-notebook structure and driver method — the code pattern carries over; client identifiers, credentials, and deal values are removed."),
         ],
         chart=("Projected share by segment", "%", [("Snacks", 11), ("Bev", 8), ("Frozen", 5)])),

    dict(kind="publication", title="Winning in Consumer Goods", tag="POINT OF VIEW · TIER 1",
         label="Point-of-view article",
         client="Brightline Consumer Brands", people=["Aisha Bello", "Priya Nair"],
         orgs=["Summit Provisions", "Evergreen Drinks"],
         paras=[
             ("h", "1. The premium opportunity"),
             ("p", "Our work with leading consumer-goods players shows three moves that separate winners from the pack in new markets. This article draws on a recent engagement — a $252,000 strategy program that lifted projected share to 11% within the plan window — with the client name and figures generalized. By Aisha Bello and Priya Nair, Strategy practice."),
             ("h", "2. Move one — anchor on a premium segment"),
             ("p", "Winners concentrate on the segments where they hold a genuine right-to-win rather than spreading thin. In our experience the premium tier, growing at 9% against 3% for the category, rewards focus; a disciplined exit of low-margin lines funds the investment and sharpens the brand."),
             ("h", "3. Move two — build the operating model before scaling spend"),
             ("p", "The most common failure mode is pouring marketing spend into a business that cannot execute. Winners stand up the revenue-growth-management capability, the decision rights, and the data backbone first, then scale spend against a model that can convert it into share."),
             ("h", "4. Move three — govern the launch with a weekly cadence"),
             ("p", "A launch managed monthly drifts; a launch managed weekly compounds. Winners run a tight value-capture cadence with named owners and leading indicators, catching a shortfall in weeks rather than quarters and reallocating spend to what is working."),
             ("h", "5. What this means for competitors"),
             ("p", "Incumbents such as Summit Provisions and Evergreen Drinks are most exposed where their range is broad and their price position is soft. A focused challenger that anchors on premium and executes the operating model can take measured share without triggering a destructive price war."),
             ("h", "6. Getting started"),
             ("p", "Leaders should start with an honest right-to-win assessment, a driver-based model of where growth will come from, and a ninety-day plan to stand up the capability. The prize is real: in the engagement behind this article, the plan delivered a 22% internal rate of return on the base case."),
             ("h", "7. Conclusion"),
             ("p", "Winning in consumer goods is less about a single bold bet than about sequencing three disciplined moves. The model comes before the money, and the cadence turns a good strategy into realized share."),
             ("h", "8. The evidence base"),
             ("p", "This point of view draws on more than a dozen consumer-goods engagements over three years, spanning market entry, portfolio reshaping, and channel transformation. Across those engagements, the teams that sequenced the three moves outperformed peers on realized share by roughly 2 to 1. The pattern is consistent enough to treat as a playbook rather than a set of anecdotes."),
             ("h", "9. Case study — premium snacking"),
             ("p", "In one recent engagement, a challenger anchored on premium snacking, exited a low-margin value line, and stood up a revenue-growth-management capability before scaling spend. Within the plan window projected share reached 11%, and the program delivered a 22% internal rate of return. The client name and specific figures are generalized here for confidentiality."),
             ("h", "10. The operating-model imperative"),
             ("p", "Strategy fails at the operating model more often than at the idea. Winners define decision rights, build the data backbone, and staff the growth office before the marketing budget lands. The discipline is unglamorous but decisive: it converts a good plan into share rather than into noise."),
             ("h", "11. Common pitfalls"),
             ("p", "Three pitfalls recur: spreading investment across too many segments, scaling spend ahead of capability, and governing the launch too loosely. Each is avoidable with the discipline described above. The most expensive is the second, where premature spend inflates cost without moving share."),
             ("h", "12. Metrics that matter"),
             ("p", "Leaders should track a short set of leading indicators — share of premium shelf, DTC repeat rate, and promotion efficiency — rather than lagging revenue alone. These indicators move weeks before revenue and let a team correct course early. In our experience, a weekly review of five leading indicators beats a monthly review of fifty."),
             ("h", "13. A ninety-day starting plan"),
             ("p", "The first ninety days should deliver a right-to-win assessment, a driver-based growth model, and a staffed growth office with clear decision rights. This foundation de-risks the larger investment that follows and builds executive confidence. Leaders who complete it enter the scaling phase with a model that can absorb spend."),
             ("h", "14. About the authors"),
             ("p", "Aisha Bello and Priya Nair lead consumer-goods growth work in the Strategy practice, with a combined two decades advising premium brands on market entry and portfolio strategy. They can be reached through the practice's knowledge microsite. The views here are generalized from client work and contain no confidential client information."),
             ("h", "15. Further reading"),
             ("p", "Readers who want to go deeper can consult the practice's consumer-goods growth playbook, which turns the three moves into modules, tools, and templates. The market-sizing and value-capture modules are the natural starting points. Each links to anonymized case examples with deal sizes ranging from $1.25M to $4.2M."),
             ("h", "16. Acknowledgements"),
             ("p", "The authors thank the engagement teams whose work informed this article, and the sponsors who agreed to share generalized results. All client-identifying detail has been removed in line with the practice's anonymization standards. Any remaining figures are illustrative and generalized from real work."),
             ("h", "17. Related insights"),
             ("p", "This article is the first in a short series on winning in consumer goods; forthcoming pieces cover pricing and revenue-growth management and the economics of direct-to-consumer. Together they expand on the 22% internal rate of return achieved in the reference engagement. The series is published through the practice's knowledge microsite."),
             ("t", "Reusable takeaway: a point-of-view article structure — the argument and evidence carry over; the client name and deal figures are removed."),
         ],
         chart=("Share lift over plan", "%", [("Y1", 3), ("Y2", 7), ("Y3", 11)])),
]


# Fixed page geometry — uniform US-Letter-proportioned pages (8.5 × 11) so the
# in-app viewer pages through the doc like a real PDF, one page image per page.
PAGE_H = round(W * 11 / 8.5)          # 1294 px
FOOTER_TOP = PAGE_H - 52
USABLE_BOTTOM = PAGE_H - 74


def render(doc):
    """Flow the doc's content across as many uniform pages as it needs,
    returning (list-of-page-images, list-of-boxes-with-page)."""
    pages = []
    px_boxes = []

    names = [(doc["client"], "client_name")] + [(p, "person_pii") for p in doc["people"]] \
        + [(o, "client_name") for o in doc["orgs"]]
    names.sort(key=lambda t: -len(t[0]))

    def cur():
        return pages[-1][1]

    def page_no():
        return len(pages)

    def new_page(first):
        canvas = Image.new("RGB", (W, PAGE_H), PAPER)
        dd = ImageDraw.Draw(canvas)
        if first:
            dd.rectangle([0, 0, W, 120], fill=NAVY)
            dd.text((40, 24), "MERIDIAN ADVISORY", font=font(15, True), fill=(150, 170, 190))
            dd.text((40, 50), doc["title"], font=font(28, True), fill=PAPER)
            dd.text((40, 92), doc["label"], font=font(14), fill=(170, 188, 206))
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
            if y + 16 + head_h + 10 + (sum(body.getmetrics()) + 11) > USABLE_BOTTOM:
                y = new_page(False)
            y += 18
            cur().text((40, y), text, font=head, fill=NAVY)
            y += head_h + 12
        else:
            fnt = take if kind == "t" else body
            fill = AMBER if kind == "t" else INK
            line_h = sum(fnt.getmetrics()) + 11
            for line in wrap(cur(), text, fnt, W - 100):
                if y + line_h > USABLE_BOTTOM:
                    y = new_page(False)
                cur().text((50, y), line, font=fnt, fill=fill)
                if kind != "t":
                    box_line(50, y, line, fnt)
                y += line_h
            y += 18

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


def main():
    manifest = {}
    for doc in KINDS:
        imgs, boxes = render(doc)
        for idx, img in enumerate(imgs, start=1):
            img.save(f"{OUT}/{doc['kind']}_p{idx}.png")
        manifest[doc["kind"]] = boxes
        print(f"rendered {doc['kind']:12s} {len(imgs)} page(s) {imgs[0].size}  ({len(boxes)} redaction zones)")

    with open(os.path.abspath(os.path.join(os.path.dirname(__file__), "..",
              "app", "client", "src", "shared", "redactionTemplates.json")), "w") as f:
        json.dump(manifest, f, indent=2)
    print("wrote app/client/src/shared/redactionTemplates.json")

    print("uploading templates to volume via SDK...")
    from databricks.sdk import WorkspaceClient
    w = WorkspaceClient()
    for doc in KINDS:
        n = len([p for p in os.listdir(OUT) if p.startswith(doc["kind"] + "_p")])
        for idx in range(1, n + 1):
            with open(f"{OUT}/{doc['kind']}_p{idx}.png", "rb") as fh:
                w.files.upload(f"{VOL}/{doc['kind']}_p{idx}.png", fh, overwrite=True)
    print("upload ok")


if __name__ == "__main__":
    main()
