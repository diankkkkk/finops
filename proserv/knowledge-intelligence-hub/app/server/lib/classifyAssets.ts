/**
 * AI taxonomy tagging. Classifies every asset against the live Taxonomy Manager
 * with the `ai_classify` AI Function on the SQL warehouse, and stores one row
 * per asset in app.asset_taxonomy (practice › sub-practice, industry ›
 * sub-industry, geography). Discover's filters, counts and keyword search all
 * read these tags.
 *
 * - Hierarchical axes are classified in ONE call each with combined
 *   "Parent › Child" labels, so the sub-level is always consistent with its
 *   parent (ai_classify allows up to 500 labels).
 * - Rows are sent inline (VALUES) in batches, so assets that live only in
 *   Lakebase (synthetic volume, uploads) are covered too.
 * - Each row records the taxonomy hash it was classified against; after a
 *   Taxonomy Manager edit every row is stale and a re-run re-tags it.
 * - Non-forced runs only tag assets that are missing or stale.
 */
import { createHash } from 'node:crypto';
import { sql } from 'drizzle-orm';
import type { AppDb } from '../db/index.js';
import { execSql } from '../db/sync.js';
import { getFullTaxonomy, type FullTaxonomy } from '../db/queries/taxonomy.js';

const SEP = ' › ';
const BATCH = 200;
const CONCURRENCY = 4;
const MAX_TEXT = 3000;

export type ClassifyStatus = {
  state: 'idle' | 'running' | 'done' | 'failed';
  total: number;
  done: number;
  startedAt: string | null;
  finishedAt: string | null;
  error: string | null;
};

let status: ClassifyStatus = { state: 'idle', total: 0, done: 0, startedAt: null, finishedAt: null, error: null };
let running: Promise<void> | null = null;

export const classifyStatus = (): ClassifyStatus => ({ ...status });

type Labels = { practice: string[]; industry: string[]; geography: string[]; hash: string };

function labelsFor(t: FullTaxonomy): Labels {
  const nested = (groups: FullTaxonomy['practices']) =>
    groups.flatMap((g) => (g.subs.length ? g.subs.map((s) => `${g.name}${SEP}${s.name}`) : [g.name]));
  const practice = nested(t.practices);
  const industry = nested(t.industries);
  const geography = t.geographies.map((g) => g.name);
  const hash = createHash('sha1').update(JSON.stringify([practice, industry, geography])).digest('hex').slice(0, 12);
  return { practice, industry, geography, hash };
}

/** Databricks SQL string literal (backslash is the escape character). */
const lit = (s: string) => `'${s.replace(/\\/g, '\\\\').replace(/'/g, "\\'")}'`;

const INSTRUCTIONS =
  'Classify a consulting firm knowledge asset into the firm taxonomy. The source metadata (practice, industry, geography) ' +
  'is a strong hint: map it to the closest label. EMEA means Europe unless the text names Eastern Europe, the Middle East or Africa. ' +
  'Americas means North America unless the text names Latin America or a Latin American country.';

function buildStatement(rows: Array<{ id: string; text: string }>, l: Labels): string {
  const opts = `map('version', '2.0', 'instructions', ${lit(INSTRUCTIONS)})`;
  const call = (labels: string[]) => `ai_classify(t, ${lit(JSON.stringify(labels))}, ${opts}):response[0]::string`;
  const values = rows.map((r) => `(${lit(r.id)}, ${lit(r.text)})`).join(',\n');
  return `SELECT id,
  ${call(l.practice)} AS practice,
  ${call(l.industry)} AS industry,
  ${call(l.geography)} AS geography
FROM VALUES
${values}
AS v(id, t)`;
}

const split = (v: string | null | undefined): [string | null, string | null] => {
  if (!v) return [null, null];
  const i = v.indexOf(SEP);
  return i < 0 ? [v, null] : [v.slice(0, i), v.slice(i + SEP.length)];
};

async function assetsToTag(db: AppDb, hash: string, opts: { force?: boolean; ids?: string[] }) {
  const idFilter = opts.ids?.length
    ? sql`AND a.id = ANY(${sql`ARRAY[${sql.join(opts.ids.map((i) => sql`${i}`), sql`, `)}]::text[]`})`
    : sql``;
  const staleFilter = opts.force ? sql`` : sql`AND (t.asset_id IS NULL OR t.taxonomy_hash <> ${hash})`;
  const res = await db.execute(sql`
    SELECT a.id,
           concat_ws(' | ', a.title, a.content_type, a.asset_category, a.format, a.topic_area, a.topic_sub,
                     'practice: ' || a.practice, 'industry: ' || a.industry, 'geography: ' || a.geography,
                     'engagement: ' || a.engagement_name, left(coalesce(a.doc_text, a.body_md), ${MAX_TEXT})) AS text
    FROM app.assets a
    LEFT JOIN app.asset_taxonomy t ON t.asset_id = a.id
    WHERE true ${idFilter} ${staleFilter}
    ORDER BY a.id
  `);
  return (res.rows as Array<{ id: string; text: string | null }>).map((r) => ({
    id: r.id,
    text: (r.text ?? r.id).slice(0, MAX_TEXT),
  }));
}

async function runBatches(db: AppDb, warehouseId: string, rows: Array<{ id: string; text: string }>, l: Labels) {
  const batches: Array<typeof rows> = [];
  for (let i = 0; i < rows.length; i += BATCH) batches.push(rows.slice(i, i + BATCH));
  let next = 0;
  const worker = async () => {
    while (next < batches.length) {
      const batch = batches[next++];
      const out = await execSql<{ id: string; practice: string | null; industry: string | null; geography: string | null }>(
        warehouseId,
        buildStatement(batch, l),
      );
      for (const r of out) {
        const [practice, subPractice] = split(r.practice);
        const [industry, subIndustry] = split(r.industry);
        await db.execute(sql`
          INSERT INTO app.asset_taxonomy (asset_id, practice, sub_practice, industry, sub_industry, geography, taxonomy_hash, classified_at)
          VALUES (${r.id}, ${practice}, ${subPractice}, ${industry}, ${subIndustry}, ${r.geography ?? null}, ${l.hash}, now())
          ON CONFLICT (asset_id) DO UPDATE SET
            practice = EXCLUDED.practice, sub_practice = EXCLUDED.sub_practice,
            industry = EXCLUDED.industry, sub_industry = EXCLUDED.sub_industry,
            geography = EXCLUDED.geography, taxonomy_hash = EXCLUDED.taxonomy_hash,
            classified_at = EXCLUDED.classified_at
        `);
      }
      status.done += batch.length;
    }
  };
  await Promise.all(Array.from({ length: Math.min(CONCURRENCY, batches.length) }, worker));
}

/**
 * Tag assets in the background. Returns immediately if a run is in progress.
 * `ids` limits the run to specific assets (e.g. a fresh upload).
 */
export function classifyAssets(db: AppDb, opts: { force?: boolean; ids?: string[] } = {}): Promise<void> {
  if (running) return running;
  const warehouseId = process.env.DATABRICKS_WAREHOUSE_ID;
  if (!warehouseId) {
    status = { ...status, state: 'failed', error: 'DATABRICKS_WAREHOUSE_ID not set' };
    return Promise.resolve();
  }
  running = (async () => {
    const started = Date.now();
    try {
      const l = labelsFor(await getFullTaxonomy(db));
      const rows = await assetsToTag(db, l.hash, opts);
      status = { state: 'running', total: rows.length, done: 0, startedAt: new Date().toISOString(), finishedAt: null, error: null };
      if (rows.length) await runBatches(db, warehouseId, rows, l);
      status = { ...status, state: 'done', finishedAt: new Date().toISOString() };
      console.log(`[classify] tagged ${rows.length} assets with ai_classify in ${Math.round((Date.now() - started) / 1000)}s`);
    } catch (e) {
      status = { ...status, state: 'failed', finishedAt: new Date().toISOString(), error: (e as Error).message };
      console.error('[classify] failed:', (e as Error).message);
    } finally {
      running = null;
    }
  })();
  return running;
}

/** Tag counts per taxonomy hash — how many assets are tagged against the current taxonomy. */
export async function classifyCoverage(db: AppDb): Promise<{ assets: number; tagged: number; stale: number }> {
  const l = labelsFor(await getFullTaxonomy(db));
  const r = await db.execute(sql`
    SELECT COUNT(*)::int AS assets,
           COUNT(t.asset_id) FILTER (WHERE t.taxonomy_hash = ${l.hash})::int AS tagged,
           COUNT(t.asset_id) FILTER (WHERE t.taxonomy_hash <> ${l.hash})::int AS stale
    FROM app.assets a LEFT JOIN app.asset_taxonomy t ON t.asset_id = a.id
  `);
  return r.rows[0] as { assets: number; tagged: number; stale: number };
}
