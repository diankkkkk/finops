/**
 * Taxonomy Manager — the editable three-axis knowledge taxonomy behind the
 * Intake admin page: Practices (practice → sub-practice), Industries (flat),
 * Geographies (flat), and a Coverage matrix (which Practice × Industry
 * combinations are active per geography).
 *
 * Everything persists to Lakebase (tables created in migrate.ts). Coverage
 * stores EXCEPTIONS only — a row means that (geography, practice, industry) is
 * turned OFF; absence means on (default). Seeded idempotently on boot.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';

export type TaxSub = { id: string; name: string; sortOrder: number };
/** A group with sub-items — used by both Practices and Industries. */
export type TaxGroup = { id: string; name: string; sortOrder: number; subs: TaxSub[] };
export type TaxFlat = { id: string; name: string; sortOrder: number };
export type CoverageOff = { geographyId: string; practiceId: string; industryId: string };
export type FullTaxonomy = {
  practices: TaxGroup[];
  industries: TaxGroup[];
  geographies: TaxFlat[];
  /** The OFF exceptions. Any combination not listed is active (default). */
  coverageOff: CoverageOff[];
};

function tid(prefix: string): string {
  return `${prefix}_${Math.random().toString(36).slice(2, 8)}`;
}

const FLAT_TABLE: Record<string, string> = {
  industries: 'tax_industries',
  geographies: 'tax_geographies',
};
const flatTable = (axis: string) => {
  const t = FLAT_TABLE[axis];
  if (!t) throw new Error(`unknown axis: ${axis}`);
  return t;
};

// ---- Read -----------------------------------------------------------------
export async function getFullTaxonomy(db: AppDb): Promise<FullTaxonomy> {
  const [practices, subs, industries, subInds, geographies, coverage] = await Promise.all([
    db.execute(sql`SELECT id, name, sort_order FROM app.tax_practices ORDER BY sort_order, name`),
    db.execute(sql`SELECT id, practice_id, name, sort_order FROM app.tax_sub_practices ORDER BY sort_order, name`),
    db.execute(sql`SELECT id, name, sort_order FROM app.tax_industries ORDER BY sort_order, name`),
    db.execute(sql`SELECT id, industry_id, name, sort_order FROM app.tax_sub_industries ORDER BY sort_order, name`),
    db.execute(sql`SELECT id, name, sort_order FROM app.tax_geographies ORDER BY sort_order, name`),
    db.execute(sql`SELECT geography_id, practice_id, industry_id FROM app.tax_coverage`),
  ]);
  // Group sub-rows by their parent (practice or industry) id.
  const groupSubs = (rows: Array<Record<string, unknown>>, parentKey: string) => {
    const by = new Map<string, TaxSub[]>();
    for (const r of rows) {
      const pid = r[parentKey] as string;
      if (!by.has(pid)) by.set(pid, []);
      by.get(pid)!.push({ id: r.id as string, name: r.name as string, sortOrder: Number(r.sort_order) });
    }
    return by;
  };
  const subsByPractice = groupSubs(subs.rows as Array<Record<string, unknown>>, 'practice_id');
  const subsByIndustry = groupSubs(subInds.rows as Array<Record<string, unknown>>, 'industry_id');
  const group = (rows: Array<Record<string, unknown>>, by: Map<string, TaxSub[]>): TaxGroup[] =>
    rows.map((r) => ({
      id: r.id as string,
      name: r.name as string,
      sortOrder: Number(r.sort_order),
      subs: by.get(r.id as string) ?? [],
    }));
  const flat = (rows: Array<Record<string, unknown>>): TaxFlat[] =>
    rows.map((r) => ({ id: r.id as string, name: r.name as string, sortOrder: Number(r.sort_order) }));
  return {
    practices: group(practices.rows as Array<Record<string, unknown>>, subsByPractice),
    industries: group(industries.rows as Array<Record<string, unknown>>, subsByIndustry),
    geographies: flat(geographies.rows as Array<Record<string, unknown>>),
    coverageOff: (coverage.rows as Array<Record<string, unknown>>).map((r) => ({
      geographyId: r.geography_id as string,
      practiceId: r.practice_id as string,
      industryId: r.industry_id as string,
    })),
  };
}

// ---- Practices + sub-practices --------------------------------------------
export async function addPractice(db: AppDb, name: string): Promise<string> {
  const id = tid('prac');
  await db.execute(sql`
    INSERT INTO app.tax_practices (id, name, sort_order)
    VALUES (${id}, ${name},
      COALESCE((SELECT MAX(sort_order) + 1 FROM app.tax_practices), 0))
  `);
  return id;
}
export async function renamePractice(db: AppDb, id: string, name: string): Promise<void> {
  await db.execute(sql`UPDATE app.tax_practices SET name = ${name} WHERE id = ${id}`);
}
export async function deletePractice(db: AppDb, id: string): Promise<void> {
  // sub_practices + coverage cascade via FK ON DELETE CASCADE.
  await db.execute(sql`DELETE FROM app.tax_practices WHERE id = ${id}`);
}
export async function addSub(db: AppDb, practiceId: string, name: string): Promise<string> {
  const id = tid('sub');
  await db.execute(sql`
    INSERT INTO app.tax_sub_practices (id, practice_id, name, sort_order)
    VALUES (${id}, ${practiceId}, ${name},
      COALESCE((SELECT MAX(sort_order) + 1 FROM app.tax_sub_practices WHERE practice_id = ${practiceId}), 0))
  `);
  return id;
}
export async function renameSub(db: AppDb, id: string, name: string): Promise<void> {
  await db.execute(sql`UPDATE app.tax_sub_practices SET name = ${name} WHERE id = ${id}`);
}
export async function deleteSub(db: AppDb, id: string): Promise<void> {
  await db.execute(sql`DELETE FROM app.tax_sub_practices WHERE id = ${id}`);
}

// ---- Sub-industries (industries are hierarchical, like practices) ----------
export async function addSubIndustry(db: AppDb, industryId: string, name: string): Promise<string> {
  const id = tid('subind');
  await db.execute(sql`
    INSERT INTO app.tax_sub_industries (id, industry_id, name, sort_order)
    VALUES (${id}, ${industryId}, ${name},
      COALESCE((SELECT MAX(sort_order) + 1 FROM app.tax_sub_industries WHERE industry_id = ${industryId}), 0))
  `);
  return id;
}
export async function renameSubIndustry(db: AppDb, id: string, name: string): Promise<void> {
  await db.execute(sql`UPDATE app.tax_sub_industries SET name = ${name} WHERE id = ${id}`);
}
export async function deleteSubIndustry(db: AppDb, id: string): Promise<void> {
  await db.execute(sql`DELETE FROM app.tax_sub_industries WHERE id = ${id}`);
}

// ---- Flat axes (industries / geographies) ---------------------------------
export async function addFlat(db: AppDb, axis: string, name: string): Promise<string> {
  const t = flatTable(axis);
  const id = tid(axis.slice(0, 3));
  await db.execute(sql`
    INSERT INTO ${sql.raw(`app.${t}`)} (id, name, sort_order)
    VALUES (${id}, ${name}, COALESCE((SELECT MAX(sort_order) + 1 FROM ${sql.raw(`app.${t}`)}), 0))
  `);
  return id;
}
export async function renameFlat(db: AppDb, axis: string, id: string, name: string): Promise<void> {
  const t = flatTable(axis);
  await db.execute(sql`UPDATE ${sql.raw(`app.${t}`)} SET name = ${name} WHERE id = ${id}`);
}
export async function deleteFlat(db: AppDb, axis: string, id: string): Promise<void> {
  const t = flatTable(axis);
  await db.execute(sql`DELETE FROM ${sql.raw(`app.${t}`)} WHERE id = ${id}`);
}
/** Persist a new order by rewriting sort_order to each id's position. */
export async function reorderFlat(db: AppDb, axis: string, ids: string[]): Promise<void> {
  const t = flatTable(axis);
  await db.transaction(async (tx) => {
    for (let i = 0; i < ids.length; i++) {
      await tx.execute(sql`UPDATE ${sql.raw(`app.${t}`)} SET sort_order = ${i} WHERE id = ${ids[i]}`);
    }
  });
}

// ---- Coverage matrix ------------------------------------------------------
/** Flip one cell. Returns the resulting active state. */
export async function toggleCoverage(
  db: AppDb,
  a: { geographyId: string; practiceId: string; industryId: string },
): Promise<boolean> {
  const existing = await db.execute(sql`
    SELECT 1 FROM app.tax_coverage
    WHERE geography_id = ${a.geographyId} AND practice_id = ${a.practiceId} AND industry_id = ${a.industryId}
  `);
  if (existing.rows.length > 0) {
    // An OFF-exception exists → remove it → combination is active again.
    await db.execute(sql`
      DELETE FROM app.tax_coverage
      WHERE geography_id = ${a.geographyId} AND practice_id = ${a.practiceId} AND industry_id = ${a.industryId}
    `);
    return true;
  }
  // No row → create the OFF-exception.
  await db.execute(sql`
    INSERT INTO app.tax_coverage (geography_id, practice_id, industry_id, active)
    VALUES (${a.geographyId}, ${a.practiceId}, ${a.industryId}, false)
    ON CONFLICT (geography_id, practice_id, industry_id) DO NOTHING
  `);
  return false;
}

// ---- Seed -----------------------------------------------------------------
const SEED_PRACTICES: Array<{ id: string; name: string; subs: string[] }> = [
  { id: 'strategy', name: 'Corporate Strategy', subs: ['Corporate portfolio strategy / capital allocation', 'Growth strategy (organic vs. inorganic)', 'Market entry / expansion strategy', 'Business unit strategy & prioritization', 'Long-range strategic planning (3–5–10 year)', 'Scenario planning / war-gaming', 'Corporate purpose, vision, mission redesign', 'Board strategy advisory'] },
  { id: 'ma', name: 'M&A / Corporate Finance', subs: ['Buy-side due diligence (commercial, operational)', 'Sell-side / divestiture advisory', 'Post-merger integration (PMI)', 'Carve-out planning and execution', 'Synergy identification and capture', 'Joint venture structuring', 'Valuation support', 'Capital structure / restructuring advisory', 'IPO readiness'] },
  { id: 'ops', name: 'Operations', subs: ['Supply chain design & optimization', 'Manufacturing / operations excellence (lean, Six Sigma)', 'Procurement & sourcing transformation', 'Cost reduction / zero-based budgeting', 'Network optimization (plants, distribution centers)', 'Quality management systems', 'Sustainability / ESG in operations', 'Service operations (contact centers, back-office)'] },
  { id: 'tech', name: 'Technology / Digital', subs: ['Digital transformation strategy', 'Enterprise architecture design', 'Cloud migration & modernization', 'Legacy system modernization', 'Cybersecurity strategy & implementation', 'Data & analytics platform build', 'AI/ML strategy and deployment', 'ERP implementation (SAP, Oracle, Workday)', 'IT cost optimization', 'Software engineering / custom dev delivery'] },
  { id: 'org', name: 'Organization / People', subs: ['Organization design', 'Talent strategy & workforce planning', 'Change management for transformations', 'Culture transformation', 'Leadership development', 'Compensation & incentive design', 'HR technology implementation', 'DEI strategy', 'Workforce reskilling for automation/AI'] },
  { id: 'comm', name: 'Marketing & Sales / Commercial', subs: ['Go-to-market strategy', 'Pricing strategy & optimization', 'Customer segmentation & journey mapping', 'Sales force effectiveness', 'Brand strategy & repositioning', 'Customer experience (CX) redesign', 'Loyalty program design', 'Channel strategy', 'Marketing ROI / spend optimization'] },
  { id: 'risk', name: 'Risk & Compliance', subs: ['Regulatory compliance advisory', 'Enterprise risk management (ERM)', 'Financial crime / AML advisory', 'Internal audit transformation', 'Crisis management & business continuity', 'Third-party / vendor risk management', 'Model risk management'] },
  { id: 'esg', name: 'Sustainability / ESG', subs: ['Climate risk & net-zero strategy', 'ESG reporting & disclosure frameworks', 'Circular economy / sustainable supply chain', 'Renewable energy transition strategy', 'Impact measurement'] },
  { id: 'public', name: 'Public Sector / Government', subs: ['Policy design & evaluation', 'Public service delivery transformation', 'Government digital services', 'Defense & national security advisory', 'Economic development strategy'] },
];
const SEED_INDUSTRIES = ['Financial Services', 'Healthcare & Life Sciences', 'Manufacturing & Automotive', 'Energy & Utilities', 'Public & Social Sector', 'Aerospace & Defense', 'Media & Entertainment', 'Telecommunications', 'Digital Natives / Technology', 'Gaming', 'Consumer Goods & Retail', 'Travel & Hospitality', 'Private Capital'];
const SEED_GEOGRAPHIES = ['North America', 'Latin America', 'Europe', 'Eastern Europe, Middle East & Africa (EEMA)', 'APAC', 'Greater China'];

// Sub-industries, keyed by the exact industry name they hang under.
const SEED_SUB_INDUSTRIES: Array<{ industry: string; subs: string[] }> = [
  { industry: 'Financial Services', subs: ['Banking (retail, commercial, corporate)', 'Insurance (life, P&C, reinsurance)', 'Wealth & Asset Management', 'Capital Markets & Investment Banking', 'Payments & Payment Infrastructure', 'Fintech', 'Private Equity / Alternative Investments'] },
  { industry: 'Healthcare & Life Sciences', subs: ['Providers (hospitals, health systems, physician groups)', 'Payers (health insurance)', 'Pharmaceuticals', 'Biotechnology', 'Medical Devices & Diagnostics', 'Digital Health / Health Tech', 'Clinical Research Organizations (CROs)'] },
  { industry: 'Manufacturing & Automotive', subs: ['Industrial / Heavy Manufacturing', 'Automotive OEMs', 'Auto Suppliers & Components', 'Electric Vehicles & Mobility', 'Chemicals & Materials', 'Metals & Mining', 'Industrial Equipment & Machinery'] },
  { industry: 'Energy & Utilities', subs: ['Oil & Gas (upstream, midstream, downstream)', 'Electric Power Generation', 'Utilities (T&D, water, gas distribution)', 'Renewable Energy (solar, wind, battery storage)', 'Nuclear', 'Mining & Extractives (if not folded into Manufacturing above)'] },
  { industry: 'Public & Social Sector', subs: ['Federal / National Government', 'State & Local Government', 'Defense-adjacent civilian agencies (if separated from Aerospace & Defense)', 'Education (K-12, higher ed)', 'Nonprofits & NGOs', 'International Development / Multilateral Organizations', 'Healthcare & Human Services (public)'] },
  { industry: 'Aerospace & Defense', subs: ['Commercial Aerospace (OEMs, suppliers)', 'Defense Primes', 'Defense Subcontractors', 'Space / Satellite', 'Government Contracting Services', 'Cybersecurity & Intelligence (defense-related)'] },
  { industry: 'Media & Entertainment', subs: ['Film & Television Studios', 'Streaming Platforms', 'Music & Audio', 'Publishing', 'Sports & Live Entertainment', 'Advertising & AdTech'] },
  { industry: 'Telecommunications', subs: ['Wireless / Mobile Carriers', 'Fixed-Line / Broadband', 'Infrastructure (towers, fiber, data centers)', 'Satellite Communications', 'Telecom Equipment Vendors'] },
  { industry: 'Digital Natives / Technology', subs: ['Software (SaaS, enterprise software)', 'Cloud Infrastructure / Hyperscalers', 'E-commerce & Marketplaces', 'Social Media & Consumer Internet', 'AI / Machine Learning Companies', 'Hardware & Semiconductors', 'Cybersecurity (as a tech vertical, distinct from defense cyber above)'] },
  { industry: 'Gaming', subs: ['Video Game Publishers & Studios', 'Mobile Gaming', 'Esports', 'Casino & Gambling Operators', 'Gaming Platforms & Distribution (consoles, storefronts)'] },
  { industry: 'Consumer Goods & Retail', subs: ['Consumer Packaged Goods (CPG)', 'Grocery & Food Retail', 'Apparel & Fashion', 'Specialty & Big-Box Retail', 'E-commerce / Direct-to-Consumer', 'Luxury Goods', 'Food & Beverage (manufacturing, not just retail)'] },
  { industry: 'Travel & Hospitality', subs: ['Airlines', 'Hotels & Lodging', 'Cruise Lines', 'Online Travel Agencies / Booking Platforms', 'Restaurants & Food Service', 'Car Rental & Ground Transportation'] },
  { industry: 'Private Capital', subs: ['Private Equity Funds', 'Venture Capital Funds', 'Hedge Funds', 'Sovereign Wealth Funds', 'Family Offices', 'Fund Administration & Services (if treated as its own client segment)'] },
];

/**
 * Back-fill sub-industries onto the existing industries. Independent guard
 * (skips once any sub-industry exists) so it populates an ALREADY-seeded DB on
 * the next boot, matching each seed block to the current industry by name.
 */
export async function seedSubIndustries(db: AppDb): Promise<void> {
  const existing = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.tax_sub_industries`);
  if (Number((existing.rows[0] as { n: number })?.n ?? 0) > 0) return;
  const inds = await db.execute(sql`SELECT id, name FROM app.tax_industries`);
  const idByName = new Map(
    (inds.rows as Array<{ id: string; name: string }>).map((r) => [r.name, r.id]),
  );
  for (const block of SEED_SUB_INDUSTRIES) {
    const industryId = idByName.get(block.industry);
    if (!industryId) continue; // industry renamed/removed — skip
    for (let s = 0; s < block.subs.length; s++) {
      await db.execute(sql`
        INSERT INTO app.tax_sub_industries (id, industry_id, name, sort_order)
        VALUES (${`subind_${industryId}_${s}`}, ${industryId}, ${block.subs[s]}, ${s})
        ON CONFLICT (id) DO NOTHING
      `);
    }
  }
}

export async function seedTaxonomyManager(db: AppDb): Promise<void> {
  const res = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.tax_practices`);
  if (Number((res.rows[0] as { n: number })?.n ?? 0) > 0) return; // already seeded / admin-curated

  for (let i = 0; i < SEED_PRACTICES.length; i++) {
    const p = SEED_PRACTICES[i];
    await db.execute(sql`
      INSERT INTO app.tax_practices (id, name, sort_order) VALUES (${p.id}, ${p.name}, ${i})
      ON CONFLICT (id) DO NOTHING
    `);
    for (let s = 0; s < p.subs.length; s++) {
      await db.execute(sql`
        INSERT INTO app.tax_sub_practices (id, practice_id, name, sort_order)
        VALUES (${`sub_${p.id}_${s}`}, ${p.id}, ${p.subs[s]}, ${s})
        ON CONFLICT (id) DO NOTHING
      `);
    }
  }
  for (let i = 0; i < SEED_INDUSTRIES.length; i++) {
    await db.execute(sql`
      INSERT INTO app.tax_industries (id, name, sort_order) VALUES (${`ind_${i}`}, ${SEED_INDUSTRIES[i]}, ${i})
      ON CONFLICT (id) DO NOTHING
    `);
  }
  for (let i = 0; i < SEED_GEOGRAPHIES.length; i++) {
    await db.execute(sql`
      INSERT INTO app.tax_geographies (id, name, sort_order) VALUES (${`geo_${i}`}, ${SEED_GEOGRAPHIES[i]}, ${i})
      ON CONFLICT (id) DO NOTHING
    `);
  }
}
