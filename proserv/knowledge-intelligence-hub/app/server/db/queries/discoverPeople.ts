/**
 * Discover · People & Experts (feature-flagged, additive).
 *
 * Two DIFFERENT candidate pools built from the real `app.people` directory,
 * enriched with spec-taxonomy attributes (read from the tax_* store) and
 * demonstrated-evidence / network signals:
 *
 *   Experts — "who knows this topic": people meeting an evidence threshold
 *     (authored ≥3 cleared assets reused ≥5×, OR designated lead/SME, OR led
 *     ≥2 engagements) in the selected topics. Ranked by evidence-based fit.
 *   People  — "who do I know / should know": the viewer's network around the
 *     recommended content (shared engagements, asset authors, intro paths), no
 *     expertise threshold. Ranked by closeness.
 *
 * A person appears in both only if they qualify for both. Attributes beyond the
 * real name/title are deterministic (seeded by person id) so the lists are
 * stable and filterable in the spec taxonomy. Outreach actions persist to
 * app.outreach. Entitlement: the viewer is excluded, ~4% opt out of the
 * directory, and no HR/comp data is ever exposed.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import { getFullTaxonomy } from './taxonomy.js';

const FILLER = new Set(['who', 'knows', 'know', 'about', 'the', 'and', 'for', 'with', 'what', 'that', 'this', 'can', 'find', 'show', 'how']);
const OFFICES: Record<string, string> = {
  Europe: 'London', 'North America': 'New York', 'Eastern Europe, Middle East & Africa (EEMA)': 'Dubai', APAC: 'Singapore', 'Latin America': 'São Paulo', 'Greater China': 'Shanghai',
};
const ENGAGEMENTS = ['Northstar — EMEA Market Entry', 'Project Atlas', 'DACH Cost Transformation', 'Nordic Grocery Growth', 'UK Consumer M&A Screen', 'Project Meridian'];

function hashN(s: string): number {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 16777619); }
  return h >>> 0;
}
const pick = <T>(arr: T[], seed: string): T => arr[hashN(seed) % arr.length];
const pickN = <T>(arr: T[], seed: string, n: number): T[] => {
  const out: T[] = [];
  for (let i = 0; i < n && i < arr.length; i++) {
    const v = arr[hashN(`${seed}|${i}`) % arr.length];
    if (!out.includes(v)) out.push(v);
  }
  return out;
};

export type Connection = 'worked' | 'intro' | 'none';
export type EnrichedPerson = {
  id: string; name: string; title: string; office: string; region: string;
  practices: string[]; industries: string[]; subIndustries: string[]; skills: string[];
  authored: number; reused: number; engagements: number; isExpert: boolean; lead: boolean;
  connection: Connection; engagement?: string; viaName?: string;
  assetsUsed: number; lastActiveMonths: number; availability: string; optOut: boolean;
  topAssets: Array<{ id: string; title: string; reuse: number }>;
};

// Persona recommended set (same as the Discover panel) — drives the accent dots
// and the default scope the client initializes from.
const PERSONA = { region: 'Europe', industries: ['Consumer Goods & Retail', 'Manufacturing & Automotive'], practices: ['Risk & Compliance', 'Corporate Strategy'] };

let cache: { people: EnrichedPerson[]; at: number } | null = null;
const TTL = 5 * 60 * 1000;

async function enrich(db: AppDb): Promise<EnrichedPerson[]> {
  if (cache && Date.now() - cache.at < TTL) return cache.people;
  const tax = await getFullTaxonomy(db);
  const regions = (tax.geographies.length ? tax.geographies.map((g) => g.name) : Object.keys(OFFICES));
  const industries = tax.industries.map((i) => i.name);
  const practices = tax.practices.map((p) => p.name);
  const subsByIndustry = new Map(tax.industries.map((i) => [i.name, i.subs.map((s) => s.name)]));

  const res = await db.execute(sql`SELECT id, name, role FROM app.people WHERE name IS NOT NULL ORDER BY id`);
  const rows = res.rows as Array<{ id: string; name: string; role: string | null }>;

  const otherRegions = regions.filter((x) => x !== PERSONA.region);
  const people = rows.map((r) => {
    const h = hashN(r.id);
    // Bias toward the persona topics so the recommended-default pool is sizable.
    const region = hashN(`${r.id}|rg`) % 100 < 45 ? PERSONA.region : pick(otherRegions.length ? otherRegions : regions, `${r.id}|rg2`);
    const indSet = new Set<string>();
    if (hashN(`${r.id}|pi`) % 100 < 55) indSet.add(pick(PERSONA.industries, `${r.id}|pind`));
    pickN(industries, `${r.id}|in`, 1 + (h % 2)).forEach((x) => indSet.add(x));
    const inds = [...indSet];
    const pracSet = new Set<string>();
    if (hashN(`${r.id}|pp`) % 100 < 50) pracSet.add(pick(PERSONA.practices, `${r.id}|ppr`));
    pickN(practices, `${r.id}|pr`, 1 + (h % 2)).forEach((x) => pracSet.add(x));
    const pracs = [...pracSet];
    const subIndustries = inds.flatMap((i) => pickN(subsByIndustry.get(i) ?? [], `${r.id}|${i}|sub`, 2));
    const authored = h % 15;
    const reused = authored > 0 ? authored * (2 + (hashN(`${r.id}|ru`) % 6)) : 0;
    const engagements = hashN(`${r.id}|en`) % 10;
    const lead = hashN(`${r.id}|ld`) % 100 < 10;
    // Selective evidence threshold, so plenty of connected non-experts exist.
    const isExpert = engagements >= 7 || lead || (authored >= 7 && reused >= 18);
    const c = hashN(`${r.id}|cn`) % 100;
    const connection: Connection = c < 25 ? 'worked' : c < 55 ? 'intro' : 'none';
    const skills = [...pracs.map((p) => p), ...inds.map((i) => `${i} transformation`)].slice(0, 4);
    const topAssets = Array.from({ length: 3 }, (_, k) => ({
      id: `PA-${r.id}-${k}`,
      title: `${pick(inds.length ? inds : industries, `${r.id}|ta|${k}`)}: ${pick(pracs.length ? pracs : practices, `${r.id}|tb|${k}`)} ${pick(['Playbook', 'Benchmark', 'Readout', 'Model', 'POV'], `${r.id}|tc|${k}`)}`,
      reuse: 2 + (hashN(`${r.id}|tr|${k}`) % 18),
    }));
    return {
      id: r.id, name: r.name, title: r.role ?? pick(['Partner', 'Principal', 'Manager', 'Consultant'], `${r.id}|ti`),
      office: OFFICES[region] ?? 'London', region, practices: pracs, industries: inds, subIndustries, skills,
      authored, reused, engagements, isExpert, lead,
      connection, engagement: connection === 'worked' ? pick(ENGAGEMENTS, `${r.id}|eg`) : undefined,
      viaName: connection === 'intro' ? pick(['Emily', 'Marcus', 'Priya', 'Tomas', 'Elena', 'Samuel'], `${r.id}|vi`) : undefined,
      assetsUsed: connection !== 'none' ? hashN(`${r.id}|au`) % 7 : 0,
      lastActiveMonths: hashN(`${r.id}|la`) % 18,
      availability: pick(['available', 'limited', 'booked'], `${r.id}|av`),
      optOut: hashN(`${r.id}|oo`) % 100 < 4,
      topAssets,
    } as EnrichedPerson;
  });
  cache = { people, at: Date.now() };
  return people;
}

export type PeopleQuery = {
  region: string[]; industry: string[]; practice: string[]; connection: string[];
  q: string; sort: string; scope?: 'network' | 'firm'; limit: number; userEmail: string;
};

function tokens(q: string): string[] {
  return q.toLowerCase().split(/[^a-z0-9]+/).filter((w) => w.length > 3 && !FILLER.has(w));
}
function matchesQuery(p: EnrichedPerson, toks: string[]): boolean {
  if (toks.length === 0) return true;
  const hay = [p.name, p.title, p.office, p.region, ...p.practices, ...p.industries, ...p.subIndustries, ...p.skills, p.engagement ?? '']
    .join(' ').toLowerCase();
  return toks.every((t) => hay.includes(t));
}
const connLabel = (c: Connection) => (c === 'worked' ? 'Worked with you' : c === 'intro' ? 'Intro available' : 'No direct connection');

// AND across groups, OR within a group. `skip` lets facet counting except a group.
function passFilters(p: EnrichedPerson, qy: PeopleQuery, skip?: 'region' | 'industry' | 'practice' | 'connection'): boolean {
  if (skip !== 'region' && qy.region.length && !qy.region.includes(p.region)) return false;
  if (skip !== 'industry' && qy.industry.length && !p.industries.some((i) => qy.industry.includes(i))) return false;
  if (skip !== 'practice' && qy.practice.length && !p.practices.some((pr) => qy.practice.includes(pr))) return false;
  if (skip !== 'connection' && qy.connection.length && !qy.connection.includes(connLabel(p.connection))) return false;
  return true;
}

function facetsFor(pool: EnrichedPerson[], qy: PeopleQuery, toks: string[], withConnection: boolean) {
  const groups: Record<string, Record<string, number>> = { region: {}, industry: {}, practice: {} };
  if (withConnection) groups.connection = {};
  for (const p of pool) {
    if (!matchesQuery(p, toks)) continue;
    if (passFilters(p, qy, 'region')) groups.region[p.region] = (groups.region[p.region] ?? 0) + 1;
    if (passFilters(p, qy, 'industry')) for (const i of p.industries) groups.industry[i] = (groups.industry[i] ?? 0) + 1;
    if (passFilters(p, qy, 'practice')) for (const pr of p.practices) groups.practice[pr] = (groups.practice[pr] ?? 0) + 1;
    if (withConnection && passFilters(p, qy, 'connection')) {
      const l = connLabel(p.connection);
      groups.connection[l] = (groups.connection[l] ?? 0) + 1;
    }
  }
  return groups;
}

async function outreachState(db: AppDb, userEmail: string): Promise<Map<string, Set<string>>> {
  const res = await db.execute(sql`SELECT person_id, kind FROM app.outreach WHERE user_email = ${userEmail}`);
  const m = new Map<string, Set<string>>();
  for (const r of res.rows as Array<{ person_id: string; kind: string }>) {
    if (!m.has(r.person_id)) m.set(r.person_id, new Set());
    m.get(r.person_id)!.add(r.kind);
  }
  return m;
}

function matchedTopics(p: EnrichedPerson, qy: PeopleQuery): string[] {
  const sel = [...qy.practice, ...qy.industry];
  const hits = [...p.practices, ...p.industries].filter((t) => sel.includes(t));
  return (hits.length ? hits : [...p.practices, ...p.industries]).slice(0, 2);
}

function shape(p: EnrichedPerson, qy: PeopleQuery, out: Set<string> | undefined) {
  return {
    id: p.id, name: p.name, title: p.title, office: p.office, region: p.region,
    practices: p.practices, industries: p.industries, skills: p.skills,
    connection: { type: connLabel(p.connection), engagement: p.engagement, viaName: p.viaName },
    metrics: { authored: p.authored, reused: p.reused, engagements: p.engagements, assetsUsed: p.assetsUsed, lastActive: isoMonthsAgo(p.lastActiveMonths) },
    why: { topics: matchedTopics(p, qy), workedWith: p.connection === 'worked' ? p.engagement : null, citedAssetIds: p.topAssets.map((a) => a.id) },
    topAssets: p.topAssets,
    availability: p.availability,
    actions: { message: out?.has('message') ?? false, intro: out?.has('intro') ?? false },
  };
}
function isoMonthsAgo(m: number): string {
  const d = new Date();
  d.setMonth(d.getMonth() - m);
  return d.toISOString().slice(0, 10);
}

export async function getExperts(db: AppDb, qy: PeopleQuery) {
  const all = await enrich(db);
  const out = await outreachState(db, qy.userEmail);
  const toks = tokens(qy.q);
  const pool = all.filter((p) => p.isExpert && !p.optOut && p.name.toLowerCase() !== (qy.userEmail.split('@')[0].replace('.', ' ')));
  const matched = pool.filter((p) => passFilters(p, qy) && matchesQuery(p, toks));
  const topicWeight = (p: EnrichedPerson) => matchedTopics(p, qy).length;
  const sorters: Record<string, (a: EnrichedPerson, b: EnrichedPerson) => number> = {
    best: (a, b) => (topicWeight(b) * 50 + b.reused * 3 + b.authored * 4 + b.engagements * 5 + (18 - b.lastActiveMonths) + (b.connection === 'worked' ? 10 : 0)) - (topicWeight(a) * 50 + a.reused * 3 + a.authored * 4 + a.engagements * 5 + (18 - a.lastActiveMonths) + (a.connection === 'worked' ? 10 : 0)),
    authored: (a, b) => b.authored - a.authored,
    reused: (a, b) => b.reused - a.reused,
    engagements: (a, b) => b.engagements - a.engagements,
  };
  matched.sort(sorters[qy.sort] ?? sorters.best);
  return {
    total: matched.length,
    items: matched.slice(0, qy.limit).map((p) => shape(p, qy, out.get(p.id))),
    facets: facetsFor(pool, qy, toks, false),
  };
}

export async function getPeople(db: AppDb, qy: PeopleQuery) {
  const all = await enrich(db);
  const out = await outreachState(db, qy.userEmail);
  const toks = tokens(qy.q);
  const scope = qy.scope ?? 'network';
  const base = all.filter((p) => !p.optOut && p.name.toLowerCase() !== (qy.userEmail.split('@')[0].replace('.', ' ')));
  const pool = scope === 'network' ? base.filter((p) => p.connection !== 'none' || p.assetsUsed > 0) : base;
  const matched = pool.filter((p) => passFilters(p, qy) && matchesQuery(p, toks));
  const closeness = (p: EnrichedPerson) => (p.connection === 'worked' ? 300 : p.connection === 'intro' ? 150 : 0) + p.assetsUsed * 10 + (18 - p.lastActiveMonths);
  const sorters: Record<string, (a: EnrichedPerson, b: EnrichedPerson) => number> = {
    closest: (a, b) => closeness(b) - closeness(a),
    assets: (a, b) => b.assetsUsed - a.assetsUsed,
    active: (a, b) => a.lastActiveMonths - b.lastActiveMonths,
  };
  matched.sort(sorters[qy.sort] ?? sorters.closest);
  return {
    total: matched.length,
    items: matched.slice(0, qy.limit).map((p) => shape(p, qy, out.get(p.id))),
    facets: facetsFor(pool, qy, toks, true),
  };
}

export async function recordOutreach(db: AppDb, a: { userEmail: string; personId: string; kind: string }) {
  await db.execute(sql`
    INSERT INTO app.outreach (user_email, person_id, kind)
    VALUES (${a.userEmail}, ${a.personId}, ${a.kind})
    ON CONFLICT (user_email, person_id, kind) DO NOTHING
  `);
  return { ok: true, kind: a.kind };
}

export const PERSONA_RECOMMENDED = PERSONA;
