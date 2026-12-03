/**
 * v2 governance + personalization queries.
 *
 *  - Tag taxonomy: an admin-managed hierarchy of allowed tag
 *    values. Users may ONLY choose from these — no free-tagging. Admins add,
 *    edit, and remove dimensions/values.
 *  - Salesforce layer: synthetic-but-real-shaped engagements,
 *    staffing, and the user profile that drive the default relevance view
 *    (most-relevant assets before any search).
 *
 * Both seed idempotently on boot so a fresh Lakebase comes up populated.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import { seedTaxonomyManager, seedSubIndustries } from './taxonomy.js';

// ============================================================================
// Tag taxonomy
// ============================================================================
export type TaxonomyEntry = {
  dimension: string;
  label: string;
  value: string;
  sortOrder: number;
};

/** The full taxonomy grouped by dimension, ordered for display. */
export async function getTaxonomy(
  db: AppDb,
): Promise<Array<{ dimension: string; label: string; values: string[] }>> {
  const res = await db.execute(sql`
    SELECT dimension, label, value, sort_order
    FROM app.tag_taxonomy
    ORDER BY dimension, sort_order, value
  `);
  const byDim = new Map<string, { label: string; values: string[] }>();
  for (const r of res.rows as Array<Record<string, unknown>>) {
    const dim = r.dimension as string;
    if (!byDim.has(dim))
      byDim.set(dim, { label: (r.label as string) ?? dim, values: [] });
    byDim.get(dim)!.values.push(r.value as string);
  }
  return [...byDim.entries()].map(([dimension, v]) => ({
    dimension,
    label: v.label,
    values: v.values,
  }));
}

/** Add a value to a dimension (admin only). Idempotent on (dimension,value). */
export async function addTaxonomyValue(
  db: AppDb,
  a: { dimension: string; label: string; value: string; createdBy?: string | null },
): Promise<void> {
  await db.execute(sql`
    INSERT INTO app.tag_taxonomy (dimension, label, value, sort_order, created_by)
    VALUES (
      ${a.dimension}, ${a.label}, ${a.value},
      COALESCE((SELECT MAX(sort_order) + 1 FROM app.tag_taxonomy WHERE dimension = ${a.dimension}), 0),
      ${a.createdBy ?? null}
    )
    ON CONFLICT (dimension, value) DO UPDATE SET label = EXCLUDED.label
  `);
}

/** Remove a value from a dimension (admin only). */
export async function removeTaxonomyValue(
  db: AppDb,
  a: { dimension: string; value: string },
): Promise<void> {
  await db.execute(sql`
    DELETE FROM app.tag_taxonomy
    WHERE dimension = ${a.dimension} AND value = ${a.value}
  `);
}

/**
 * Validate a proposed tag set against the taxonomy — drops any value not in
 * the taxonomy so a user can never persist a free-form tag. Returns the
 * governed subset.
 */
export async function validateTags(
  db: AppDb,
  tags: Record<string, string>,
): Promise<Record<string, string>> {
  const taxonomy = await getTaxonomy(db);
  const allowed = new Map(taxonomy.map((d) => [d.dimension, new Set(d.values)]));
  const out: Record<string, string> = {};
  for (const [dim, val] of Object.entries(tags)) {
    if (allowed.get(dim)?.has(val)) out[dim] = val;
  }
  return out;
}

const STARTER_TAXONOMY: Array<{ dimension: string; label: string; values: string[] }> = [
  {
    dimension: 'engagement_type',
    label: 'Engagement type',
    values: [
      'Market Entry',
      'Growth Strategy',
      'M&A / Deal Advisory',
      'Operations',
      'Cost Transformation',
      'Risk & Regulatory',
      'Due Diligence',
    ],
  },
  {
    dimension: 'market',
    label: 'Market',
    values: ['North America', 'EMEA', 'APAC', 'LATAM', 'Global'],
  },
  {
    dimension: 'industry',
    label: 'Industry',
    values: [
      'Consumer Goods',
      'Retail',
      'Financial Services',
      'Healthcare & Pharma',
      'Technology',
      'Industrials',
      'Energy',
    ],
  },
  {
    dimension: 'practice',
    label: 'Practice',
    values: ['Strategy', 'Operations', 'Risk & Regulatory', 'Deal Advisory'],
  },
];

export async function seedTaxonomy(db: AppDb): Promise<void> {
  const res = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.tag_taxonomy`);
  const n = Number((res.rows[0] as { n: number })?.n ?? 0);
  if (n > 0) return; // already seeded / admin-curated — never clobber
  for (const dim of STARTER_TAXONOMY) {
    for (let i = 0; i < dim.values.length; i++) {
      await db.execute(sql`
        INSERT INTO app.tag_taxonomy (dimension, label, value, sort_order, created_by)
        VALUES (${dim.dimension}, ${dim.label}, ${dim.values[i]}, ${i}, 'system')
        ON CONFLICT (dimension, value) DO NOTHING
      `);
    }
  }
}

// ============================================================================
// Salesforce layer (synthetic-but-real-shaped)
// ============================================================================
export type SfEngagement = {
  engagementId: string;
  name: string;
  account: string | null;
  industry: string | null;
  practice: string | null;
  geography: string | null;
  stage: string | null;
  status: string | null;
  role: string | null;
};

export type SfProfile = {
  userEmail: string;
  fullName: string | null;
  function: string | null;
  practice: string | null;
  geography: string | null;
  maxTier: number;
};

/** The user's profile (defaults to the demo consultant when unknown). */
export async function getSfProfile(
  db: AppDb,
  userEmail: string,
): Promise<SfProfile | null> {
  const res = await db.execute(sql`
    SELECT user_email, full_name, function, practice, geography, max_tier
    FROM app.sf_user_profile WHERE user_email = ${userEmail} LIMIT 1
  `);
  let r = res.rows[0] as Record<string, unknown> | undefined;
  if (!r) {
    // Fall back to the seeded demo consultant so the default view always works.
    const fb = await db.execute(sql`
      SELECT user_email, full_name, function, practice, geography, max_tier
      FROM app.sf_user_profile ORDER BY user_email LIMIT 1
    `);
    r = fb.rows[0] as Record<string, unknown> | undefined;
  }
  if (!r) return null;
  return {
    userEmail: r.user_email as string,
    fullName: (r.full_name as string) ?? null,
    function: (r.function as string) ?? null,
    practice: (r.practice as string) ?? null,
    geography: (r.geography as string) ?? null,
    maxTier: Number(r.max_tier ?? 2),
  };
}

/** The user's engagements (active + past), for the default relevance view. */
export async function getSfEngagements(
  db: AppDb,
  userEmail: string,
): Promise<SfEngagement[]> {
  let res = await db.execute(sql`
    SELECT e.engagement_id, e.name, e.account, e.industry, e.practice,
           e.geography, e.stage, e.status, s.role
    FROM app.sf_staffing s
    JOIN app.sf_engagements e ON e.engagement_id = s.engagement_id
    WHERE s.user_email = ${userEmail}
    ORDER BY (e.status = 'active') DESC, e.close_date DESC NULLS LAST
  `);
  if (res.rows.length === 0) {
    // Fall back to the demo consultant's staffing so the view is never empty.
    res = await db.execute(sql`
      SELECT e.engagement_id, e.name, e.account, e.industry, e.practice,
             e.geography, e.stage, e.status, s.role
      FROM app.sf_staffing s
      JOIN app.sf_engagements e ON e.engagement_id = s.engagement_id
      WHERE s.user_email = (SELECT user_email FROM app.sf_user_profile ORDER BY user_email LIMIT 1)
      ORDER BY (e.status = 'active') DESC, e.close_date DESC NULLS LAST
    `);
  }
  return (res.rows as Array<Record<string, unknown>>).map((r) => ({
    engagementId: r.engagement_id as string,
    name: r.name as string,
    account: (r.account as string) ?? null,
    industry: (r.industry as string) ?? null,
    practice: (r.practice as string) ?? null,
    geography: (r.geography as string) ?? null,
    stage: (r.stage as string) ?? null,
    status: (r.status as string) ?? null,
    role: (r.role as string) ?? null,
  }));
}

export async function seedSalesforce(db: AppDb): Promise<void> {
  const res = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.sf_engagements`);
  if (Number((res.rows[0] as { n: number })?.n ?? 0) > 0) return;

  // The demo consultant — Emily Carter, staffed on the Northstar pursuit.
  const email = 'emily.carter@meridian.com';
  await db.execute(sql`
    INSERT INTO app.sf_user_profile (user_email, full_name, function, practice, geography, max_tier)
    VALUES (${email}, 'Emily Carter', 'Strategy', 'Strategy', 'EMEA', 2)
    ON CONFLICT (user_email) DO NOTHING
  `);

  const engagements: Array<[string, string, string, string, string, string, string, string]> = [
    // id, name, account, industry, practice, geography, stage, status
    ['ENG-NS-01', 'Northstar — EMEA Market Entry', 'Consumer Goods Co (EMEA)', 'Consumer Goods', 'Strategy', 'EMEA', 'Delivery', 'active'],
    ['ENG-2201', 'Nordic Grocery Growth Strategy', 'Retail Group', 'Retail', 'Strategy', 'EMEA', 'Closed', 'past'],
    ['ENG-2118', 'DACH Cost Transformation', 'Industrials Client', 'Industrials', 'Operations', 'EMEA', 'Closed', 'past'],
    ['ENG-2079', 'UK Consumer M&A Screen', 'PE Sponsor', 'Consumer Goods', 'Deal Advisory', 'EMEA', 'Closed', 'past'],
  ];
  for (const [id, name, account, industry, practice, geography, stage, status] of engagements) {
    await db.execute(sql`
      INSERT INTO app.sf_engagements
        (engagement_id, name, account, industry, practice, geography, stage, status, start_date, close_date)
      VALUES (${id}, ${name}, ${account}, ${industry}, ${practice}, ${geography}, ${stage}, ${status},
              current_date - INTERVAL '180 days',
              ${status === 'active' ? null : sql`current_date - INTERVAL '60 days'`})
      ON CONFLICT (engagement_id) DO NOTHING
    `);
    await db.execute(sql`
      INSERT INTO app.sf_staffing (user_email, engagement_id, role)
      VALUES (${email}, ${id}, ${id === 'ENG-NS-01' ? 'Engagement Manager' : 'Consultant'})
      ON CONFLICT (user_email, engagement_id) DO NOTHING
    `);
  }
}

// ============================================================================
// Default relevance view — ranked to the user BEFORE any search
// ============================================================================
export type DefaultRelevanceCard = {
  id: string;
  title: string;
  contentType: string | null;
  practice: string | null;
  industry: string | null;
  geography: string | null;
  confidentialityTier: number | null;
  previewUri: string | null;
  reuseCount: number | null;
  relevanceScore: number; // 0..100
  reason: string; // plain-language why-relevant
};

export type DefaultRelevanceView = {
  profile: SfProfile | null;
  engagements: SfEngagement[];
  cards: DefaultRelevanceCard[];
};

/**
 * The personalized landing view: entitled, cleared assets ranked by overlap
 * with the user's Salesforce engagements + profile (industry / practice /
 * geography), with a plain-language reason — shown before any search.
 */
export async function getDefaultRelevance(
  db: AppDb,
  userEmail: string,
): Promise<DefaultRelevanceView> {
  const profile = await getSfProfile(db, userEmail);
  const engagements = await getSfEngagements(db, profile?.userEmail ?? userEmail);

  // Build the user's relevance context from active engagements (weighted) +
  // profile. Sets of industries / practices / geographies they work in.
  const industries = new Set<string>();
  const practices = new Set<string>();
  const geos = new Set<string>();
  for (const e of engagements) {
    if (e.industry) industries.add(e.industry);
    if (e.practice) practices.add(e.practice);
    if (e.geography) geos.add(e.geography);
  }
  if (profile?.practice) practices.add(profile.practice);
  if (profile?.geography) geos.add(profile.geography);

  const maxTier = profile?.maxTier ?? 2;
  const practicesArr = practices.size ? [...practices] : ['__none__'];

  const res = await db.execute(sql`
    SELECT id, title, content_type, practice, industry, geography,
           confidentiality_tier, preview_uri, reuse_count
    FROM app.assets
    WHERE lifecycle_state = 'cleared' AND sanitized = true
      AND confidentiality_tier <= ${maxTier}
      AND (practice IS NULL OR practice = ANY(${sql`ARRAY[${sql.join(
        practicesArr.map((p) => sql`${p}`),
        sql`, `,
      )}]::text[]`}))
  `);

  const cards: DefaultRelevanceCard[] = (res.rows as Array<Record<string, unknown>>)
    .map((r) => {
      const industry = (r.industry as string) ?? null;
      const practice = (r.practice as string) ?? null;
      const geography = (r.geography as string) ?? null;
      const reuse = r.reuse_count === null ? 0 : Number(r.reuse_count);

      // Score: industry match (40) + practice (25) + geography (20) + a small
      // reuse-popularity bump (up to 15). Reasons name the matches.
      const reasons: string[] = [];
      let score = 0;
      if (industry && industries.has(industry)) {
        score += 40;
        reasons.push(`${industry} work you're staffed on`);
      }
      if (practice && practices.has(practice)) {
        score += 25;
        reasons.push(`${practice} practice`);
      }
      if (geography && geos.has(geography)) {
        score += 20;
        reasons.push(geography);
      }
      score += Math.min(15, reuse);
      const reason = reasons.length
        ? `Relevant to your ${reasons.join(' · ')}`
        : `Popular in your practice (${reuse} reuses)`;
      return {
        id: r.id as string,
        title: r.title as string,
        contentType: (r.content_type as string) ?? null,
        practice,
        industry,
        geography,
        confidentialityTier:
          r.confidentiality_tier === null ? null : Number(r.confidentiality_tier),
        previewUri: (r.preview_uri as string) ?? null,
        reuseCount: reuse,
        relevanceScore: Math.min(100, score),
        reason,
      };
    })
    .sort((a, b) => b.relevanceScore - a.relevanceScore || (b.reuseCount ?? 0) - (a.reuseCount ?? 0))
    .slice(0, 12);

  return { profile, engagements, cards };
}

// ============================================================================
// Expertise graph
// ============================================================================
export type ExpertResult = {
  personId: string;
  name: string;
  role: string | null;
  practice: string | null;
  geography: string | null;
  topic: string;
  engagementCount: number;
  monthsSinceLast: number;
  seniority: string | null;
  availability: string | null;
  atRisk: boolean;
  expertScore: number; // 0..100
  reason: string;
};

export type ExpertsResult = { experts: ExpertResult[]; total: number };

/**
 * Rank experts for a topic query. Score blends depth (engagement count),
 * recency (months since last relevant work), seniority, and availability —
 * so "who has done this, recently, and is free" beats "who has the keyword".
 *
 * A large firm matches thousands of people to a topic over the years, so this
 * returns only the top `limit` (default 100) plus `total` — the full number of
 * matched experts. The UI shows "top N of {total}" and lets the user filter the
 * shortlist further (seniority / availability / recency) to cut the noise.
 */
export async function findExperts(
  db: AppDb,
  query: string,
  limit = 100,
): Promise<ExpertsResult> {
  const q = (query ?? '').trim().toLowerCase();
  const tokens = q.split(/[\s,-]+/).map((t) => t.trim()).filter((t) => t.length >= 3);
  const textFilter = tokens.length
    ? sql`AND (${sql.join(
        tokens.map(
          (t) =>
            sql`(lower(e.topic) LIKE ${'%' + t + '%'}
                 OR lower(COALESCE(e.practice,'')) LIKE ${'%' + t + '%'}
                 OR lower(COALESCE(e.industry,'')) LIKE ${'%' + t + '%'})`,
        ),
        sql` OR `,
      )})`
    : sql``;

  const res = await db.execute(sql`
    SELECT
      e.person_id, p.name, p.role, e.practice, e.geography, e.topic,
      e.engagement_count, e.months_since_last, e.seniority, e.availability, e.at_risk
    FROM app.expertise e
    JOIN app.people p ON p.id = e.person_id
    WHERE TRUE ${textFilter}
  `);

  const seniorityRank: Record<string, number> = {
    Partner: 20, Principal: 16, Manager: 12, Consultant: 8,
  };
  const availBump: Record<string, number> = { available: 15, limited: 7, booked: 0 };

  const scored = (res.rows as Array<Record<string, unknown>>)
    .map((r) => {
      const depth = Number(r.engagement_count ?? 1);
      const months = Number(r.months_since_last ?? 0);
      const seniority = (r.seniority as string) ?? null;
      const availability = (r.availability as string) ?? null;
      // depth up to 40, recency up to 25 (fresher = higher), seniority up to 20, availability up to 15
      const depthScore = Math.min(40, depth * 8);
      const recencyScore = Math.max(0, 25 - months); // 0 months => 25, 25+ => 0
      const senScore = seniority ? (seniorityRank[seniority] ?? 8) : 8;
      const availScore = availability ? (availBump[availability] ?? 0) : 0;
      const score = Math.min(100, depthScore + recencyScore + senScore + availScore);
      const reasons: string[] = [];
      reasons.push(`${depth} relevant ${depth === 1 ? 'engagement' : 'engagements'}`);
      reasons.push(months === 0 ? 'active now' : `last ${months} mo ago`);
      if (availability === 'available') reasons.push('available');
      return {
        personId: r.person_id as string,
        name: r.name as string,
        role: (r.role as string) ?? null,
        practice: (r.practice as string) ?? null,
        geography: (r.geography as string) ?? null,
        topic: r.topic as string,
        engagementCount: depth,
        monthsSinceLast: months,
        seniority,
        availability,
        atRisk: Boolean(r.at_risk),
        expertScore: Math.round(score),
        reason: reasons.join(' · '),
      };
    })
    .sort((a, b) => b.expertScore - a.expertScore);
  return { experts: scored.slice(0, limit), total: scored.length };
}

// Topics grouped by practice so a person's expertise aligns with their
// practice. Each entry is [topic, industry]. Kept broad enough that a topic
// search matches a realistically large slice of the bench.
const TOPICS_BY_PRACTICE: Record<string, Array<[string, string]>> = {
  Strategy: [
    ['Market Entry', 'Consumer Goods'],
    ['Growth Strategy', 'Retail'],
    ['Pricing Strategy', 'Consumer Goods'],
    ['Digital Transformation', 'Technology'],
    ['New Market Expansion', 'Industrials'],
    ['Corporate Strategy', 'Financial Services'],
  ],
  Operations: [
    ['Cost Transformation', 'Industrials'],
    ['Supply Chain', 'Industrials'],
    ['Operating Model', 'Financial Services'],
    ['Profit Maximization', 'Retail'],
    ['Process Improvement', 'Healthcare & Pharma'],
  ],
  'Deal Advisory': [
    ['M&A Due Diligence', 'Financial Services'],
    ['Valuation', 'Financial Services'],
    ['Post-Merger Integration', 'Technology'],
    ['Carve-Out', 'Industrials'],
  ],
  'Risk & Regulatory': [
    ['Regulatory Response', 'Healthcare & Pharma'],
    ['Risk Management', 'Financial Services'],
    ['Compliance Review', 'Financial Services'],
    ['Data Privacy', 'Technology'],
  ],
};
const ALL_TOPICS = Object.values(TOPICS_BY_PRACTICE).flat();
const SENIORITY_BY_ROLE: Record<string, string> = {
  Partner: 'Partner',
  Approver: 'Partner',
  'Content Manager': 'Manager',
  'End-User': 'Consultant',
};

export async function seedExpertise(db: AppDb): Promise<void> {
  const res = await db.execute(sql`SELECT COUNT(*)::int AS n FROM app.expertise`);
  if (Number((res.rows[0] as { n: number })?.n ?? 0) > 0) return;

  // Pull the WHOLE bench (not a 40-row sample) so the expert pool is
  // realistically deep — the app distils it to a top-100 shortlist.
  const people = await db.execute(sql`
    SELECT id, practice, geography, role FROM app.people
    WHERE role IS NOT NULL ORDER BY id
  `);
  const rows = people.rows as Array<{
    id: string;
    practice: string | null;
    geography: string | null;
    role: string | null;
  }>;
  if (rows.length === 0) return;

  const avails = ['available', 'limited', 'booked'];
  const fallbackSeniority = ['Consultant', 'Manager', 'Principal', 'Partner'];

  // Build one big VALUES list, then insert in chunks (fast at boot).
  const tuples: ReturnType<typeof sql>[] = [];
  let i = 0;
  for (const person of rows) {
    const pool = TOPICS_BY_PRACTICE[person.practice ?? ''] ?? ALL_TOPICS;
    // 1–4 topics each → hundreds/thousands of person-topic expertise rows.
    const nTopics = 1 + (i % 4);
    const seen = new Set<string>();
    for (let k = 0; k < nTopics; k++) {
      const [topic, industry] = pool[(i + k) % pool.length];
      if (seen.has(topic)) continue;
      seen.add(topic);
      const depth = 1 + ((i * 7 + k * 3) % 9); // 1..9 engagements
      const months = (i * 5 + k * 11) % 40; // 0..39 months since last
      const seniority =
        SENIORITY_BY_ROLE[person.role ?? ''] ?? fallbackSeniority[(i + k) % fallbackSeniority.length];
      const availability = avails[(i + k) % avails.length];
      const atRisk = depth >= 6 && months >= 18; // deep, but not recently codified
      tuples.push(
        sql`(${person.id}, ${topic}, ${person.practice ?? 'Strategy'}, ${industry}, ${
          person.geography ?? 'EMEA'
        }, ${depth}, ${months}, ${seniority}, ${availability}, ${atRisk})`,
      );
    }
    i++;
  }

  const CHUNK = 200;
  for (let c = 0; c < tuples.length; c += CHUNK) {
    const chunk = tuples.slice(c, c + CHUNK);
    await db.execute(sql`
      INSERT INTO app.expertise
        (person_id, topic, practice, industry, geography, engagement_count,
         months_since_last, seniority, availability, at_risk)
      VALUES ${sql.join(chunk, sql`, `)}
      ON CONFLICT (person_id, topic) DO NOTHING
    `);
  }
}

export async function seedGovernance(db: AppDb): Promise<void> {
  await seedTaxonomy(db);
  await seedSalesforce(db);
  await seedExpertise(db);
  await seedTaxonomyManager(db);
  await seedSubIndustries(db);
}
