/**
 * Admin Configure mode (inside Manage & Measure) — tune HOW recommendations
 * behave: the three relationship graphs + the scope config knobs, with
 * draft → preview → publish → rollback and an audit log. Admin-only; the server
 * enforces the gate on every endpoint (this UI just hides the controls).
 */
import { useEffect, useState, useCallback } from 'react';
import { PAL, hairline, amberWash } from '@/shared/libraryTheme';
import {
  fetchScopeConfig, saveScopeDraft, discardScopeDraft, previewScopeImpact,
  publishScopeConfig, rollbackScopeConfig, fetchScopeVersions, fetchScopeAudit,
  fetchScopeSuggestions, decideScopeSuggestion,
  type ScopeVersion, type ScopeConfigShape, type EdgeTriple, type PreviewImpact, type Dim,
} from './api';

const REGIONS = ['Europe', 'North America', 'EEMA', 'APAC', 'Latin America', 'Greater China'];
const INDUSTRIES = ['Financial Services', 'Healthcare & Life Sciences', 'Manufacturing & Automotive', 'Energy & Utilities', 'Public & Social Sector', 'Aerospace & Defense', 'Media & Entertainment', 'Telecommunications', 'Digital Natives / Technology', 'Gaming', 'Consumer Goods & Retail', 'Travel & Hospitality', 'Private Capital'];
const PRACTICES = ['Corporate Strategy', 'M&A / Corporate Finance', 'Operations', 'Technology / Digital', 'Organization / People', 'Marketing & Sales / Commercial', 'Risk & Compliance', 'Sustainability / ESG', 'Public Sector / Government'];
const NODES: Record<Dim, string[]> = { region: REGIONS, industry: INDUSTRIES, practice: PRACTICES };
const DIMS: Array<{ dim: Dim; label: string }> = [{ dim: 'practice', label: 'Practices' }, { dim: 'industry', label: 'Industries' }, { dim: 'region', label: 'Regions' }];

const card: React.CSSProperties = { background: PAL.surface, border: hairline, borderRadius: 12 };
const num: React.CSSProperties = { border: hairline, borderRadius: 6, padding: '3px 6px', width: 68, fontSize: 13, fontVariantNumeric: 'tabular-nums' };
const eyebrow: React.CSSProperties = { fontSize: 11, fontWeight: 700, letterSpacing: '0.06em', textTransform: 'uppercase', color: PAL.muted };

export function ConfigureMode() {
  const [published, setPublished] = useState<ScopeVersion | null>(null);
  const [config, setConfig] = useState<ScopeConfigShape>({});
  const [edges, setEdges] = useState<Partial<Record<Dim, EdgeTriple[]>>>({});
  const [note, setNote] = useState('');
  const [dirty, setDirty] = useState(false);
  const [hasDraft, setHasDraft] = useState(false);
  const [preview, setPreview] = useState<PreviewImpact | null>(null);
  const [versions, setVersions] = useState<ScopeVersion[]>([]);
  const [audit, setAudit] = useState<Array<{ id: number; actor: string | null; action: string; version: number | null; createdAt: string }>>([]);
  const [suggestions, setSuggestions] = useState<Array<{ id: number; dimension: string; nodeA: string; nodeB: string; currentWeight: number; proposedWeight: number; supportUsers: number }>>([]);
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState<string | null>(null);

  const loadAux = useCallback(() => {
    fetchScopeVersions().then(setVersions).catch(() => {});
    fetchScopeAudit().then(setAudit).catch(() => {});
    fetchScopeSuggestions().then(setSuggestions).catch(() => {});
  }, []);
  useEffect(() => {
    fetchScopeConfig().then(({ published: pub, draft }) => {
      setPublished(pub);
      const base = draft ?? pub;
      setConfig((base?.config ?? {}) as ScopeConfigShape);
      setEdges((base?.edges ?? {}) as Partial<Record<Dim, EdgeTriple[]>>);
      setHasDraft(!!draft);
      setDirty(false);
    }).catch((e) => setMsg(String(e)));
    loadAux();
  }, [loadAux]);

  const mark = () => { setDirty(true); setPreview(null); };
  const setNum = (path: string[], v: number) => {
    setConfig((prev) => {
      const next = structuredClone(prev) as Record<string, unknown>;
      let o = next as Record<string, unknown>;
      for (let i = 0; i < path.length - 1; i++) { o[path[i]] = o[path[i]] ?? {}; o = o[path[i]] as Record<string, unknown>; }
      o[path[path.length - 1]] = v;
      return next as ScopeConfigShape;
    });
    mark();
  };
  const setEdgeWeight = (dim: Dim, idx: number, w: number) => {
    setEdges((prev) => { const list = [...(prev[dim] ?? [])]; list[idx] = [list[idx][0], list[idx][1], w]; return { ...prev, [dim]: list }; });
    mark();
  };
  const removeEdge = (dim: Dim, idx: number) => { setEdges((prev) => ({ ...prev, [dim]: (prev[dim] ?? []).filter((_, i) => i !== idx) })); mark(); };
  const addEdge = (dim: Dim, a: string, b: string, w: number) => {
    if (!a || !b || a === b) return;
    setEdges((prev) => {
      const list = [...(prev[dim] ?? [])];
      if (list.some(([x, y]) => (x === a && y === b) || (x === b && y === a))) return prev;
      list.push([a, b, w]);
      return { ...prev, [dim]: list };
    });
    mark();
  };

  const doSave = async () => { setBusy(true); setMsg(null); try { await saveScopeDraft({ config, edges, note: note || null }); setHasDraft(true); setDirty(false); setMsg('Draft saved.'); loadAux(); } catch (e) { setMsg(String(e)); } setBusy(false); };
  const doPreview = async () => { setBusy(true); setMsg(null); try { setPreview(await previewScopeImpact({ config, edges })); } catch (e) { setMsg(String(e)); } setBusy(false); };
  const doPublish = async () => {
    if (!note.trim()) { setMsg('A publish note is required.'); return; }
    setBusy(true); setMsg(null);
    try { if (dirty || !hasDraft) await saveScopeDraft({ config, edges, note }); const pub = await publishScopeConfig(note); setPublished(pub); setHasDraft(false); setDirty(false); setPreview(null); setNote(''); setMsg(`Published v${pub.version}.`); loadAux(); }
    catch (e) { setMsg(String(e)); }
    setBusy(false);
  };
  const doDiscard = async () => { setBusy(true); try { await discardScopeDraft(); const { published: pub } = await fetchScopeConfig(); setPublished(pub); setConfig((pub?.config ?? {}) as ScopeConfigShape); setEdges((pub?.edges ?? {}) as Partial<Record<Dim, EdgeTriple[]>>); setHasDraft(false); setDirty(false); setPreview(null); setMsg('Draft discarded.'); loadAux(); } catch (e) { setMsg(String(e)); } setBusy(false); };
  const doRollback = async (v: number) => { setBusy(true); try { const pub = await rollbackScopeConfig(v); setPublished(pub); setConfig((pub.config ?? {}) as ScopeConfigShape); setEdges((pub.edges ?? {}) as Partial<Record<Dim, EdgeTriple[]>>); setMsg(`Rolled back — published v${pub.version}.`); loadAux(); } catch (e) { setMsg(String(e)); } setBusy(false); };
  const decide = async (id: number, d: 'accept' | 'reject') => { await decideScopeSuggestion(id, d).catch(() => {}); fetchScopeSuggestions().then(setSuggestions).catch(() => {}); };

  const pubNum = (path: string[]): number | undefined => {
    let o = published?.config as Record<string, unknown> | undefined;
    for (const k of path) { if (o == null) return undefined; o = o[k] as Record<string, unknown>; }
    return typeof o === 'number' ? (o as unknown as number) : undefined;
  };
  const Knob = ({ label, path, step = 0.05, min = 0, max = 1 }: { label: string; path: string[]; step?: number; min?: number; max?: number }) => {
    let o = config as Record<string, unknown> | undefined;
    for (const k of path) o = o?.[k] as Record<string, unknown>;
    const val = typeof o === 'number' ? (o as unknown as number) : '';
    const pv = pubNum(path);
    return (
      <label className="flex items-center justify-between gap-3" style={{ fontSize: 13, color: PAL.navy, padding: '3px 0' }}>
        <span>{label}</span>
        <span className="flex items-center gap-2">
          {pv != null && <span style={{ fontSize: 11, color: PAL.muted }}>pub {pv}</span>}
          <input type="number" step={step} min={min} max={max} value={val as number} style={num} onChange={(e) => setNum(path, Number(e.target.value))} />
        </span>
      </label>
    );
  };

  return (
    <div className="flex flex-col gap-4">
      {(dirty || hasDraft) && (
        <div className="flex items-center justify-between px-4 py-2.5" style={{ ...card, background: amberWash(10), borderColor: PAL.amber }}>
          <span style={{ fontSize: 13, color: PAL.navy, fontWeight: 600 }}>
            {dirty ? 'Unsaved draft changes' : 'A saved draft is not yet published'} — users still see the published config (v{published?.version ?? '—'}).
          </span>
          <button onClick={doDiscard} disabled={busy} style={{ fontSize: 12, fontWeight: 700, color: PAL.amber, textDecoration: 'underline' }}>Discard draft</button>
        </div>
      )}
      {msg && <div className="px-4 py-2" style={{ ...card, fontSize: 13, color: PAL.navy }}>{msg}</div>}

      <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-4 items-start">
        <div className="flex flex-col gap-4 min-w-0">
          {/* Relationship graphs */}
          {DIMS.map(({ dim, label }) => (
            <GraphEditor key={dim} dim={dim} label={label} edges={edges[dim] ?? []} onWeight={(i, w) => setEdgeWeight(dim, i, w)} onRemove={(i) => removeEdge(dim, i)} onAdd={(a, b, w) => addEdge(dim, a, b, w)} />
          ))}
        </div>

        <div className="flex flex-col gap-4">
          {/* Scope config knobs */}
          <div className="p-4" style={card}>
            <div style={eyebrow}>Scope config</div>
            <div className="mt-2">
              <Knob label="Weight · graph" path={['weights', 'graph']} />
              <Knob label="Weight · signal" path={['weights', 'signal']} />
              <Knob label="Threshold · region" path={['threshold', 'region']} />
              <Knob label="Threshold · industry" path={['threshold', 'industry']} />
              <Knob label="Threshold · practice" path={['threshold', 'practice']} />
              <Knob label="Companion edge ≥" path={['companion', 'practice']} />
              <Knob label="Rec · extra regions" path={['caps', 'recommended', 'extraRegions']} step={1} max={5} />
              <Knob label="Rec · companion practices" path={['caps', 'recommended', 'companionPractices']} step={1} max={3} />
              <Knob label="Broaden · extra regions" path={['caps', 'broaden', 'extraRegions']} step={1} max={5} />
              <Knob label="Broaden · extra industries" path={['caps', 'broaden', 'extraIndustries']} step={1} max={5} />
              <Knob label="Broaden · extra practices" path={['caps', 'broaden', 'extraPractices']} step={1} max={5} />
              <Knob label="Narrow sub cap" path={['narrowSubCap']} step={1} max={6} />
              <Knob label="Max pins" path={['maxPins']} step={1} max={6} />
            </div>
          </div>

          {/* Draft / preview / publish */}
          <div className="p-4 flex flex-col gap-2" style={card}>
            <div style={eyebrow}>Draft → publish</div>
            <input value={note} onChange={(e) => setNote(e.target.value)} placeholder="Publish note (required)…" style={{ ...num, width: '100%', padding: '7px 9px' }} />
            <div className="flex flex-wrap gap-2">
              <button onClick={doSave} disabled={busy} style={{ fontSize: 13, fontWeight: 700, color: PAL.navy, border: hairline, borderRadius: 8, padding: '7px 12px' }}>Save draft</button>
              <button onClick={doPreview} disabled={busy} style={{ fontSize: 13, fontWeight: 700, color: PAL.navy, border: hairline, borderRadius: 8, padding: '7px 12px' }}>Preview impact</button>
              <button onClick={doPublish} disabled={busy} style={{ fontSize: 13, fontWeight: 700, color: '#fff', background: PAL.navy, borderRadius: 8, padding: '7px 14px' }}>Publish</button>
            </div>
            {preview && (
              <div className="mt-1" style={{ fontSize: 12, color: PAL.navy }}>
                <div style={{ fontWeight: 700 }}>{preview.usersAffected} of {preview.sampleSize} personas change</div>
                {preview.personas.filter((p) => p.changed).map((p) => (<div key={p.name} style={{ color: PAL.muted }}>· {p.name}</div>))}
                {preview.usersAffected === 0 && <div style={{ color: PAL.muted }}>No change vs the published config.</div>}
              </div>
            )}
          </div>

          {/* Versions + rollback */}
          <div className="p-4" style={card}>
            <div style={eyebrow}>Versions</div>
            <div className="mt-2 flex flex-col gap-1.5">
              {versions.slice(0, 8).map((v) => (
                <div key={v.version} className="flex items-center justify-between" style={{ fontSize: 12 }}>
                  <span style={{ color: PAL.navy }}>
                    v{v.version} <span style={{ color: v.status === 'published' ? PAL.amber : PAL.muted, fontWeight: 700 }}>{v.status}</span>
                    {v.note && <span style={{ color: PAL.muted }}> — {v.note}</span>}
                  </span>
                  {v.status !== 'published' && v.status !== 'draft' && (
                    <button onClick={() => doRollback(v.version)} disabled={busy} style={{ color: PAL.amber, fontWeight: 700, textDecoration: 'underline' }}>roll back</button>
                  )}
                </div>
              ))}
            </div>
          </div>

          {/* Suggestions */}
          {suggestions.length > 0 && (
            <div className="p-4" style={card}>
              <div style={eyebrow}>Suggestions</div>
              <div className="mt-2 flex flex-col gap-2">
                {suggestions.map((s) => (
                  <div key={s.id} style={{ fontSize: 12, color: PAL.navy }}>
                    <div>{s.nodeA} ↔ {s.nodeB} <span style={{ color: PAL.muted }}>({s.dimension})</span></div>
                    <div style={{ color: PAL.muted }}>{s.currentWeight} → {s.proposedWeight} · {s.supportUsers} users</div>
                    <div className="flex gap-3 mt-0.5">
                      <button onClick={() => decide(s.id, 'accept')} style={{ color: PAL.navy, fontWeight: 700, textDecoration: 'underline' }}>accept</button>
                      <button onClick={() => decide(s.id, 'reject')} style={{ color: PAL.muted, textDecoration: 'underline' }}>reject</button>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {/* Audit */}
          <div className="p-4" style={card}>
            <div style={eyebrow}>Audit log</div>
            <div className="mt-2 flex flex-col gap-1" style={{ maxHeight: 180, overflowY: 'auto' }}>
              {audit.slice(0, 30).map((a) => (
                <div key={a.id} style={{ fontSize: 11.5, color: PAL.muted }}>
                  <span style={{ color: PAL.navy, fontWeight: 600 }}>{a.action}</span>{a.version != null ? ` v${a.version}` : ''} · {a.actor ?? 'system'} · {new Date(a.createdAt).toLocaleString()}
                </div>
              ))}
              {audit.length === 0 && <div style={{ fontSize: 12, color: PAL.muted }}>No changes yet.</div>}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function GraphEditor({ dim, label, edges, onWeight, onRemove, onAdd }: {
  dim: Dim; label: string; edges: EdgeTriple[];
  onWeight: (idx: number, w: number) => void; onRemove: (idx: number) => void; onAdd: (a: string, b: string, w: number) => void;
}) {
  const nodes = NODES[dim];
  const [filter, setFilter] = useState('');
  const [a, setA] = useState(''); const [b, setB] = useState(''); const [w, setW] = useState(0.5);
  const rows = edges.map((e, i) => ({ e, i })).filter(({ e }) => !filter || e[0] === filter || e[1] === filter);
  return (
    <div className="p-4" style={card}>
      <div className="flex items-center justify-between">
        <div style={eyebrow}>{label} · {edges.length} edges</div>
        <select value={filter} onChange={(e) => setFilter(e.target.value)} style={{ ...num, width: 'auto' }}>
          <option value="">filter: all nodes</option>
          {nodes.map((n) => (<option key={n} value={n}>{n}</option>))}
        </select>
      </div>
      <div className="mt-2 flex flex-col gap-1" style={{ maxHeight: 240, overflowY: 'auto' }}>
        {rows.map(({ e, i }) => (
          <div key={`${e[0]}|${e[1]}`} className="flex items-center justify-between gap-2" style={{ fontSize: 12.5, color: PAL.navy }}>
            <span className="truncate" title={`${e[0]} ↔ ${e[1]}`}>{e[0]} ↔ {e[1]}</span>
            <span className="flex items-center gap-2 shrink-0">
              <input type="number" step={0.05} min={0} max={1} value={e[2]} style={num} onChange={(ev) => onWeight(i, Number(ev.target.value))} />
              <button onClick={() => onRemove(i)} style={{ color: PAL.amber, fontSize: 11, textDecoration: 'underline' }}>remove</button>
            </span>
          </div>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2 mt-2 pt-2" style={{ borderTop: hairline }}>
        <select value={a} onChange={(e) => setA(e.target.value)} style={{ ...num, width: 'auto', maxWidth: 150 }}>
          <option value="">node A…</option>{nodes.map((n) => (<option key={n} value={n}>{n}</option>))}
        </select>
        <select value={b} onChange={(e) => setB(e.target.value)} style={{ ...num, width: 'auto', maxWidth: 150 }}>
          <option value="">node B…</option>{nodes.map((n) => (<option key={n} value={n}>{n}</option>))}
        </select>
        <input type="number" step={0.05} min={0} max={1} value={w} style={num} onChange={(e) => setW(Number(e.target.value))} />
        <button onClick={() => { onAdd(a, b, w); setA(''); setB(''); }} style={{ fontSize: 12, fontWeight: 700, color: PAL.navy, border: hairline, borderRadius: 7, padding: '4px 10px' }}>Add edge</button>
      </div>
    </div>
  );
}
