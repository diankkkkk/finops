/**
 * Discover · People & Experts (additive, feature-flagged). Self-contained: its
 * own state, API client, and styles. Reads the recommended set read-only; never
 * writes to Content's state or the taxonomy store. Two different pools (Experts
 * vs People) with a faceted filter rail, detail panels, and persisted outreach.
 */
import { useEffect, useMemo, useRef, useState } from 'react';
import { PAL, SERIF, hairline } from '@/shared/libraryTheme';
import {
  fetchRecommended, fetchExpertsView, fetchPeopleView, sendMessage, requestIntro,
  type PersonItem, type PeopleResult, type Recommended,
} from './api';

const CONNECTION_VALUES = ['Worked with you', 'Intro available', 'No direct connection'];
type Mode = 'people' | 'experts';

export function DiscoverPeopleView({ mode, query }: { mode: Mode; query: string }) {
  const [rec, setRec] = useState<Recommended | null>(null);
  const [region, setRegion] = useState<Set<string>>(new Set());
  const [industry, setIndustry] = useState<Set<string>>(new Set());
  const [practice, setPractice] = useState<Set<string>>(new Set());
  const [connection, setConnection] = useState<Set<string>>(new Set());
  const [sort, setSort] = useState('best');
  const [scope, setScope] = useState<'network' | 'firm'>('network');
  const [data, setData] = useState<PeopleResult | null>(null);
  const [limit, setLimit] = useState(8);
  const [expanded, setExpanded] = useState<string | null>(null);
  const [showAll, setShowAll] = useState<Record<string, boolean>>({});
  const [initd, setInitd] = useState(false);
  // Stable value universe per group so zero-count rows dim (not disappear).
  const universe = useRef<Record<string, Set<string>>>({ region: new Set(), industry: new Set(), practice: new Set(), connection: new Set(CONNECTION_VALUES) });

  useEffect(() => {
    fetchRecommended().then((r) => {
      setRec(r);
      setRegion(new Set([r.region]));
      setIndustry(new Set(r.industries));
      setPractice(new Set(r.practices));
      setInitd(true);
    }).catch(() => setInitd(true));
  }, []);

  useEffect(() => {
    setSort(mode === 'experts' ? 'best' : 'closest');
    setExpanded(null); setLimit(8);
  }, [mode]);

  useEffect(() => {
    if (!initd) return;
    const params = { region: [...region], industry: [...industry], practice: [...practice], connection: [...connection], q: query, sort, scope, limit: 200 };
    const fn = mode === 'experts' ? fetchExpertsView : fetchPeopleView;
    let alive = true;
    fn(params).then((d) => { if (alive) { mergeUniverse(universe.current, d); setData(d); } }).catch(() => {});
    return () => { alive = false; };
  }, [initd, mode, region, industry, practice, connection, query, sort, scope]);

  const toggle = (set: Set<string>, setter: (s: Set<string>) => void, v: string) => {
    const n = new Set(set); n.has(v) ? n.delete(v) : n.add(v); setter(n); setLimit(8);
  };
  const isCustom = useMemo(() => {
    if (!rec) return false;
    const eq = (s: Set<string>, a: string[]) => s.size === a.length && a.every((x) => s.has(x));
    return !(eq(region, [rec.region]) && eq(industry, rec.industries) && eq(practice, rec.practices) && connection.size === 0) || !!query.trim();
  }, [rec, region, industry, practice, connection, query]);

  const resetToRecommended = () => {
    if (!rec) return;
    setRegion(new Set([rec.region])); setIndustry(new Set(rec.industries)); setPractice(new Set(rec.practices)); setConnection(new Set()); setLimit(8);
  };

  const items = data?.items ?? [];
  const total = data?.total ?? 0;
  const shown = items.slice(0, limit);

  const recSet = {
    region: new Set(rec ? [rec.region] : []),
    industry: new Set(rec?.industries ?? []),
    practice: new Set(rec?.practices ?? []),
    connection: new Set<string>(),
  };

  async function act(p: PersonItem, kind: 'message' | 'intro') {
    try {
      if (kind === 'message') await sendMessage(p.id); else await requestIntro(p.id);
      setData((prev) => prev ? { ...prev, items: prev.items.map((x) => x.id === p.id ? { ...x, actions: { ...x.actions, [kind]: true } } : x) } : prev);
    } catch { /* non-fatal */ }
  }

  const statSentence = mode === 'experts'
    ? `${total.toLocaleString()} experts match your recommended topics.`
    : `${total.toLocaleString()} people are connected to your recommended topics.`;

  return (
    <div className="pe-root" style={{ fontFamily: 'var(--font-sans)' }}>
      <style>{`.pe-root button, .pe-root input, .pe-root select, .pe-root textarea { font-family: inherit; font-size: inherit; color: inherit; line-height: inherit; }`}</style>

      {/* Stat line */}
      <div className="flex items-baseline gap-3 flex-wrap">
        <span className="tabular-nums leading-none" style={{ fontFamily: SERIF, fontSize: 34, color: PAL.navy }}>{total.toLocaleString()}</span>
        <span className="text-sm" style={{ color: PAL.muted }}>{statSentence.replace(/^[\d,]+ /, '')}</span>
        {(isCustom) && (
          <button onClick={resetToRecommended} className="text-xs ml-1" style={{ color: PAL.amber, textDecoration: 'underline', textUnderlineOffset: 3 }}>Reset to recommended</button>
        )}
      </div>

      {/* Scope line */}
      <p className="text-sm mt-1.5" style={{ color: PAL.muted }}>
        {isCustom ? <span style={{ color: PAL.navy, fontWeight: 600 }}>Custom view</span> : <>Recommended for <span style={{ color: PAL.navy, fontWeight: 600 }}>Emily</span></>}
        {' · '}
        <span style={{ color: PAL.amber, fontWeight: 700, textDecoration: 'underline', textUnderlineOffset: 3 }}>{rec?.region ?? 'Europe'}</span>
        {' · '}
        <span style={{ color: PAL.navy }}>{(rec?.industries ?? []).join(', ')}</span>
        {' · '}
        <span style={{ color: PAL.navy }}>{(rec?.practices ?? []).join(', ')}</span>{' '}
        <span title="Topics come from your Discover set — your engagements and the experts you've shared projects with." style={{ color: PAL.muted, textDecoration: 'underline dotted', textUnderlineOffset: 3, cursor: 'help' }}>why these?</span>
        {query.trim() ? <> · matching <span style={{ color: PAL.navy, fontWeight: 600 }}>“{query.trim()}”</span></> : null}
      </p>

      {/* Two columns: 280px filter rail + results */}
      <div className="mt-4 grid gap-6" style={{ gridTemplateColumns: 'minmax(0,1fr)' }}>
        <div className="grid gap-6" style={{ gridTemplateColumns: '280px minmax(0,1fr)' }}>
          {/* Filter rail */}
          <div className="space-y-5 min-w-0">
            <FilterGroup title="REGION" group="region" values={orderValues('region', universe.current, recSet, region)} counts={data?.facets.region ?? {}} selected={region} rec={recSet.region} onToggle={(v) => toggle(region, setRegion, v)} limit={6} showAll={showAll} setShowAll={setShowAll} />
            <FilterGroup title="INDUSTRY" group="industry" values={orderValues('industry', universe.current, recSet, industry)} counts={data?.facets.industry ?? {}} selected={industry} rec={recSet.industry} onToggle={(v) => toggle(industry, setIndustry, v)} limit={5} showAll={showAll} setShowAll={setShowAll} />
            <FilterGroup title="PRACTICE" group="practice" values={orderValues('practice', universe.current, recSet, practice)} counts={data?.facets.practice ?? {}} selected={practice} rec={recSet.practice} onToggle={(v) => toggle(practice, setPractice, v)} limit={5} showAll={showAll} setShowAll={setShowAll} />
            {mode === 'people' && (
              <FilterGroup title="CONNECTION" group="connection" values={CONNECTION_VALUES} counts={data?.facets.connection ?? {}} selected={connection} rec={new Set()} onToggle={(v) => toggle(connection, setConnection, v)} limit={3} showAll={showAll} setShowAll={setShowAll} />
            )}
            <div className="text-[11px] inline-flex items-center gap-1.5" style={{ color: PAL.muted }}>
              <span style={{ display: 'inline-block', width: 4, height: 4, borderRadius: 4, background: PAL.amber }} /> recommended from your Discover set
            </div>
          </div>

          {/* Results */}
          <div className="min-w-0">
            {/* scope toggle (People) + sort row */}
            <div className="flex items-center justify-between gap-3 flex-wrap mb-2">
              {mode === 'people' ? (
                <div className="flex items-center gap-3 text-[13px]">
                  {(['network', 'firm'] as const).map((s) => (
                    <button key={s} onClick={() => { setScope(s); setLimit(8); }} style={{ color: scope === s ? PAL.navy : PAL.muted, fontWeight: scope === s ? 700 : 500, textDecoration: scope === s ? 'underline' : 'none', textUnderlineOffset: 4 }}>
                      {s === 'network' ? 'My network' : 'Whole firm'}
                    </button>
                  ))}
                </div>
              ) : <span />}
              <div className="text-[11px] uppercase tracking-wide" style={{ color: PAL.muted, letterSpacing: '0.05em' }}>
                {(mode === 'experts'
                  ? [['best', 'Best match'], ['authored', 'Most authored'], ['reused', 'Most reused'], ['engagements', 'Most engagements']]
                  : [['closest', 'Closest connection'], ['assets', 'Most assets used'], ['active', 'Recently active']]
                ).map(([v, lbl], i) => (
                  <span key={v}>
                    {i > 0 && <span style={{ color: PAL.border }}> / </span>}
                    <button onClick={() => setSort(v)} style={{ color: sort === v ? PAL.navy : PAL.muted, fontWeight: sort === v ? 700 : 500 }}>{lbl}</button>
                  </span>
                ))}
              </div>
            </div>

            {/* header + rows */}
            <ResultsTable mode={mode} items={shown} expanded={expanded} onExpand={(id) => setExpanded((p) => (p === id ? null : id))} onAct={act} />

            {total > limit && (
              <div className="mt-3 text-[13px]" style={{ color: PAL.muted }}>
                Showing {Math.min(limit, total)} of {total}{' '}
                <button onClick={() => setLimit((l) => l + 8)} style={{ color: PAL.amber, textDecoration: 'underline', textUnderlineOffset: 3, marginLeft: 6 }}>Show 8 more</button>
              </div>
            )}
            {initd && total === 0 && (
              <div className="p-8 text-sm text-center" style={{ background: PAL.surface, border: hairline, borderRadius: 10, color: PAL.muted }}>
                No one matches. Remove a filter or shorten the search.{' '}
                <button onClick={resetToRecommended} style={{ color: PAL.amber, textDecoration: 'underline' }}>Reset to recommended</button>
              </div>
            )}
            <p className="mt-4 text-[11px]" style={{ color: PAL.muted }}>
              Profiles show only information cleared for your access. Client names appear only on engagements you share.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
}

function mergeUniverse(u: Record<string, Set<string>>, d: PeopleResult) {
  for (const g of ['region', 'industry', 'practice', 'connection']) {
    for (const k of Object.keys(d.facets[g] ?? {})) u[g].add(k);
  }
}
// Recommended-first, then alphabetical (stable; never reorders on click).
function orderValues(group: string, u: Record<string, Set<string>>, recSet: Record<string, Set<string>>, selected: Set<string>): string[] {
  const all = new Set<string>([...u[group], ...selected]);
  const rec = recSet[group] ?? new Set();
  return [...all].sort((a, b) => (Number(rec.has(b)) - Number(rec.has(a))) || a.localeCompare(b));
}

function FilterGroup({
  title, group, values, counts, selected, rec, onToggle, limit, showAll, setShowAll,
}: {
  title: string; group: string; values: string[]; counts: Record<string, number>;
  selected: Set<string>; rec: Set<string>; onToggle: (v: string) => void; limit: number;
  showAll: Record<string, boolean>; setShowAll: (f: (p: Record<string, boolean>) => Record<string, boolean>) => void;
}) {
  const expanded = !!showAll[group];
  // Always show selected rows + up to `limit`.
  const visible = expanded ? values : values.filter((v, i) => i < limit || selected.has(v));
  return (
    <div>
      <div className="flex items-center justify-between" style={{ borderBottom: `1px solid ${PAL.navy}`, paddingBottom: 5 }}>
        <span className="text-[11px] font-bold uppercase" style={{ letterSpacing: '0.06em', color: PAL.navy }}>{title}</span>
        <span className="text-[11px]" style={{ color: PAL.muted }}>{selected.size} selected</span>
      </div>
      <div className="mt-1">
        {visible.map((v) => {
          const on = selected.has(v);
          const count = counts[v] ?? 0;
          return (
            <label key={v} style={{ display: 'grid', gridTemplateColumns: '18px 1fr 34px', alignItems: 'center', padding: '5px 0', cursor: 'pointer', opacity: count === 0 && !on ? 0.45 : 1 }}>
              <input type="checkbox" checked={on} onChange={() => onToggle(v)} style={{ width: 14, height: 14, accentColor: PAL.navy, margin: 0 }} />
              <span className="truncate text-[13px]" style={{ color: on ? PAL.navy : PAL.muted, fontWeight: on ? 700 : 500, paddingRight: 6 }}>
                {rec.has(v) && <span style={{ display: 'inline-block', width: 4, height: 4, borderRadius: 4, background: PAL.amber, marginRight: 6, verticalAlign: 'middle' }} />}
                {v}
              </span>
              <span className="text-[12px] text-right tabular-nums" style={{ color: on ? PAL.navy : PAL.muted }}>{count}</span>
            </label>
          );
        })}
        {values.length > limit && (
          <button onClick={() => setShowAll((p) => ({ ...p, [group]: !expanded }))} className="text-[11px] mt-1" style={{ color: PAL.amber }}>
            {expanded ? 'Show less' : `Show all ${values.length}`}
          </button>
        )}
      </div>
    </div>
  );
}

const EXPERT_GRID = '40px 1fr 92px 92px 92px 118px';
const PEOPLE_GRID = '40px 1fr 170px 92px 92px 118px';

function ResultsTable({
  mode, items, expanded, onExpand, onAct,
}: {
  mode: Mode; items: PersonItem[]; expanded: string | null;
  onExpand: (id: string) => void; onAct: (p: PersonItem, kind: 'message' | 'intro') => void;
}) {
  const grid = mode === 'experts' ? EXPERT_GRID : PEOPLE_GRID;
  const headers = mode === 'experts'
    ? ['', '', 'Authored', 'Reused', 'Engag.', '']
    : ['', '', 'Connection', 'Assets used', 'Last active', ''];
  return (
    <div>
      <div style={{ display: 'grid', gridTemplateColumns: grid, borderBottom: `1px solid ${PAL.navy}`, paddingBottom: 6 }}>
        {headers.map((h, i) => (
          <span key={i} className="text-[10px] font-bold uppercase" style={{ letterSpacing: '0.05em', color: PAL.muted, textAlign: i >= 2 && i <= 4 ? 'right' : 'left' }}>{h}</span>
        ))}
      </div>
      {items.map((p) => {
        const isOpen = expanded === p.id;
        return (
          <div key={p.id} style={{ borderBottom: hairline }}>
            <div style={{ display: 'grid', gridTemplateColumns: grid, alignItems: 'start', padding: '12px 0', gap: 4 }}>
              {/* avatar */}
              <span style={{ width: 36, height: 36, borderRadius: '50%', border: `1px solid ${PAL.border}`, display: 'grid', placeItems: 'center', fontSize: 12, fontWeight: 700, color: PAL.navy }}>
                {initials(p.name)}
              </span>
              {/* name + title + why */}
              <div className="min-w-0 pr-3">
                <button onClick={() => onExpand(p.id)} className="text-[14px] font-bold text-left" style={{ color: PAL.navy }}>{p.name}</button>
                <div className="text-[12px]" style={{ color: PAL.muted }}>{p.title} · {p.office}</div>
                <div className="text-[12px] mt-0.5" style={{ color: PAL.muted }}>
                  Matches {p.why.topics.join(' and ')}
                  {p.why.workedWith && <span style={{ color: PAL.amber, fontWeight: 600 }}> · Worked with you on {p.why.workedWith}</span>}
                </div>
              </div>
              {/* metric columns */}
              {mode === 'experts' ? (
                <>
                  <Metric v={p.metrics.authored} />
                  <Metric v={p.metrics.reused} />
                  <Metric v={p.metrics.engagements} />
                </>
              ) : (
                <>
                  <div className="text-[12px]" style={{ color: PAL.navy }}>
                    <div style={{ fontWeight: 600 }}>{p.connection.type}</div>
                    {p.connection.engagement && <div className="text-[11px]" style={{ color: PAL.muted }}>{p.connection.engagement}</div>}
                  </div>
                  <Metric v={p.metrics.assetsUsed} />
                  <div className="text-[12px] text-right tabular-nums" style={{ color: PAL.muted }}>{fmtDate(p.metrics.lastActive)}</div>
                </>
              )}
              {/* actions */}
              <div className="flex flex-col items-end gap-1 text-[12px]">
                <button onClick={() => onAct(p, 'message')} style={{ color: p.actions.message ? PAL.muted : PAL.amber, textDecoration: 'underline', textUnderlineOffset: 3 }}>
                  {p.actions.message ? 'Sent' : 'Message'}
                </button>
                <button onClick={() => onAct(p, p.connection.type === 'Worked with you' ? 'message' : 'intro')} style={{ color: PAL.amber, textDecoration: 'underline', textUnderlineOffset: 3 }}>
                  {secondAction(p)}
                </button>
              </div>
            </div>

            {isOpen && (
              <div style={{ display: 'grid', gridTemplateColumns: '40px 1fr 1fr 1fr', gap: 16, padding: '0 0 14px' }}>
                <span />
                <DetailCol title="Expertise">{p.skills.length ? p.skills.join(' · ') : '—'}</DetailCol>
                <DetailCol title="Most reused assets">
                  {p.topAssets.map((a) => (
                    <div key={a.id} className="text-[12px] mb-1" style={{ color: PAL.navy }}>{a.title} <span style={{ color: PAL.muted }}>· reused {a.reuse}×</span></div>
                  ))}
                </DetailCol>
                <DetailCol title="Reach out">
                  <div className="text-[12px]" style={{ color: PAL.navy }}>{p.connection.type}{p.connection.engagement ? ` · ${p.connection.engagement}` : ''}</div>
                  <div className="text-[12px]" style={{ color: PAL.muted }}>Availability: {p.availability}</div>
                  <div className="text-[11px] mt-1" style={{ color: PAL.muted }}>Engagement names appear only where cleared for your access.</div>
                </DetailCol>
              </div>
            )}
          </div>
        );
      })}
    </div>
  );
}

function Metric({ v }: { v: number }) {
  return <span className="text-[13px] text-right tabular-nums self-center" style={{ color: PAL.navy }}>{v.toLocaleString()}</span>;
}
function DetailCol({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div>
      <div className="text-[10px] font-bold uppercase mb-1.5" style={{ letterSpacing: '0.05em', color: PAL.muted }}>{title}</div>
      <div className="text-[12px]" style={{ color: PAL.navy }}>{children}</div>
    </div>
  );
}
function secondAction(p: PersonItem): string {
  if (p.actions.intro) return 'Requested';
  if (p.connection.type === 'Worked with you') return 'Book time';
  if (p.connection.type === 'Intro available') return `Intro via ${p.connection.viaName ?? 'colleague'}`;
  return 'Request intro';
}
function initials(name: string): string {
  const parts = name.split(' ').filter(Boolean);
  return ((parts[0]?.[0] ?? '') + (parts[1]?.[0] ?? '')).toUpperCase() || name.slice(0, 2).toUpperCase();
}
function fmtDate(iso: string): string {
  const d = new Date(iso);
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString(undefined, { month: 'short', year: 'numeric' });
}
