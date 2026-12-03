/**
 * Demo engagement seed — synthetic "uploaded" documents that always sit in the
 * Sanitize console's "Uploaded Today" section so the demo has ready material.
 *
 * Two engagements, deliberately DIFFERENT in confidentiality + output type:
 *   • Project Falcon — a classic M&A / due-diligence deal. Tier 3 (Restricted):
 *     heavy client names, executives (PII), valuations/financials, a competitor,
 *     and a deal codename → dual review; reusable output is an M&A/DD framework.
 *   • Project Blue Harbor — a cloud/tech migration. Tier 1 (Internal): system
 *     names, engineer names, lighter financials → lower-touch review; reusable
 *     output is a Migration framework.
 *
 * Each engagement has THREE related docs (assessment / model / plan) so the
 * Generalize stage can combine sibling docs into one framework. Formats are
 * chosen so the CHART-bearing docs (Financial DD, Synergy, Architecture) use the
 * Slides template — whose page image contains a real revenue bar chart with a
 * chart-redaction box — and the text-heavy docs use the Documents template so
 * the Anonymize text view has ~2 pages to scroll. All entities are invented.
 *
 * Re-run at boot + on /api/admin/reset with ON CONFLICT DO UPDATE on the CONTENT
 * columns (title/format/tier/doc_text/…), so edits to this file reach already
 * seeded rows — while lifecycle/review state (review_started_at, redactions,
 * entity_decisions) is preserved so a demo in progress isn't reset.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import { DEMO_BOXES_BY_ID, DEMO_PREVIEW_VERSION } from './demoBoxes.js';

type DemoDoc = {
  id: string;
  title: string;
  contentType: string;
  /** Drives the visual page template. 'Slides' → chart-bearing page image. */
  format: string;
  tier: number;
  practice: string;
  industry: string;
  geography: string;
  engagementName: string;
  authorName: string;
  docText: string;
};

const DEMO_DOCS: DemoDoc[] = [
  // ── Engagement 1: Project Falcon — M&A / Due Diligence (Tier 3) ───────────
  {
    id: 'AST-FALCON-CDD',
    title: 'Project Falcon — Commercial Due Diligence',
    contentType: 'Engagement deliverable',
    format: 'Documents',
    tier: 3,
    practice: 'Deal Advisory',
    industry: 'Consumer Goods',
    geography: 'North America',
    engagementName: 'Project Falcon (Confidential)',
    authorName: 'Marcus Feldman',
    docText: `PROJECT FALCON — COMMERCIAL DUE DILIGENCE (STRICTLY CONFIDENTIAL)
Prepared for Halcyon Foods Group by Marcus Feldman and Elena Rodriguez, 14 March 2026.

1. EXECUTIVE SUMMARY
Halcyon Foods Group is evaluating the acquisition of Cedar Beverage Co., a North American premium non-alcoholic beverage maker headquartered in Austin, Texas. Cedar reported FY25 revenue of $612M, growing at an 11% three-year CAGR, with a gross margin of 47% and an EBITDA margin of 19%. Management, led by CEO James Whitaker and CFO Dana Osei, projects $740M revenue by FY27. Our overall assessment is favorable, subject to the risks in Section 5.

2. MARKET ATTRACTIVENESS
The U.S. premium non-alcoholic beverage segment is expanding at roughly 9% annually, outpacing the broader category at 3%. Cedar competes primarily against Summit Provisions and, to a lesser extent, Evergreen Drinks. Exhibit 3 (revenue-by-segment chart) shows sparkling water at 54% of revenue and rising, a growing functional-wellness line at 22%, and a declining juice line at 24%. Distribution is concentrated in grocery (61%), club (24%), and e-commerce (15%).

3. CUSTOMER & CHANNEL
The top five customers represent 38% of revenue — a concentration risk led by MetroMart (16%) and FreshLine Grocers (9%). Contract reviews show MetroMart's agreement renews in Q3 2027 with a most-favored-nation clause. Net revenue retention with the top 20 accounts is 104%.

4. COMPETITIVE POSITION
Summit Provisions has been discounting aggressively in the club channel, compressing Cedar's promotional margins by an estimated 120 bps over 12 months. Cedar's brand strength and innovation cadence (nine SKUs launched in FY25) remain differentiators.

5. KEY DILIGENCE RISKS
(a) customer concentration; (b) a co-packing dependency with Riverside Bottling expiring December 2027; (c) an unresolved trademark dispute over the "CedarPure" mark; (d) reliance on a single flavor-house supplier. Recommend proceeding to confirmatory diligence with a revised offer band and specific indemnities.`,
  },
  {
    id: 'AST-FALCON-FDD',
    title: 'Project Falcon — Financial & Operational DD',
    contentType: 'Engagement workpaper',
    format: 'Slides',
    tier: 3,
    practice: 'Deal Advisory',
    industry: 'Consumer Goods',
    geography: 'North America',
    engagementName: 'Project Falcon (Confidential)',
    authorName: 'Priya Anand',
    docText: `PROJECT FALCON — FINANCIAL & OPERATIONAL DUE DILIGENCE
Cedar Beverage Co. — prepared by Priya Anand and Robert Klein, 21 March 2026. RESTRICTED.

1. VALUATION
Enterprise value indication: $2.4B, implying 7.7x FY25 EBITDA of $312M and 3.9x revenue. Exhibit 2 (EBITDA bridge — waterfall chart) normalizes $18M of one-off co-packing costs, $6M of owner compensation, and $4M of discontinued-line losses to a run-rate EBITDA of $340M.

2. QUALITY OF EARNINGS
The QoE review flagged $9M of revenue recognized early in FY25 under a bill-and-hold arrangement with MetroMart, and a $22M deferred-tax exposure tied to the Austin facility. Adjusted gross margin is 45.8% after reclassifying freight.

3. WORKING CAPITAL & CASH
Net working capital averaged $74M with a seasonal Q2 peak of $96M. Cash conversion cycle is 61 days. We recommend a peg of $74M with a true-up at close (target signing 30 June 2026).

4. CAPEX & OPERATIONS
Capex has run at 4.1% of sales; the Riverside plant requires an estimated $40M upgrade by 2028 to remove the co-packing dependency. Capacity utilization is 82%.

5. VALUATION SENSITIVITY
Exhibit 4 (sensitivity chart): at a 7.0x–8.5x multiple, equity value ranges $1.9B–$2.7B assuming 3.5x leverage at SOFR+375. A 1x turn moves equity value by ~$310M.

6. RECOMMENDATION
Apply a purchase-price adjustment for the QoE findings, an escrow of $35M against the trademark matter, and a working-capital true-up. Competitor Summit Provisions is rumored to be a second bidder; recommend a disciplined ceiling of 8.2x.`,
  },
  {
    id: 'AST-FALCON-SYN',
    title: 'Project Falcon — Synergy & Integration Thesis',
    contentType: 'Engagement deliverable',
    format: 'Slides',
    tier: 3,
    practice: 'Deal Advisory',
    industry: 'Consumer Goods',
    geography: 'North America',
    engagementName: 'Project Falcon (Confidential)',
    authorName: 'Marcus Feldman',
    docText: `PROJECT FALCON — SYNERGY & INTEGRATION THESIS (BOARD DRAFT)
Halcyon Foods Group / Cedar Beverage Co. — Marcus Feldman, 28 March 2026.

1. SYNERGY ENVELOPE
Total run-rate synergies estimated at $85M by year three. Exhibit 5 (synergy phasing chart) splits this into $52M cost and $33M revenue, with 40% realized in year one. Cost synergies: procurement ($21M), co-packing insourcing ($17M), and SG&A consolidation ($14M). Revenue synergies: cross-sell of Cedar's sparkling line into Halcyon's 14,000 doors.

2. INTEGRATION APPROACH
A clean-team model operates pre-close; a joint Integration Management Office (IMO) owns a 100-day plan post-close, chaired by Halcyon COO Sarah Nguyen. Priority workstreams: commercial, supply chain, finance, IT/ERP, and people.

3. RETENTION
Retention packages for the Cedar leadership team (CEO James Whitaker, CFO Dana Osei, and the VP of Sales) are recommended, with 24-month vesting. Sales-force attrition above 12% would erode ~$8M of revenue synergy.

4. ERP & SYSTEMS
Cedar runs NetSuite; Halcyon runs SAP S/4HANA. Exhibit 6 (integration timeline) shows an 18-month ERP consolidation with a temporary integration layer. One-time integration cost: $60M.

5. RISKS
Channel conflict with Summit Provisions, retention of the sales force, and ERP consolidation slippage are the top risks. Recommend board approval to proceed at the indicated valuation with the safeguards in the FDD workpaper.`,
  },

  // ── Engagement 2: Project Blue Harbor — Tech Migration (Tier 1) ───────────
  {
    id: 'AST-BLUE-ASSESS',
    title: 'Blue Harbor — Current-State Infrastructure Assessment',
    contentType: 'Engagement deliverable',
    format: 'Documents',
    tier: 1,
    practice: 'Operations',
    industry: 'Transportation & Logistics',
    geography: 'EMEA',
    engagementName: 'Project Blue Harbor',
    authorName: 'Tomas Lindqvist',
    docText: `PROJECT BLUE HARBOR — CURRENT-STATE INFRASTRUCTURE ASSESSMENT
Client: Northwind Logistics. Prepared by Tomas Lindqvist and Aisha Karim, 3 February 2026. Internal.

1. SCOPE
Northwind Logistics runs 42 on-premise applications across two datacentres (Rotterdam and Frankfurt), supporting 3,200 orders/hour at peak across 14 distribution centres.

2. CORE SYSTEMS
The critical hub is OrionWMS, a warehouse-management platform on legacy Oracle 11g that is out of vendor support as of July 2026. Surrounding systems: a custom .NET transport-management system (TMS), a monolithic billing engine, and an EDI gateway integrating 60 carrier partners. Exhibit 1 (dependency map) shows OrionWMS with 17 upstream/downstream integrations.

3. TECHNICAL DEBT
Debt is concentrated in nightly batch jobs, undocumented Oracle stored procedures, and a hand-rolled scheduler maintained by a single engineer, Sofia Berg. Test automation covers under 20% of the codebase. Two apps still run on Windows Server 2012.

4. COST BASELINE
Current annual run cost is €4.6M, roughly 60% infrastructure and 25% licensing. Oracle licensing alone is €0.9M/year. Exhibit 2 (cost breakdown) details the split by tower.

5. CLOUD-READINESS SCORING
Of 42 apps: 12 are rehost candidates, 9 replatform, 6 refactor, and 15 retire/replace. Data classification found no PCI data but personal data for 240,000 customers subject to GDPR, so target regions must stay within the EU.

6. RECOMMENDATION
Adopt a wave-based migration starting with low-dependency workloads, prove the OrionWMS replatform with a thin slice, and decommission Oracle 11g before the July 2026 support cliff.`,
  },
  {
    id: 'AST-BLUE-ARCH',
    title: 'Blue Harbor — Target Cloud Architecture',
    contentType: 'Engagement deliverable',
    format: 'Slides',
    tier: 1,
    practice: 'Operations',
    industry: 'Transportation & Logistics',
    geography: 'EMEA',
    engagementName: 'Project Blue Harbor',
    authorName: 'Aisha Karim',
    docText: `PROJECT BLUE HARBOR — TARGET CLOUD ARCHITECTURE
Northwind Logistics — Aisha Karim, 17 February 2026.

1. LANDING ZONE
Exhibit 2 (architecture diagram) shows a hub-and-spoke network with three environments (dev/test/prod), centralized identity via SSO, and a shared-services hub for logging, secrets, and DNS. All regions are EU (Frankfurt primary, Dublin secondary).

2. APPLICATION TARGET STATE
OrionWMS is replatformed onto managed PostgreSQL; the billing monolith is refactored into four services (rating, invoicing, collections, disputes) behind an API gateway. The TMS is rehosted, then modernized in a later phase.

3. DESIGN PRINCIPLES
Infrastructure-as-code for every resource, immutable deployments, least-privilege IAM, and a landing-zone guardrail policy set. Resilience target is 99.9% with multi-AZ failover and a 15-minute RPO.

4. COST & CAPACITY
Exhibit 3 (cost-projection chart) estimates steady-state cloud cost at €3.1M/year, a 33% reduction versus the €4.6M baseline, with a further 15% via reserved capacity. Migration one-time cost is €1.8M.

5. SECURITY & COMPLIANCE
Data residency stays within EU regions; customer personal data is encrypted at rest and in transit. Access is reviewed quarterly. Owner: security lead Viktor Novak.

6. RECOMMENDATION
Approve a thin-slice proof of the WMS replatform before committing the full programme; validate throughput at 1.5x current peak.`,
  },
  {
    id: 'AST-BLUE-RUNBOOK',
    title: 'Blue Harbor — Migration Runbook & Cutover Plan',
    contentType: 'Engagement workpaper',
    format: 'Documents',
    tier: 1,
    practice: 'Operations',
    industry: 'Transportation & Logistics',
    geography: 'EMEA',
    engagementName: 'Project Blue Harbor',
    authorName: 'Tomas Lindqvist',
    docText: `PROJECT BLUE HARBOR — MIGRATION RUNBOOK & CUTOVER PLAN
Northwind Logistics — Tomas Lindqvist, 2 March 2026.

1. WAVE PLAN
Migration proceeds in five waves over 22 weeks. Wave 1 moves low-dependency web apps; Wave 2 the EDI gateway; Wave 3 replatforms OrionWMS; Wave 4 the billing services; Wave 5 decommissions the Oracle 11g estate. Exhibit 4 (timeline chart) shows the critical path running through the WMS replatform.

2. STANDARD RUNBOOK (PER WAVE)
Each wave follows: pre-migration validation, data sync setup, a dress rehearsal in the test environment, the cutover window, smoke tests, and a hypercare period. Every step has an owner, a duration estimate, and a rollback trigger.

3. WMS CUTOVER
The OrionWMS cutover uses a weekend freeze with a 6-hour window beginning 02:00 Saturday. Data migration is dual-write for two weeks to allow reconciliation. Rollback restores the on-prem snapshot if smoke tests fail; the rollback owner is Sofia Berg.

4. GO / NO-GO CRITERIA
Zero P1 defects, reconciliation variance under 0.1%, throughput validated at 1.5x peak, and business sign-off from operations lead Sofia Berg and the Northwind COO.

5. HYPERCARE & COMMS
Hypercare runs four weeks post each wave with a dedicated bridge and a daily stand-up. A comms plan notifies the 60 carrier partners 10 business days ahead of any EDI change. Exhibit 5 (RACI matrix) assigns cutover roles.

6. RISKS & CONTINGENCY
Top risks: reconciliation drift, carrier EDI incompatibility, and freeze overrun. Each has a named contingency and a decision deadline within the cutover window.`,
  },
];

// Per-doc redaction regions target the SPECIFIC confidential values (client
// name, each key figure, each chart value label, author) — generated alongside
// the page renders so the boxes line up exactly. See demoBoxes.ts (auto-gen).

const CONTENT_COLUMNS = sql`
  title = EXCLUDED.title,
  content_type = EXCLUDED.content_type,
  format = EXCLUDED.format,
  confidentiality_tier = EXCLUDED.confidentiality_tier,
  practice = EXCLUDED.practice,
  industry = EXCLUDED.industry,
  geography = EXCLUDED.geography,
  engagement_name = EXCLUDED.engagement_name,
  author_name = EXCLUDED.author_name,
  doc_text = EXCLUDED.doc_text,
  preview_uri = EXCLUDED.preview_uri,
  before_preview_uri = EXCLUDED.before_preview_uri,
  redaction_box_coords = EXCLUDED.redaction_box_coords,
  -- Restore pristine demo state so all docs return to "Uploaded Today" on
  -- every reseed (they leave it once opened, which stamps review_started_at).
  -- created_at/created_date are refreshed to NOW so the curated demo files
  -- (Falcon, Blue Harbor, …) always sit in the "Today" bucket / section.
  created_at = now(),
  created_date = current_date,
  review_started_at = NULL,
  lifecycle_state = 'in_sanitization',
  sanitized = false,
  entity_decisions = '{}'::jsonb,
  redactions = NULL
`;

export async function seedDemoEngagements(db: AppDb): Promise<void> {
  for (const d of DEMO_DOCS) {
    // Page 1 of the multi-page render; the client derives _p2, _p3… from this
    // base and pages through them (Prev / Next, "Page N of M").
    const beforeUri = `previews/${d.id}_before_${DEMO_PREVIEW_VERSION}_p1.png`;
    await db.execute(sql`
      INSERT INTO app.assets
        (id, title, content_type, format, confidentiality_tier, practice,
         industry, geography, engagement_name, source_system, native_file_type,
         author_name, created_date, created_at, reuse_count, lifecycle_state,
         sanitized, review_started_at, detected_entities, entity_decisions, doc_text,
         preview_uri, before_preview_uri, redaction_box_coords)
      VALUES
        (${d.id}, ${d.title}, ${d.contentType}, ${d.format}, ${d.tier}, ${d.practice},
         ${d.industry}, ${d.geography}, ${d.engagementName}, 'upload', '.pdf',
         ${d.authorName}, current_date, now(), 0, 'in_sanitization',
         false, NULL, '[]'::jsonb, '{}'::jsonb, ${d.docText},
         ${beforeUri}, ${beforeUri}, ${JSON.stringify(DEMO_BOXES_BY_ID[d.id] ?? [])}::jsonb)
      ON CONFLICT (id) DO UPDATE SET ${CONTENT_COLUMNS}
    `);
  }

  // Northstar (the hero deck) is Delta-sourced (source_system = meridian_know),
  // so we DON'T re-insert it — we only swap its Document-view page render + the
  // inline redaction boxes to the same specific-value treatment as the demo
  // docs. Everything else about Northstar (title, source, lifecycle) is left
  // untouched. Its boxes/render come from the same generator.
  const nsBoxes = DEMO_BOXES_BY_ID['AST-NS-DECK'];
  if (nsBoxes && nsBoxes.length) {
    const nsUri = `previews/AST-NS-DECK_before_${DEMO_PREVIEW_VERSION}_p1.png`;
    // Also give Northstar clean paragraph text (its baked source had a table
    // flattened to one value per line, which rendered badly in the Text view).
    const nsDocText = `PROJECT NORTHSTAR — GROWTH STRATEGY FINAL READOUT (CONFIDENTIAL)
Prepared for Cascade Consumer Brands by Priya Nair and Dana Whitfield, 12 June 2026.

1. EXECUTIVE SUMMARY
This readout sets out a three-year growth strategy for Cascade Consumer Brands in the North America premium beverage market, a $48B category growing 9% annually. The recommended plan targets $612M of revenue by FY27 at a 47% gross margin, concentrated in sparkling water and functional wellness, and is projected to deliver a 22% internal rate of return.

2. MARKET OPPORTUNITY AND SEGMENT PRIORITIES
The premium segment is expanding at 9% annually versus 3% for the broader category. We recommend prioritizing sparkling water and functional wellness, where Cascade holds a right-to-win, and de-prioritizing the declining juice line. Customer concentration should be held under 38% across the top five accounts to limit revenue risk as the business scales.

3. CONSUMER AND DEMAND TRENDS
Premium consumers are trading up on health, provenance, and experience, and at-home consumption remains structurally higher than before the pandemic. Sparkling water is growing 12% and functional wellness 15%, while legacy juice declines 4%. Cascade's brand equity indexes highest with the 25–44 premium household, the segment driving category growth.

4. COMPETITIVE POSITIONING AND STRATEGIC CHOICES
Cascade should compete on a premium brand position and product innovation rather than price, taking measured share from Summit Provisions and Evergreen Drinks. Three sequential growth horizons target $85M of incremental revenue: horizon one scales sparkling water in grocery and club, horizon two extends into functional wellness, and horizon three evaluates adjacent categories.

5. BRAND AND PRODUCT STRATEGY
Cascade should invest behind a focused premium brand architecture, retiring three tail SKUs and concentrating innovation on sparkling and functional wellness. A refreshed pack design and a clear good-better-best ladder support the 6% net price realization assumed in the plan. Innovation cadence targets six meaningful launches a year with a disciplined stage-gate.

6. ROUTE TO MARKET AND CHANNEL STRATEGY
Grocery remains the anchor channel at 61% of volume, with club at 24% and e-commerce at 15% and rising. The direct-to-consumer channel is the priority investment, targeting 12% of revenue by FY27 at a materially higher contribution margin, funded by a 300 bps reallocation from trade promotion into brand and digital.

7. DIRECT-TO-CONSUMER BUILD
Direct-to-consumer is the priority investment, targeting 12% of revenue by FY27 at a materially higher contribution margin. The build requires a commerce platform, a subscription proposition, and a customer-data capability, funded by the 300 bps reallocation from trade promotion. It also provides the consumer insight that sharpens the rest of the portfolio.

8. OPERATING MODEL AND CAPABILITIES
Delivering the plan requires a strengthened revenue-growth-management capability, a consumer-insights engine, and category leadership with the top three retail accounts. A small central growth office holds decision rights over pricing, promotion, and assortment. Roughly 20 targeted hires close the most acute capability gaps.

9. INVESTMENT CASE AND PROJECTED RETURNS
The plan requires $120M of cumulative investment over three years, weighted toward brand building and DTC infrastructure. On the base case it delivers a 22% internal rate of return and reaches run-rate profitability in year two, with the top five accounts held under 38% concentration throughout to preserve pricing power.

10. FINANCIAL PLAN AND SCENARIOS
The base case reaches $612M of revenue and a 47% gross margin by FY27, delivering a 22% internal rate of return. An upside case of $690M assumes faster DTC adoption; a downside of $548M assumes share loss to Summit Provisions. The plan clears the investment hurdle even in the downside, at a 16% internal rate of return.

11. GOVERNANCE AND VALUE TRACKING
A monthly growth council chaired by the Chief Commercial Officer tracks the value-capture baseline, with a quarterly stage-gate before each horizon. Every initiative carries an owner, a value target, and a leading-indicator dashboard. The plan is managed against outcomes rather than activity, with clear rules for reallocating spend.

12. KEY RISKS AND RECOMMENDED NEXT STEPS
The principal risks are competitive response from Summit Provisions, execution capacity in the direct-to-consumer build, and input-cost inflation, each with a named mitigation. We recommend board approval of horizon-one funding and a stage-gate review before horizon two, with a go/no-go decision checkpoint by Q4 2026.

REUSABLE TAKEAWAY
A where-to-play / how-to-win growth-strategy framework for consumer-goods market entry — segment prioritization, channel strategy, and a phased horizon plan — carrying over no client-specific figures.`;
    await db.execute(sql`
      UPDATE app.assets
      SET preview_uri = ${nsUri},
          before_preview_uri = ${nsUri},
          redaction_box_coords = ${JSON.stringify(nsBoxes)}::jsonb,
          doc_text = ${nsDocText},
          -- Northstar joins the demo files in "Uploaded Today": dated now, and
          -- its review not-yet-started so it sits in the Today bucket cleanly.
          created_at = now(),
          created_date = current_date,
          review_started_at = NULL,
          lifecycle_state = 'in_sanitization'
      WHERE id = 'AST-NS-DECK'
    `);
  }

  // Spread the upload dates of the *other* pending assets (the synthetic
  // backlog) across the Within-7 / Within-30 / Over-30-day buckets so the
  // "Uploaded date" chart + filter show a realistic distribution. Deterministic
  // (hash of id) so it's stable across reseeds. The curated demo uploads and
  // Northstar are left at "today"; everything else is aged by a fixed offset.
  await db.execute(sql`
    UPDATE app.assets a
    SET created_at = now() - make_interval(days => s.off),
        created_date = (now() - make_interval(days => s.off))::date
    FROM (
      SELECT id,
        (ARRAY[3, 5, 2, 6, 15, 22, 11, 27, 45, 63, 88, 130])[(abs(hashtext(id)) % 12) + 1] AS off
      FROM app.assets
      WHERE lifecycle_state = 'in_sanitization'
        AND id NOT LIKE 'AST-FALCON-%'
        AND id NOT LIKE 'AST-BLUE-%'
        AND id <> 'AST-NS-DECK'
    ) s
    WHERE a.id = s.id
  `);
}

/**
 * Seed a realistic BIG-FIRM volume of discoverable (cleared + sanitized) assets
 * so Discover reflects a real consulting practice: thousands firm-wide, of which
 * a user's own practice + region ("recommended") is in the hundreds.
 *
 * Additive and idempotent — inserts AST-SYN-* rows only (never touches the
 * curated demo docs or the in-sanitization queue). Titles are deliberately
 * neutral so the client taxonomy classifier keys off the practice/industry/
 * geography columns rather than title keywords. Runs on boot (after sync) and
 * on /api/admin/reset.
 */
export async function seedDiscoverVolume(db: AppDb): Promise<void> {
  const existing = await db.execute(
    sql`SELECT COUNT(*)::int AS n FROM app.assets WHERE id LIKE 'AST-SYN-%'`,
  );
  if (Number((existing.rows[0] as { n: number }).n) >= 4000) {
    // Rows already seeded — just make sure they aren't dated as "cleared today"
    // (an earlier seed set cleared_at = now()). Spread them into the past.
    await db.execute(sql`
      UPDATE app.assets
      SET cleared_at = now() - (((abs(hashtext(id)) % 720) + 21) || ' days')::interval
      WHERE id LIKE 'AST-SYN-%' AND (cleared_at IS NULL OR cleared_at::date >= current_date - 1)
    `);
    return;
  }
  await db.execute(sql`
    INSERT INTO app.assets
      (id, title, content_type, format, practice, industry, geography,
       asset_category, confidentiality_tier, author_name, engagement_name,
       created_date, reuse_count, lifecycle_state, sanitized, cleared_at)
    SELECT
      'AST-SYN-' || lpad(n::text, 5, '0'),
      (ARRAY['Client Engagement Readout','Reusable Reference Pack','Program Benchmark',
             'Advisory Summary','Reference Playbook','Capability Framework',
             'Engagement Deliverable','Analysis Workpack','Best-Practice Guide',
             'Reusable Template','Practice Reference','Program Review'])[(n % 12) + 1]
        || ' #' || n::text,
      (ARRAY['Engagement deliverable','Engagement workpaper','Commercial','Publication',
             'Proprietary IP','Reference'])[(n % 6) + 1],
      (ARRAY['Slides','Documents','Spreadsheets/models','Microsites','Unstructured'])[(n % 5) + 1],
      CASE
        WHEN n % 100 < 25 THEN 'Strategy'
        WHEN n % 100 < 40 THEN 'Operations'
        WHEN n % 100 < 55 THEN 'Deal Advisory'
        WHEN n % 100 < 68 THEN 'Technology'
        WHEN n % 100 < 78 THEN 'Risk & Regulatory'
        WHEN n % 100 < 86 THEN 'Organization'
        WHEN n % 100 < 93 THEN 'Marketing'
        WHEN n % 100 < 97 THEN 'Sustainability'
        ELSE 'Public Sector'
      END,
      (ARRAY['Financial Services','Healthcare & Life Sciences','Technology, Media & Telecom',
             'Consumer & Retail','Industrials & Manufacturing','Energy, Resources & Utilities',
             'Public Sector','Automotive & Mobility','Travel, Transport & Logistics',
             'Real Estate & Infrastructure'])[(n % 10) + 1],
      CASE WHEN n % 3 = 0 THEN 'EMEA' WHEN n % 3 = 1 THEN 'Americas' ELSE 'APAC' END,
      (ARRAY['Roadmaps/Strategy','Reports & Audits','Models & Analysis','Frameworks'])[(n % 4) + 1],
      CASE WHEN n % 10 < 4 THEN 0 WHEN n % 10 < 7 THEN 1 WHEN n % 10 < 9 THEN 2 ELSE 3 END,
      (ARRAY['Priya Nair','Marcus Feldman','Elena Rodriguez','Tomas Lindqvist','Aisha Karim',
             'Dana Whitfield','Robert Klein','Sofia Berg','James Whitaker','Viktor Novak',
             'Helen Marchetti','Aisha Bello','Priya Anand','Sarah Nguyen','Diego Reyes',
             'Noah Rossi','Camila Nguyen','Liam Ivanov','Maya Jansen','Chloe Kaur'])[(n % 20) + 1],
      NULL,
      (current_date - (((n * 7) % 900) || ' days')::interval)::date,
      (n % 15),
      'cleared', true, now() - (((n * 7) % 720 + 21) || ' days')::interval
    FROM generate_series(1, 4200) AS n
    ON CONFLICT (id) DO NOTHING
  `);
}
