/**
 * Manage & Measure → Activity Log. An admin audit trail: who did what, in which category, when —
 * colour-coded by sensitivity. High-sensitivity actions require an audit sign-off (red), elevated
 * actions are worth a second look (amber), standard housekeeping is pale blue.
 *
 * Data is synthesized (demo seed) — timestamps are relative to "now" so the log always looks live.
 */
import { useMemo, useState } from 'react';
import { CheckCircle2, Clock, Search, ShieldAlert, Users } from 'lucide-react';
import { PAL, SERIF, hairline } from '@/shared/libraryTheme';

type Level = 'high' | 'elevated' | 'standard';

const LEVEL: Record<Level, { label: string; fg: string; bg: string; bar: string; note: string }> = {
  high: { label: 'High · audit required', fg: '#8F2F28', bg: '#FBEAE8', bar: '#B5423A', note: 'Needs an audit sign-off' },
  elevated: { label: 'Elevated', fg: '#8A4108', bg: '#FCEFE3', bar: '#B5540A', note: 'Reviewed in the weekly sweep' },
  standard: { label: 'Standard', fg: '#2F5A7A', bg: '#EAF3FA', bar: '#9CC3E0', note: 'Routine housekeeping' },
};

type Category =
  | 'Access & entitlements'
  | 'Sanitization & release'
  | 'Taxonomy'
  | 'Search ontology'
  | 'Content curation'
  | 'Data sources'
  | 'Agent & model'
  | 'Retention & legal hold';

const ADMINS: Record<string, { name: string; role: string }> = {
  dw: { name: 'Dana Whitfield', role: 'Head of Knowledge' },
  mo: { name: 'Marcus Okafor', role: 'Knowledge Ops Lead' },
  ps: { name: 'Priya Shah', role: 'Risk & Compliance Officer' },
  lt: { name: 'Lena Torres', role: 'Taxonomy Steward' },
  jk: { name: 'James Kowalski', role: 'Platform Admin' },
  ah: { name: 'Aiko Hayashi', role: 'Practice Curator · Strategy' },
};

type Audit = { by: string; hoursAfter: number } | 'pending' | null;
type Seed = [hoursAgo: number, admin: string, category: Category, action: string, target: string, level: Level, audit: Audit];

// prettier-ignore
const SEED: Seed[] = [
  [0.4, 'ps', 'Access & entitlements', 'Granted Tier 3 (Restricted) access', 'Project Atlas deal room → 4 Strategy partners', 'high', 'pending'],
  [1.2, 'mo', 'Sanitization & release', 'Released document after dual review', 'NORTHSTAR pricing benchmark (AST-10482)', 'high', 'pending'],
  [2.5, 'lt', 'Taxonomy', 'Added sub-practice', 'Data & AI › GenAI operating model', 'standard', null],
  [3.1, 'jk', 'Agent & model', 'Promoted triage model to production', 'sanitization_triage v14 → v15', 'elevated', null],
  [4.8, 'ah', 'Content curation', 'Retired 12 stale assets', 'Corporate Strategy · pre-2023 benchmarks', 'standard', null],
  [6.0, 'dw', 'Search ontology', 'Published scope config', 'Discover scopes v7 (boost: recency ×1.4)', 'elevated', null],
  [7.3, 'ps', 'Sanitization & release', 'Overrode auto-redaction', 'Client name kept in Helios case study (client consent on file)', 'high', { by: 'dw', hoursAfter: 2 }],
  [9.6, 'mo', 'Content curation', 'Collapsed near-duplicate cluster', '3 versions of "Cost transformation playbook"', 'standard', null],
  [22.0, 'jk', 'Data sources', 'Connected source', 'SharePoint · Risk & Regulatory library', 'elevated', null],
  [23.4, 'ps', 'Retention & legal hold', 'Placed legal hold', '27 assets · Orion Bank engagement', 'high', { by: 'dw', hoursAfter: 1.5 }],
  [25.1, 'lt', 'Taxonomy', 'Renamed industry', 'TMT → Technology, Media & Telecom', 'standard', null],
  [27.8, 'ah', 'Content curation', 'Featured asset in Discover', 'Horizon Growth Model — methodology', 'standard', null],
  [30.2, 'dw', 'Access & entitlements', 'Revoked access', 'Departed contractor · 41 assets', 'high', { by: 'ps', hoursAfter: 3 }],
  [46.5, 'mo', 'Sanitization & release', 'Bulk-cleared low-risk queue', '18 Tier 0–1 documents · auto-clear route', 'elevated', null],
  [49.0, 'jk', 'Agent & model', 'Changed assistant model endpoint', 'databricks-gpt-5-4-mini (was gpt-5-mini)', 'elevated', null],
  [51.7, 'lt', 'Taxonomy', 'Deactivated combination', 'Public Sector × APAC (no coverage)', 'standard', null],
  [70.3, 'ps', 'Sanitization & release', 'Downgraded sensitivity tier', 'Meridian RiskLens deck · Restricted → Confidential', 'high', 'pending'],
  [72.9, 'dw', 'Search ontology', 'Rolled back scope config', 'Discover scopes v6 → v5', 'elevated', null],
  [75.4, 'ah', 'Content curation', 'Updated shelf life', 'Strategy benchmarks · 18 → 12 months', 'standard', null],
  [94.0, 'jk', 'Access & entitlements', 'Granted app access', '3 new Knowledge Ops analysts', 'elevated', null],
  [97.2, 'mo', 'Data sources', 'Ran full re-sync', 'Box · Engagement archive (1,204 files)', 'standard', null],
  [118.6, 'ps', 'Access & entitlements', 'Approved break-glass access', 'Audit committee review · Project Atlas', 'high', { by: 'dw', hoursAfter: 0.5 }],
  [121.0, 'lt', 'Taxonomy', 'Merged sub-practices', 'Pricing + Revenue management → Pricing & revenue', 'standard', null],
  [124.5, 'ah', 'Content curation', 'Retired 5 superseded assets', 'Operations · LeanBridge v1 materials', 'standard', null],
  [142.8, 'dw', 'Search ontology', 'Added synonym set', '"M&A" ↔ "deals", "corporate finance"', 'standard', null],
  [146.1, 'jk', 'Agent & model', 'Enabled Genie tool for assistant', 'Knowledge health Genie space', 'elevated', null],
  [150.3, 'ps', 'Sanitization & release', 'Exported redaction report', 'Q3 sanitization evidence pack', 'high', { by: 'dw', hoursAfter: 20 }],
  [166.0, 'mo', 'Content curation', 'Nudged owners of stale assets', '34 assets · 11 owners', 'standard', null],
  [170.7, 'lt', 'Taxonomy', 'Added geography', 'Middle East & Africa (split from EMEA)', 'elevated', null],
  [190.2, 'jk', 'Data sources', 'Rotated connector credential', 'SharePoint service account', 'elevated', null],
  [214.9, 'ps', 'Retention & legal hold', 'Released legal hold', '9 assets · Vega Retail matter closed', 'high', { by: 'dw', hoursAfter: 4 }],
  [238.4, 'dw', 'Access & entitlements', 'Changed default tier for source', 'Box · Engagement archive → Confidential', 'high', { by: 'ps', hoursAfter: 6 }],
  [262.0, 'ah', 'Content curation', 'Collapsed near-duplicate cluster', '4 versions of "Board readout template"', 'standard', null],
  [286.5, 'mo', 'Sanitization & release', 'Reassigned review queue', '22 documents → Priya Shah', 'standard', null],
  [310.1, 'lt', 'Taxonomy', 'Bulk re-tagged assets', '146 assets · Technology & Digital sub-practices', 'elevated', null],
];

type Entry = {
  id: string;
  at: Date;
  admin: string;
  category: Category;
  action: string;
  target: string;
  level: Level;
  audit: Audit;
};

const CATEGORIES = Array.from(new Set(SEED.map((s) => s[2]))).sort() as Category[];

function useEntries(): Entry[] {
  return useMemo(() => {
    const now = Date.now();
    return SEED.map(([h, admin, category, action, target, level, audit], i) => ({
      id: `ACT-${String(4120 - i).padStart(5, '0')}`,
      at: new Date(now - h * 3_600_000),
      admin,
      category,
      action,
      target,
      level,
      audit,
    }));
  }, []);
}

const dayKey = (d: Date) => d.toISOString().slice(0, 10);
function dayLabel(d: Date): string {
  const today = new Date();
  const y = new Date(today);
  y.setDate(today.getDate() - 1);
  if (dayKey(d) === dayKey(today)) return 'Today';
  if (dayKey(d) === dayKey(y)) return 'Yesterday';
  return d.toLocaleDateString(undefined, { weekday: 'long', month: 'short', day: 'numeric' });
}
const timeLabel = (d: Date) => d.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit' });
const initials = (name: string) => name.split(' ').map((p) => p[0]).join('');

export function ActivityLog() {
  const entries = useEntries();
  const [levels, setLevels] = useState<Set<Level>>(new Set(['high', 'elevated', 'standard']));
  const [category, setCategory] = useState<Category | 'all'>('all');
  const [admin, setAdmin] = useState<string>('all');
  const [q, setQ] = useState('');

  const shown = useMemo(() => {
    const needle = q.trim().toLowerCase();
    return entries.filter(
      (e) =>
        levels.has(e.level) &&
        (category === 'all' || e.category === category) &&
        (admin === 'all' || e.admin === admin) &&
        (!needle || `${e.action} ${e.target} ${ADMINS[e.admin].name} ${e.id}`.toLowerCase().includes(needle)),
    );
  }, [entries, levels, category, admin, q]);

  const groups = useMemo(() => {
    const out: { key: string; label: string; rows: Entry[] }[] = [];
    for (const e of shown) {
      const k = dayKey(e.at);
      const last = out[out.length - 1];
      if (last?.key === k) last.rows.push(e);
      else out.push({ key: k, label: dayLabel(e.at), rows: [e] });
    }
    return out;
  }, [shown]);

  const stats = {
    total: entries.length,
    high: entries.filter((e) => e.level === 'high').length,
    pending: entries.filter((e) => e.audit === 'pending').length,
    admins: new Set(entries.map((e) => e.admin)).size,
  };

  const toggleLevel = (l: Level) =>
    setLevels((prev) => {
      const next = new Set(prev);
      if (next.has(l)) {
        if (next.size > 1) next.delete(l);
      } else next.add(l);
      return next;
    });

  return (
    <div className="flex flex-col gap-4">
      {/* Headline stats */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <Stat icon={<Clock className="size-4" />} label="Admin actions · last 14 days" value={stats.total} />
        <Stat icon={<ShieldAlert className="size-4" />} label="High sensitivity · audit required" value={stats.high} accent={LEVEL.high.bar} />
        <Stat icon={<CheckCircle2 className="size-4" />} label="Awaiting audit sign-off" value={stats.pending} accent={stats.pending ? LEVEL.high.bar : undefined} />
        <Stat icon={<Users className="size-4" />} label="Active admins" value={stats.admins} />
      </div>

      {/* Filters + legend */}
      <div className="p-4 flex flex-col gap-3" style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}>
        <div className="flex flex-wrap items-center gap-2">
          {(Object.keys(LEVEL) as Level[]).map((l) => {
            const on = levels.has(l);
            return (
              <button
                key={l}
                onClick={() => toggleLevel(l)}
                title={LEVEL[l].note}
                className="inline-flex items-center gap-1.5 px-2.5 py-1 text-xs font-medium transition-opacity"
                style={{
                  background: on ? LEVEL[l].bg : 'transparent',
                  color: on ? LEVEL[l].fg : PAL.muted,
                  border: `1px solid ${on ? LEVEL[l].bar : PAL.border}`,
                  borderRadius: 999,
                  opacity: on ? 1 : 0.7,
                }}
              >
                <span className="size-2 rounded-full" style={{ background: LEVEL[l].bar }} />
                {LEVEL[l].label}
              </button>
            );
          })}
          <div className="flex-1" />
          <select
            value={category}
            onChange={(e) => setCategory(e.target.value as Category | 'all')}
            className="text-xs px-2.5 py-1.5"
            style={{ border: hairline, borderRadius: 8, color: PAL.navy, background: PAL.surface }}
          >
            <option value="all">All categories</option>
            {CATEGORIES.map((c) => (
              <option key={c} value={c}>{c}</option>
            ))}
          </select>
          <select
            value={admin}
            onChange={(e) => setAdmin(e.target.value)}
            className="text-xs px-2.5 py-1.5"
            style={{ border: hairline, borderRadius: 8, color: PAL.navy, background: PAL.surface }}
          >
            <option value="all">All admins</option>
            {Object.entries(ADMINS).map(([k, a]) => (
              <option key={k} value={k}>{a.name}</option>
            ))}
          </select>
          <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5" style={{ border: hairline, borderRadius: 8 }}>
            <Search className="size-3.5" style={{ color: PAL.muted }} />
            <input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search actions…"
              className="text-xs outline-none bg-transparent w-40"
              style={{ color: PAL.navy }}
            />
          </label>
        </div>
      </div>

      {/* The log */}
      <div style={{ background: PAL.surface, border: hairline, borderRadius: 12, overflowX: 'auto' }}>
        <div style={{ minWidth: 900 }}>
        <div
          className="grid items-center px-4 py-2.5 text-[11px] font-bold uppercase"
          style={{ gridTemplateColumns: GRID, color: PAL.muted, letterSpacing: '0.06em', borderBottom: hairline, background: PAL.paper }}
        >
          <span>Time</span>
          <span>Action</span>
          <span>Category</span>
          <span>Admin</span>
          <span>Sensitivity</span>
          <span>Audit</span>
        </div>

        {groups.length === 0 && (
          <div className="px-4 py-10 text-center text-sm" style={{ color: PAL.muted }}>No activity matches these filters.</div>
        )}

        {groups.map((g) => (
          <div key={g.key}>
            <div className="px-4 py-2 text-xs font-semibold" style={{ color: PAL.navy, fontFamily: SERIF, borderBottom: hairline, background: PAL.paper }}>
              {g.label}
              <span className="ml-2 font-normal" style={{ color: PAL.muted, fontFamily: 'inherit' }}>
                {g.rows.length} {g.rows.length === 1 ? 'action' : 'actions'}
              </span>
            </div>
            {g.rows.map((e) => (
              <Row key={e.id} e={e} />
            ))}
          </div>
        ))}
        </div>
      </div>

      <div className="text-[11px]" style={{ color: PAL.muted }}>
        Showing {shown.length} of {entries.length} actions. High-sensitivity actions (access to Restricted content, releases after dual
        review, redaction overrides, tier downgrades, legal holds) need a second admin's audit sign-off.
      </div>
    </div>
  );
}

const GRID = '88px minmax(0,1fr) 180px 170px 150px 150px';

function Row({ e }: { e: Entry }) {
  const lv = LEVEL[e.level];
  const a = ADMINS[e.admin];
  return (
    <div
      className="grid items-center px-4 py-3 text-[13px]"
      style={{
        gridTemplateColumns: GRID,
        borderBottom: hairline,
        borderLeft: `3px solid ${lv.bar}`,
        background: e.level === 'high' ? 'color-mix(in srgb, #FBEAE8 45%, white)' : e.level === 'standard' ? 'color-mix(in srgb, #EAF3FA 40%, white)' : undefined,
      }}
    >
      <span className="tabular-nums text-xs" style={{ color: PAL.muted }}>{timeLabel(e.at)}</span>
      <div className="min-w-0 pr-3">
        <div className="font-semibold truncate" style={{ color: PAL.navy }}>{e.action}</div>
        <div className="text-xs truncate" style={{ color: PAL.muted }} title={e.target}>
          {e.target} <span className="opacity-70">· {e.id}</span>
        </div>
      </div>
      <span className="text-xs" style={{ color: PAL.navy }}>{e.category}</span>
      <div className="flex items-center gap-2 min-w-0">
        <span
          className="inline-flex items-center justify-center shrink-0 text-[10px] font-bold"
          style={{ width: 26, height: 26, borderRadius: 999, background: PAL.track, color: PAL.navy }}
        >
          {initials(a.name)}
        </span>
        <div className="min-w-0">
          <div className="text-xs font-medium truncate" style={{ color: PAL.navy }}>{a.name}</div>
          <div className="text-[11px] truncate" style={{ color: PAL.muted }}>{a.role}</div>
        </div>
      </div>
      <span>
        <span
          className="inline-flex items-center gap-1.5 px-2 py-0.5 text-[11px] font-semibold"
          style={{ background: lv.bg, color: lv.fg, borderRadius: 999 }}
        >
          <span className="size-1.5 rounded-full" style={{ background: lv.bar }} />
          {e.level === 'high' ? 'High' : lv.label}
        </span>
      </span>
      <AuditCell audit={e.audit} at={e.at} />
    </div>
  );
}

function AuditCell({ audit, at }: { audit: Audit; at: Date }) {
  if (audit === null) return <span className="text-xs" style={{ color: PAL.muted }}>Not required</span>;
  if (audit === 'pending')
    return (
      <span className="inline-flex items-center gap-1 text-xs font-semibold" style={{ color: LEVEL.high.fg }}>
        <Clock className="size-3.5" /> Awaiting sign-off
      </span>
    );
  const when = new Date(at.getTime() + audit.hoursAfter * 3_600_000);
  return (
    <span className="text-xs" style={{ color: '#3E6B4F' }}>
      <span className="inline-flex items-center gap-1 font-semibold">
        <CheckCircle2 className="size-3.5" /> Audited
      </span>
      <span className="block text-[11px]" style={{ color: PAL.muted }}>
        {ADMINS[audit.by].name} · {when.toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
      </span>
    </span>
  );
}

function Stat({ icon, label, value, accent }: { icon: React.ReactNode; label: string; value: number; accent?: string }) {
  return (
    <div className="p-4" style={{ background: PAL.surface, border: hairline, borderRadius: 12 }}>
      <div className="flex items-center gap-1.5 text-[11px]" style={{ color: PAL.muted }}>
        {icon} {label}
      </div>
      <div className="tabular-nums leading-none mt-2" style={{ fontFamily: SERIF, fontSize: 28, color: accent ?? PAL.navy }}>
        {value}
      </div>
    </div>
  );
}
