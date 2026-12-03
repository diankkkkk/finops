/**
 * Manage & Measure (admin stage) — one page, two modes switched by a text
 * toggle:
 *   • Manage  — what needs curation right now (never-reused by practice, a
 *               curation worklist of stale assets + near-duplicate clusters).
 *   • Measure — is it working, and is it safe (reuse/search trend, search-
 *               success three ways, search-vs-reuse, agent audit, governance).
 *
 * Firm-wide admin view (not personalized like Discover). The header and the
 * governed/cited Ask-Genie panel persist across modes; the chart, KPI tiles and
 * work surface swap together. Practices are read from the Taxonomy Manager store
 * (same source as Discover + Intake). Metric values are the demo seed set and
 * are internally consistent (age buckets sum to total; search levels nest;
 * tiles reconcile with the charts). Library design system throughout.
 */
import { useEffect, useState } from 'react';
import {
  Check,
  Send,
  Sparkles,
  X,
  Trash2,
  GitMerge,
  UserCog,
  Eraser,
} from 'lucide-react';
import { useSession } from '@/lib/api';
import { ChevronHeader } from '@/shell/ChevronHeader';
import { fetchTaxonomyManager } from '@/lib/returns';
import { dockController } from '@/chat/dockController';
import { PAL, SERIF, hairline, amberWash } from '@/shared/libraryTheme';
import { ConfigureMode } from '@/features/scope/ConfigureMode';
import { TaxonomyManager } from '@/intake/TaxonomyManager';
import { ActivityLog } from './ActivityLog';

// Health hues — used ONLY to encode health, never decoratively.
const HEALTH = { good: '#3E6B4F', watch: '#B5540A', bad: '#B5423A' } as const;
// Never-reused %: ≤30 good, 31–49 watch, ≥50 bad.
const reuseHealth = (neverPct: number) =>
  neverPct >= 50 ? HEALTH.bad : neverPct >= 31 ? HEALTH.watch : HEALTH.good;

const cardStyle: React.CSSProperties = { background: PAL.surface, border: hairline, borderRadius: 12 };
// One shared bar-row grid everywhere so edges line up: label / bar / value.
const BAR_GRID = '192px 1fr 46px';
const TOTAL_ASSETS = 38_500;

// % of each practice's assets never reused (seed; keyed by practice name).
const NEVER_REUSED: Record<string, number> = {
  'Corporate Strategy': 14,
  Operations: 29,
  'Organization / People': 36,
  'Technology / Digital': 42,
  'Marketing & Sales / Commercial': 45,
  'M&A / Corporate Finance': 48,
  'Risk & Compliance': 50,
  'Sustainability / ESG': 56,
  'Public Sector / Government': 61,
};

// Per-practice reuse rate + search-success (the firm-wide 62% / 88% is the
// weighted blend of these). Lets Measure break the headline down by practice.
const PRACTICE_METRICS: Record<string, { reuse: number; search: number }> = {
  'Corporate Strategy': { reuse: 71, search: 92 },
  Operations: { reuse: 64, search: 89 },
  'Technology / Digital': { reuse: 58, search: 90 },
  'M&A / Corporate Finance': { reuse: 60, search: 87 },
  'Marketing & Sales / Commercial': { reuse: 55, search: 85 },
  'Organization / People': { reuse: 57, search: 84 },
  'Risk & Compliance': { reuse: 52, search: 86 },
  'Sustainability / ESG': { reuse: 49, search: 82 },
  'Public Sector / Government': { reuse: 44, search: 80 },
};
const FIRM_REUSE = 62;
const FIRM_SEARCH = 88;

// ── Manage seed data ─────────────────────────────────────────────────────────
const AGE_BUCKETS: { label: string; n: number; hue: string }[] = [
  { label: 'Under 6 mo', n: 14_628, hue: PAL.taupe },
  { label: '6–18 mo', n: 20_412, hue: HEALTH.good },
  { label: '18 mo – 3 yr', n: 2_690, hue: HEALTH.watch },
  { label: '3 yr +', n: 770, hue: HEALTH.bad },
];
type StaleItem = { id: string; title: string; practice: string; tier: number; months: number };
const STALE_SEED: StaleItem[] = [
  { id: 's1', title: 'EMEA Banking Cost-to-Serve Benchmark', practice: 'Risk & Compliance', tier: 2, months: 41 },
  { id: 's2', title: 'Public Sector Grants Operating Model', practice: 'Public Sector / Government', tier: 1, months: 52 },
  { id: 's3', title: 'ESG Disclosure Readiness Playbook', practice: 'Sustainability / ESG', tier: 1, months: 44 },
  { id: 's4', title: 'Carve-out TSA Framework (2022)', practice: 'M&A / Corporate Finance', tier: 2, months: 38 },
  { id: 's5', title: 'Legacy ERP Migration Lessons', practice: 'Technology / Digital', tier: 1, months: 33 },
  { id: 's6', title: 'Loyalty Program Economics Model', practice: 'Marketing & Sales / Commercial', tier: 2, months: 29 },
  { id: 's7', title: 'Nuclear Decommissioning Cost POV', practice: 'Public Sector / Government', tier: 3, months: 61 },
  { id: 's8', title: 'AML Model Risk Validation Guide', practice: 'Risk & Compliance', tier: 2, months: 36 },
];
type DupCluster = { id: string; title: string; practice: string; copies: number };
const DUP_SEED: DupCluster[] = [
  { id: 'd1', title: 'Market Entry Diligence Template', practice: 'Corporate Strategy', copies: 6 },
  { id: 'd2', title: 'PMI 100-Day Plan', practice: 'M&A / Corporate Finance', copies: 4 },
  { id: 'd3', title: 'Supply Chain Network Model', practice: 'Operations', copies: 3 },
  { id: 'd4', title: 'Cloud TCO Calculator', practice: 'Technology / Digital', copies: 5 },
];

// ── Measure seed data ────────────────────────────────────────────────────────
const REUSE_TREND = [41, 43, 45, 47, 49, 50, 51, 52, 54, 57, 59, 62];
const SEARCH_TREND = [74, 75, 77, 78, 80, 81, 83, 84, 85, 86, 87, 88];
const SEARCH_LEVELS = [
  { level: 'Level 1', name: 'Click-through', pct: 94, n: 20_116, def: "They opened any result. Easiest to capture, but weak: a click doesn't mean the result helped.", tag: 'Upper bound', tagColor: PAL.muted, headline: false },
  { level: 'Level 2', name: 'Click and stay', pct: 88, n: 18_832, def: "They opened a result and didn't search again within about a minute. The usual standard.", tag: 'Headline metric', tagColor: PAL.amber, headline: true },
  { level: 'Level 3', name: 'Click and reuse', pct: 36, n: 7_704, def: 'They opened a result and later used the asset in a deliverable. Strongest signal.', tag: 'Where it meets reuse', tagColor: HEALTH.good, headline: false },
];
const TOTAL_SEARCHES = 21_400;
const COMPARE_ROWS: [string, string, string][] = [
  ['What it counts', 'Searches', 'Assets'],
  ['Question it answers', 'Can people find what exists?', 'Does what exists get used in real work?'],
  ['Today', '88% of 21,400 searches ended with a result opened & kept', '62% of 38,500 assets reused in ≥1 deliverable'],
  ['A low number means', 'Findability problem: tagging, ranking, or search terms', 'Value problem: content is stale, irrelevant, or low quality'],
  ['Who acts on it', 'Taxonomy & search owners', 'Practice leads & curators'],
];

type Mode = 'taxonomy' | 'manage' | 'measure' | 'configure' | 'activity';

const MODE_LABEL: Record<Mode, string> = {
  taxonomy: 'Taxonomy Manager',
  manage: 'Manage',
  measure: 'Measure',
  configure: 'Configure Search Ontology',
  activity: 'Activity Log',
};

export function MeasureView() {
  const { config: cfg } = useSession();
  const [mode, setMode] = useState<Mode>('taxonomy');
  const [practices, setPractices] = useState<string[]>([]);
  const [ask, setAsk] = useState('');

  useEffect(() => {
    fetchTaxonomyManager()
      .then((t) => setPractices(t.practices.map((p) => p.name)))
      .catch(() => setPractices(Object.keys(NEVER_REUSED)));
  }, []);

  function submitAsk() {
    const q = ask.trim();
    if (!q) return;
    dockController.newAndSend(q);
    setAsk('');
  }

  return (
    <div className="h-full flex flex-col">
      <ChevronHeader active="measure" />
      <div className="flex-1 min-h-0 overflow-y-auto">
      <div className="mx-auto w-full max-w-6xl px-6 py-8">

      <div
        className="p-5 sm:p-7"
        style={{ background: PAL.paper, color: PAL.navy, border: hairline, borderRadius: 16 }}
      >
        {/* 1 — Header */}
        <div className="flex items-start justify-between gap-4">
          <div>
            <h1 className="text-[28px] font-semibold leading-tight" style={{ fontFamily: SERIF, color: PAL.navy }}>
              Manage &amp; Measure
            </h1>
            <p className="text-sm mt-1.5 max-w-3xl" style={{ color: PAL.muted }}>
              Firm-wide knowledge base health. Not personalized like Discover — this is the admin view across all{' '}
              {TOTAL_ASSETS.toLocaleString()} assets. Ask Genie in plain language; every answer is cited.
            </p>
          </div>
        </div>

        {/* 2 — Mode toggle */}
        <div className="mt-5 flex items-center justify-between" style={{ borderBottom: hairline }}>
          <div className="flex items-center gap-6">
            {(['taxonomy', 'manage', 'measure', ...(cfg?.scope_logic_v2 && cfg?.scopeAdmin ? ['configure' as Mode] : []), 'activity'] as Mode[]).map((m) => (
              <button
                key={m}
                onClick={() => setMode(m)}
                className="relative pb-3 text-[15px]"
                style={{ color: mode === m ? PAL.navy : PAL.muted, fontWeight: mode === m ? 700 : 500 }}
              >
                {MODE_LABEL[m]}
                {mode === m && (
                  <span className="absolute left-0 right-0 -bottom-px" style={{ height: 2, background: PAL.amber }} />
                )}
              </button>
            ))}
          </div>
          <span className="text-xs pb-3" style={{ color: PAL.muted }}>
            {mode === 'taxonomy' ? 'Edit the firm taxonomy and coverage' : mode === 'manage' ? 'What needs curation right now' : mode === 'measure' ? 'Is it working, and is it safe' : mode === 'activity' ? 'Who changed what, and what needs an audit' : 'Tune how recommendations behave'}
          </span>
        </div>

        {/* 3 + 4 — mode content. Taxonomy, Configure + Activity Log are full-width (no Ask Genie); Configure is admin-only. */}
        {mode === 'taxonomy' ? (
          <div className="mt-6"><TaxonomyManager /></div>
        ) : mode === 'activity' ? (
          <div className="mt-6"><ActivityLog /></div>
        ) : mode === 'configure' ? (
          <div className="mt-6"><ConfigureMode /></div>
        ) : (
          <div className="mt-6 grid grid-cols-1 lg:grid-cols-[1fr_360px] gap-4 items-start">
            <div className="flex flex-col gap-4 min-w-0">
              {mode === 'manage' ? <ManageMode practices={practices} /> : <MeasureMode />}
            </div>
            <AskGenie mode={mode} ask={ask} setAsk={setAsk} onSubmit={submitAsk} />
          </div>
        )}
      </div>
      </div>
      </div>
    </div>
  );
}

// ════════════════════════════════════════════════════════════════════════════
// MANAGE MODE
// ════════════════════════════════════════════════════════════════════════════
function ManageMode({ practices }: { practices: string[] }) {
  const [selPractice, setSelPractice] = useState<string | null>(null);
  const [checkedStale, setCheckedStale] = useState<Set<string>>(new Set());
  const [checkedDup, setCheckedDup] = useState<Set<string>>(new Set());
  const [stale, setStale] = useState<StaleItem[]>(STALE_SEED);
  const [dups, setDups] = useState<DupCluster[]>(DUP_SEED);

  // Riskiest first — highest "never reused" % on top.
  const rows = (practices.length ? practices : Object.keys(NEVER_REUSED)).map((name) => ({
    name,
    pct: NEVER_REUSED[name] ?? 30,
  })).sort((a, b) => b.pct - a.pct);

  const staleShown = selPractice ? stale.filter((s) => s.practice === selPractice) : stale;
  const dupShown = selPractice ? dups.filter((d) => d.practice === selPractice) : dups;
  const selectedCount = checkedStale.size + checkedDup.size;

  const toggle = (set: Set<string>, setter: (s: Set<string>) => void, id: string) => {
    const n = new Set(set);
    if (n.has(id)) n.delete(id); else n.add(id);
    setter(n);
  };
  const clearSel = () => { setCheckedStale(new Set()); setCheckedDup(new Set()); };
  const retire = (ids: string[]) => { setStale((p) => p.filter((s) => !ids.includes(s.id))); clearSel(); };
  const merge = (ids: string[]) => { setDups((p) => p.filter((d) => !ids.includes(d.id))); clearSel(); };

  const manageTiles: Tile[] = [
    { value: TOTAL_ASSETS.toLocaleString(), label: 'Total assets', note: 'firm-wide, cleared & tracked', kind: 'muted' },
    { value: '91%', label: 'Reviewed within SLA', note: '35,040 of 38,500, within 18 mo', kind: 'good' },
    { value: '6%', label: 'Flagged for retirement', note: '2,312 assets · past window + unreused', kind: 'bad' },
    { value: '1.6%', label: 'Near-duplicate assets', note: '625 assets · 150 clusters', kind: 'bad' },
    { value: '10.3 mo', label: 'Avg since last review', note: 'across all active content', kind: 'muted' },
    { value: '12 days', label: 'Avg time to retire once flagged', note: 'owner SLA for the worklist', kind: 'muted' },
  ];

  return (
    <>
      {/* Chart — never reused by practice (click to filter the worklist) */}
      <div className="p-4" style={cardStyle}>
        <ChartHead title="Assets never reused, by practice" sub="click a practice to pull up its stale candidates below" />
        <div className="flex flex-col gap-2.5 mt-3.5">
          {rows.map((r) => {
            const active = selPractice === r.name;
            return (
              <button
                key={r.name}
                onClick={() => setSelPractice(active ? null : r.name)}
                className="grid items-center gap-2.5 text-left px-1.5 py-1 rounded-lg transition-colors"
                style={{
                  gridTemplateColumns: BAR_GRID,
                  background: active ? amberWash(10) : 'transparent',
                  border: `1px solid ${active ? PAL.amber : 'transparent'}`,
                }}
              >
                <span className="text-xs truncate" style={{ color: PAL.navy }} title={r.name}>{r.name}</span>
                <span style={{ height: 8, background: PAL.track, borderRadius: 5, overflow: 'hidden' }}>
                  <span style={{ display: 'block', height: '100%', width: `${r.pct}%`, background: reuseHealth(r.pct), borderRadius: 5 }} />
                </span>
                <span className="text-xs text-right tabular-nums" style={{ color: PAL.navy }}>{r.pct}%</span>
              </button>
            );
          })}
        </div>
      </div>

      {/* KPI tiles 3×2 */}
      <TileGrid tiles={manageTiles} />

      {/* Age buckets */}
      <div className="p-4" style={cardStyle}>
        <ChartHead title="Content by months since last review" sub="anything past 18 months is at risk" />
        <div className="flex flex-col gap-2.5 mt-3.5">
          {AGE_BUCKETS.map((b) => {
            const max = Math.max(...AGE_BUCKETS.map((x) => x.n));
            return (
              <div key={b.label} className="grid items-center gap-2.5" style={{ gridTemplateColumns: BAR_GRID }}>
                <span className="text-xs truncate" style={{ color: PAL.navy }}>{b.label}</span>
                <span style={{ height: 8, background: PAL.track, borderRadius: 5, overflow: 'hidden' }}>
                  <span style={{ display: 'block', height: '100%', width: `${(b.n / max) * 100}%`, background: b.hue, borderRadius: 5 }} />
                </span>
                <span className="text-xs text-right tabular-nums" style={{ color: PAL.navy }}>{b.n.toLocaleString()}</span>
              </div>
            );
          })}
        </div>
      </div>

      {/* Curation worklist */}
      <div className="p-4" style={cardStyle}>
        <div className="flex items-start justify-between gap-3 flex-wrap">
          <div>
            <div className="text-sm font-bold" style={{ color: PAL.navy }}>Curation worklist</div>
            <div className="text-xs mt-0.5" style={{ color: PAL.muted }}>2,312 flagged for retirement · 150 duplicate clusters</div>
          </div>
          <div className="text-xs" style={{ color: PAL.muted }}>
            {selPractice ? (
              <button onClick={() => setSelPractice(null)} style={{ color: PAL.amber, fontWeight: 700 }}>
                {selPractice} ✕
              </button>
            ) : (
              <span>Any practice</span>
            )}
          </div>
        </div>

        {/* Bulk-action bar (only when something is checked) */}
        {selectedCount > 0 && (
          <div
            className="flex items-center gap-2 mt-3 px-3 py-2 flex-wrap"
            style={{ background: PAL.navy, borderRadius: 10, color: '#fff' }}
          >
            <span className="text-[13px] font-semibold tabular-nums">{selectedCount} selected</span>
            <span className="flex-1" />
            <BulkBtn icon={<Trash2 className="size-3.5" />} label="Retire selected" onClick={() => retire([...checkedStale])} />
            <BulkBtn icon={<UserCog className="size-3.5" />} label="Reassign owner" onClick={clearSel} />
            <BulkBtn icon={<GitMerge className="size-3.5" />} label="Merge as duplicate" onClick={() => merge([...checkedDup])} />
            <BulkBtn icon={<Eraser className="size-3.5" />} label="Clear" onClick={clearSel} />
          </div>
        )}

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4 mt-3.5">
          {/* Stale content */}
          <div>
            <div className="text-[11px] font-bold uppercase mb-2" style={{ color: PAL.muted, letterSpacing: '0.06em' }}>Stale content</div>
            {staleShown.length === 0 ? (
              <Empty text="No stale assets for this practice." />
            ) : (
              <div className="flex flex-col gap-1.5">
                {staleShown.map((s) => (
                  <label key={s.id} className="flex items-start gap-2.5 px-3 py-2 cursor-pointer" style={cardStyle}>
                    <input type="checkbox" checked={checkedStale.has(s.id)} onChange={() => toggle(checkedStale, setCheckedStale, s.id)} style={{ accentColor: PAL.navy, marginTop: 2 }} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-medium truncate" style={{ color: PAL.navy }}>{s.title}</span>
                      <span className="block text-[11px]" style={{ color: PAL.muted }}>
                        {s.practice} · Tier {s.tier} · reviewed <span style={{ color: HEALTH.bad, fontWeight: 600 }}>{s.months} mo ago</span>
                      </span>
                    </span>
                    <button onClick={(e) => { e.preventDefault(); retire([s.id]); }} className="shrink-0 text-[11px] font-semibold px-2 py-1 rounded-md" style={{ border: hairline, color: HEALTH.bad }}>Retire</button>
                  </label>
                ))}
              </div>
            )}
          </div>

          {/* Near-duplicate clusters */}
          <div>
            <div className="text-[11px] font-bold uppercase mb-2" style={{ color: PAL.muted, letterSpacing: '0.06em' }}>Near-duplicate clusters</div>
            {dupShown.length === 0 ? (
              <Empty text="No duplicate clusters for this practice." />
            ) : (
              <div className="flex flex-col gap-1.5">
                {dupShown.map((d) => (
                  <label key={d.id} className="flex items-start gap-2.5 px-3 py-2 cursor-pointer" style={cardStyle}>
                    <input type="checkbox" checked={checkedDup.has(d.id)} onChange={() => toggle(checkedDup, setCheckedDup, d.id)} style={{ accentColor: PAL.navy, marginTop: 2 }} />
                    <span className="min-w-0 flex-1">
                      <span className="block text-[13px] font-medium truncate" style={{ color: PAL.navy }}>
                        <span style={{ color: HEALTH.good, fontWeight: 700 }}>KEEP </span>{d.title}
                      </span>
                      <span className="block text-[11px]" style={{ color: PAL.muted }}>{d.practice} · {d.copies} near-duplicate copies found</span>
                    </span>
                    <button onClick={(e) => { e.preventDefault(); merge([d.id]); }} className="shrink-0 text-[11px] font-semibold px-2 py-1 rounded-md" style={{ border: hairline, color: PAL.navy }}>Review</button>
                  </label>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </>
  );
}

// ════════════════════════════════════════════════════════════════════════════
// MEASURE MODE
// ════════════════════════════════════════════════════════════════════════════
function MeasureMode() {
  const measureTiles: Tile[] = [
    { value: '62%', unit: '(of assets)', label: 'Reuse rate', note: '+8 pts QoQ', kind: 'good' },
    { value: '88%', unit: '(of searches)', label: 'Search-success rate', note: '+3 pts QoQ · breakdown below', kind: 'good' },
    { value: '+1,168', label: 'Net new assets', note: 'last 90 days · across all practices', kind: 'good' },
    { value: '240/wk', label: 'Sanitization throughput', note: 'human-approved', kind: 'muted' },
    { value: '3.1 days', label: 'Time to publish', note: 'sanitize to cleared · median', kind: 'muted' },
    { value: '4.2%', label: 'Entitlement-block rate', note: 'correctly withheld', kind: 'good' },
  ];
  return (
    <>
      <div className="p-4" style={cardStyle}>
        <ChartHead title="Reuse and search success, last 12 months" sub="is the library getting used more over time?" />
        <TrendChart />
      </div>

      <TileGrid tiles={measureTiles} />

      {/* Reuse & search success — by practice (in addition to the firm total) */}
      <ByPracticeMetrics />

      {/* Search success, three ways */}
      <div className="p-4" style={cardStyle}>
        <ChartHead title="Search success, three ways to measure it" sub="21,400 searches, last 30 days — the 88% tile uses level 2" />
        <div className="grid grid-cols-1 md:grid-cols-3 gap-3 mt-3.5">
          {SEARCH_LEVELS.map((l) => (
            <div
              key={l.level}
              className="p-3.5"
              style={{
                background: PAL.surface,
                borderRadius: 10,
                border: `1px solid ${l.headline ? PAL.navy : PAL.border}`,
                boxShadow: l.headline ? `inset 0 0 0 1px ${PAL.navy}` : 'none',
              }}
            >
              <div className="text-[10px] font-bold uppercase" style={{ color: PAL.muted, letterSpacing: '0.08em' }}>{l.level}</div>
              <div className="text-[13px] font-semibold mt-0.5" style={{ color: PAL.navy }}>{l.name}</div>
              <div className="tabular-nums leading-none mt-2" style={{ fontFamily: SERIF, fontSize: 30, color: PAL.navy }}>{l.pct}%</div>
              <div className="text-[11px] mt-1 tabular-nums" style={{ color: PAL.muted }}>{l.n.toLocaleString()} of {TOTAL_SEARCHES.toLocaleString()} searches</div>
              <span style={{ display: 'block', height: 3, marginTop: 8, background: PAL.track, borderRadius: 2, overflow: 'hidden' }}>
                <span style={{ display: 'block', height: '100%', width: `${l.pct}%`, background: l.headline ? PAL.amber : PAL.sage }} />
              </span>
              <div className="text-[11.5px] mt-2 leading-snug" style={{ color: PAL.muted }}>{l.def}</div>
              <div className="text-[10px] font-bold uppercase mt-2" style={{ color: l.tagColor, letterSpacing: '0.06em' }}>{l.tag}</div>
            </div>
          ))}
        </div>
      </div>

      {/* Search success vs reuse */}
      <div className="p-4" style={cardStyle}>
        <ChartHead title="Search success vs. reuse rate" sub="two different questions, two different denominators" />
        <div className="mt-3.5" style={{ display: 'grid', gridTemplateColumns: '140px 1fr 1fr' }}>
          <div />
          <div className="text-[11px] font-bold uppercase px-2 pb-2" style={{ color: PAL.navy, letterSpacing: '0.06em' }}>Search success</div>
          <div className="text-[11px] font-bold uppercase px-2 pb-2" style={{ color: PAL.navy, letterSpacing: '0.06em' }}>Reuse rate</div>
          {COMPARE_ROWS.map((r, i) => (
            <Fragment3 key={r[0]} first={r[0]} a={r[1]} b={r[2]} top={i > 0} />
          ))}
        </div>
        <div className="text-[11.5px] mt-3 pt-3 leading-snug" style={{ borderTop: hairline, color: PAL.muted }}>
          Where they overlap: level 3 above. A search that ends with the asset used in a deliverable counts toward both. Everywhere else they move independently.
        </div>
      </div>

      {/* Kept panels */}
      <AgentAudit />
      <Governance />
    </>
  );
}

// Per-practice breakdown of the two headline metrics, each a sorted bar list
// with the firm total as a reference line.
function ByPracticeMetrics() {
  const names = Object.keys(PRACTICE_METRICS);
  const reuse = names.map((name) => ({ name, pct: PRACTICE_METRICS[name].reuse })).sort((a, b) => b.pct - a.pct);
  const search = names.map((name) => ({ name, pct: PRACTICE_METRICS[name].search })).sort((a, b) => b.pct - a.pct);
  return (
    <div className="p-4" style={cardStyle}>
      <ChartHead title="Reuse and search success, by practice" sub={`how the firm-wide ${FIRM_REUSE}% reuse / ${FIRM_SEARCH}% search splits across practices`} />
      <div className="grid grid-cols-1 md:grid-cols-2 gap-x-8 gap-y-1 mt-3.5">
        <MetricList rows={reuse} firm={FIRM_REUSE} label="Reuse rate" hue={PAL.navy} />
        <MetricList rows={search} firm={FIRM_SEARCH} label="Search success" hue={HEALTH.good} />
      </div>
    </div>
  );
}
function MetricList({ rows, firm, label, hue }: { rows: { name: string; pct: number }[]; firm: number; label: string; hue: string }) {
  return (
    <div>
      <div className="flex items-center justify-between mb-2">
        <span className="text-[11px] font-bold uppercase" style={{ color: PAL.muted, letterSpacing: '0.06em' }}>{label}</span>
        <span className="text-[11px] tabular-nums" style={{ color: PAL.muted }}>Firm {firm}%</span>
      </div>
      <div className="flex flex-col gap-2">
        {rows.map((r) => (
          <div key={r.name} className="grid items-center gap-2.5" style={{ gridTemplateColumns: BAR_GRID }}>
            <span className="text-xs truncate" style={{ color: PAL.navy }} title={r.name}>{r.name}</span>
            <span style={{ position: 'relative', height: 8, background: PAL.track, borderRadius: 5, overflow: 'hidden' }}>
              <span style={{ display: 'block', height: '100%', width: `${r.pct}%`, background: hue, borderRadius: 5, opacity: r.pct >= firm ? 1 : 0.55 }} />
            </span>
            <span className="text-xs text-right tabular-nums" style={{ color: PAL.navy }}>{r.pct}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}

function Fragment3({ first, a, b, top }: { first: string; a: string; b: string; top: boolean }) {
  const cell: React.CSSProperties = { padding: '8px', borderTop: top ? hairline : 'none' };
  return (
    <>
      <div style={{ ...cell, color: PAL.muted }} className="text-[12px] font-semibold">{first}</div>
      <div style={cell} className="text-[12.5px]"><span style={{ color: PAL.navy }}>{a}</span></div>
      <div style={cell} className="text-[12.5px]"><span style={{ color: PAL.navy }}>{b}</span></div>
    </>
  );
}

// Two-line trend chart (reuse = slate, search = green), y 30–100.
function TrendChart() {
  // Axis labels live on the LEFT; the direct line-end labels own the right
  // margin, so the two label sets can't collide.
  const W = 640, H = 220, padL = 34, padR = 92, padT = 12, padB = 22;
  const n = REUSE_TREND.length;
  const x = (i: number) => padL + (i * (W - padL - padR)) / (n - 1);
  const y = (v: number) => padT + ((100 - v) / (100 - 30)) * (H - padT - padB);
  const path = (arr: number[]) => arr.map((v, i) => `${i === 0 ? 'M' : 'L'}${x(i).toFixed(1)},${y(v).toFixed(1)}`).join(' ');
  const grid = [40, 60, 80, 100];
  return (
    <div className="mt-3 overflow-x-auto">
      <svg viewBox={`0 0 ${W} ${H}`} style={{ width: '100%', minWidth: 420 }}>
        {grid.map((g) => (
          <g key={g}>
            <line x1={padL} x2={W - padR} y1={y(g)} y2={y(g)} stroke={PAL.track} strokeWidth={1} />
            <text x={4} y={y(g) + 3} fontSize={9} fill={PAL.muted}>{g}%</text>
          </g>
        ))}
        <path d={path(SEARCH_TREND)} fill="none" stroke={HEALTH.good} strokeWidth={2} />
        <path d={path(REUSE_TREND)} fill="none" stroke={PAL.navy} strokeWidth={2} />
        {/* right-end direct labels */}
        <text x={x(n - 1) + 5} y={y(SEARCH_TREND[n - 1]) + 3} fontSize={10} fontWeight={700} fill={HEALTH.good}>{SEARCH_TREND[n - 1]}% search</text>
        <text x={x(n - 1) + 5} y={y(REUSE_TREND[n - 1]) + 3} fontSize={10} fontWeight={700} fill={PAL.navy}>{REUSE_TREND[n - 1]}% reuse</text>
      </svg>
    </div>
  );
}

// ── shared bits ──────────────────────────────────────────────────────────────
type Tile = { value: string; unit?: string; label: string; note: string; kind: 'good' | 'bad' | 'muted' };
function TileGrid({ tiles }: { tiles: Tile[] }) {
  return (
    <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
      {tiles.map((t) => (
        <div key={t.label} className="p-4" style={cardStyle}>
          <div className="font-semibold tabular-nums leading-none" style={{ fontFamily: SERIF, fontSize: 26, color: PAL.navy }}>
            {t.value}
            {t.unit && <span style={{ fontSize: 12, fontWeight: 600, color: PAL.muted, marginLeft: 4 }}>{t.unit}</span>}
          </div>
          <div className="text-xs mt-1.5" style={{ color: PAL.muted }}>{t.label}</div>
          <div className="text-[11.5px] font-semibold mt-1.5" style={{ color: t.kind === 'good' ? HEALTH.good : t.kind === 'bad' ? HEALTH.bad : PAL.muted }}>
            {t.note}
          </div>
        </div>
      ))}
    </div>
  );
}
function ChartHead({ title, sub }: { title: string; sub: string }) {
  return (
    <div>
      <div className="text-sm font-bold" style={{ color: PAL.navy }}>{title}</div>
      <div className="text-xs mt-0.5" style={{ color: PAL.muted }}>{sub}</div>
    </div>
  );
}
function Empty({ text }: { text: string }) {
  return <div className="text-[12.5px] px-3 py-4 text-center" style={{ ...cardStyle, color: PAL.muted }}>{text}</div>;
}
function BulkBtn({ icon, label, onClick }: { icon: React.ReactNode; label: string; onClick: () => void }) {
  return (
    <button onClick={onClick} className="inline-flex items-center gap-1.5 text-[12px] font-semibold px-2.5 py-1.5 rounded-md" style={{ background: 'rgba(255,255,255,0.12)', color: '#fff' }}>
      {icon} {label}
    </button>
  );
}

// ── Ask Genie (persists across modes) ────────────────────────────────────────
const STARTERS: Record<Mode, string[]> = {
  manage: ['What should we retire this quarter?', 'Where are the near-duplicate clusters?', 'Which tiers have the oldest content?'],
  measure: ['Show the stale Risk & Reg assets', 'Reuse trend by quarter', 'Which practices are below the reuse target?'],
  taxonomy: [], // Taxonomy, Configure + Activity Log modes render no Ask-Genie rail
  configure: [],
  activity: [],
};
function AskGenie({ mode, ask, setAsk, onSubmit }: { mode: Mode; ask: string; setAsk: (v: string) => void; onSubmit: () => void }) {
  return (
    <div className="p-4" style={cardStyle}>
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <span className="inline-flex items-center justify-center" style={{ width: 24, height: 24, borderRadius: 7, background: PAL.amber, color: '#fff' }}>
            <Sparkles className="size-3.5" />
          </span>
          <span className="text-sm font-bold" style={{ color: PAL.navy }}>Ask Genie</span>
        </div>
        <span className="text-[11px]" style={{ color: PAL.muted }}>governed · cited</span>
      </div>

      <div className="inline-block text-[13px] px-3.5 py-2 mb-3" style={{ background: PAL.navy, color: '#fff', borderRadius: '12px 12px 4px 12px', maxWidth: '92%' }}>
        {mode === 'manage' ? 'What should we retire this quarter?' : 'Which practices are below the reuse target?'}
      </div>
      <div className="text-[13px] leading-relaxed p-3.5" style={{ background: '#FAFBFC', border: hairline, borderRadius: 10, color: PAL.navy }}>
        {mode === 'manage' ? (
          <>Flag the <b>2,312</b> assets past the 18-month review window with zero reuse — concentrated in Public Sector (61% never reused), Sustainability/ESG (56%), and Risk &amp; Compliance (50%). Start with the 770 assets 3+ years old.</>
        ) : (
          <>Reuse rate is <b>62%</b> firm-wide (+8 pts QoQ). Below target (&lt;50%): Sustainability/ESG and Public Sector carry the most never-reused content. Search success holds at <b>88%</b>.</>
        )}
        <div className="mt-3 pt-2.5 text-[11.5px]" style={{ borderTop: hairline, color: PAL.muted }}>
          Sources: <b style={{ color: PAL.navy }}>gold_asset_lifecycle</b>, <b style={{ color: PAL.navy }}>kb_chunks</b> · entitlement-filtered
        </div>
      </div>

      <div className="flex flex-wrap gap-2 mt-3">
        {STARTERS[mode].map((c) => (
          <button key={c} onClick={() => dockController.newAndSend(c)} className="text-xs px-3 py-1.5 transition-colors" style={{ background: PAL.surface, border: hairline, borderRadius: 999, color: PAL.navy }}>
            {c}
          </button>
        ))}
      </div>

      <form onSubmit={(e) => { e.preventDefault(); onSubmit(); }} className="flex items-center gap-2 mt-3.5 px-3 py-2.5" style={{ border: hairline, borderRadius: 10, background: PAL.surface }}>
        <input value={ask} onChange={(e) => setAsk(e.target.value)} placeholder="Ask about reuse, coverage, staleness, or agent activity…" className="flex-1 text-[13px] bg-transparent outline-none" style={{ color: PAL.navy }} />
        <button type="submit" aria-label="Ask" style={{ color: ask.trim() ? PAL.amber : PAL.muted }}><Send className="size-4" /></button>
      </form>
    </div>
  );
}

// ── Agent activity & audit (kept) ────────────────────────────────────────────
const PILL: Record<string, { fg: string; bg: string }> = {
  Green: { fg: '#1A9E6B', bg: '#E8F6EF' },
  Yellow: { fg: '#B7791F', bg: '#FDF3E2' },
  Purple: { fg: '#6A4FD6', bg: '#F1EDFC' },
};
type LogItem = { status: 'ok' | 'no' | 'pending'; main: React.ReactNode; sub: string };
function AgentAudit() {
  const items: LogItem[] = [
    { status: 'ok', main: <>Read Salesforce opportunity #SF-40912 <Pill kind="Green" /></>, sub: 'agent · 09:02' },
    { status: 'ok', main: <>Retrieved 6 frameworks — 4 approved by E. Carter</>, sub: 'human-in-the-loop · 09:05' },
    { status: 'ok', main: <>Redacted &amp; published Northstar readout <Pill kind="Yellow" /> — approved by James B.</>, sub: 'human-in-the-loop · 09:11' },
    { status: 'no', main: <>Blocked: raw client dataset <Pill kind="Purple" /> — not shared</>, sub: 'policy · entitlement enforced' },
    { status: 'pending', main: <>Drafting week-one plan — <b>pending review</b></>, sub: 'awaiting approval' },
  ];
  return (
    <div className="p-4" style={cardStyle}>
      <div className="text-sm font-bold mb-3.5" style={{ color: PAL.navy }}>
        Agent activity &amp; audit · Project Atlas
        <span className="ml-1.5 text-xs font-normal" style={{ color: PAL.muted }}>· every agentic action logged &amp; traceable — same store</span>
      </div>
      <div>
        {items.map((it, idx) => (
          <div key={idx} className="flex items-start gap-3 py-3" style={{ borderTop: idx === 0 ? 'none' : hairline }}>
            <StatusIcon status={it.status} />
            <div className="flex-1">
              <div className="text-[13px] leading-snug" style={{ color: PAL.navy }}>{it.main}</div>
              <div className="text-[11.5px] mt-0.5" style={{ color: PAL.muted }}>{it.sub}</div>
            </div>
          </div>
        ))}
      </div>
    </div>
  );
}
function StatusIcon({ status }: { status: 'ok' | 'no' | 'pending' }) {
  const map = {
    ok: { fg: '#1A9E6B', bg: '#E8F6EF', icon: <Check className="size-3" /> },
    no: { fg: '#D1453F', bg: '#FDECEC', icon: <X className="size-3" /> },
    pending: { fg: '#B7791F', bg: '#FDF3E2', icon: <span className="text-[10px]">◐</span> },
  }[status];
  return (
    <span className="inline-flex items-center justify-center shrink-0 mt-0.5" style={{ width: 20, height: 20, borderRadius: '50%', background: map.bg, color: map.fg }}>
      {map.icon}
    </span>
  );
}
function Pill({ kind }: { kind: keyof typeof PILL }) {
  const c = PILL[kind];
  return (
    <span className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold px-2 py-0.5 ml-0.5" style={{ background: c.bg, color: c.fg, borderRadius: 999 }}>
      <span style={{ width: 7, height: 7, borderRadius: '50%', background: c.fg }} />
      {kind}
    </span>
  );
}

// ── Governance at a glance (kept) ────────────────────────────────────────────
function Governance() {
  const rows: [string, string, boolean?][] = [
    ['Traceability', 'Full lineage', true],
    ['Human-in-the-loop', 'Required for share'],
    ['Observability', 'All calls monitored'],
    ['Shelf life', 'Author-set · auto-archive'],
    ['Sanitization', 'Manual · human-owned'],
  ];
  return (
    <div className="p-4" style={{ ...cardStyle, background: amberWash(4) }}>
      <div className="text-sm font-bold mb-3.5" style={{ color: PAL.navy }}>
        Governance <span className="ml-1.5 text-xs font-normal" style={{ color: PAL.muted }}>· at a glance</span>
      </div>
      <div>
        {rows.map(([k, v, link], idx) => (
          <div key={k} className="flex items-center justify-between py-2.5 text-[13px]" style={{ borderTop: idx === 0 ? 'none' : hairline }}>
            <span style={{ color: PAL.muted }}>{k}</span>
            <span className="font-semibold" style={{ color: link ? PAL.amber : PAL.navy }}>{v}</span>
          </div>
        ))}
      </div>
    </div>
  );
}
