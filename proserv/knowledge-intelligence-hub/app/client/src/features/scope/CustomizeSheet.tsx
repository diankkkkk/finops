/**
 * Customize panel for the derived Discover scopes (scopeV2). Plain-text controls
 * (no chips): pin / hide values per dimension, choose which engagements feed
 * personalization, set a default scope, confirm + lock the primary profile, and
 * reset. End users shape their own result here; they never edit the logic.
 */
import { useEffect, useState } from 'react';
import { PAL, SERIF, hairline } from '@/shared/libraryTheme';
import {
  fetchOverrides, saveOverrides, resetOverrides, savePrimary,
  type ScopesResponse, type ScopeName, type Dim, type OverridesPayload,
} from './api';

// Engine taxonomy node names (what the API validates against).
const REGIONS = ['Europe', 'North America', 'EEMA', 'APAC', 'Latin America', 'Greater China'];
const INDUSTRIES = [
  'Financial Services', 'Healthcare & Life Sciences', 'Manufacturing & Automotive', 'Energy & Utilities',
  'Public & Social Sector', 'Aerospace & Defense', 'Media & Entertainment', 'Telecommunications',
  'Digital Natives / Technology', 'Gaming', 'Consumer Goods & Retail', 'Travel & Hospitality', 'Private Capital',
];
const PRACTICES = [
  'Corporate Strategy', 'M&A / Corporate Finance', 'Operations', 'Technology / Digital', 'Organization / People',
  'Marketing & Sales / Commercial', 'Risk & Compliance', 'Sustainability / ESG', 'Public Sector / Government',
];
type DimKey = 'regions' | 'industries' | 'practices';
const DIMS: Array<{ key: DimKey; dim: Dim; label: string; values: string[] }> = [
  { key: 'regions', dim: 'region', label: 'Region', values: REGIONS },
  { key: 'industries', dim: 'industry', label: 'Industry', values: INDUSTRIES },
  { key: 'practices', dim: 'practice', label: 'Practice', values: PRACTICES },
];
const anchorOf = (anchor: { region: string; practice: string; industry: string }, key: DimKey) =>
  key === 'regions' ? anchor.region : key === 'industries' ? anchor.industry : anchor.practice;

type DimMap = Record<DimKey, string[]>;
const emptyMap = (): DimMap => ({ regions: [], industries: [], practices: [] });

export function ScopeCustomizeSheet({
  anchor, engagements, onClose, onApplied,
}: {
  anchor: { region: string; practice: string; industry: string; subIndustries?: string[] };
  engagements: Array<{ engagementId: string; name: string }>;
  onClose: () => void;
  onApplied: (r: ScopesResponse) => void;
}) {
  const [pins, setPins] = useState<DimMap>(emptyMap);
  const [hides, setHides] = useState<DimMap>(emptyMap);
  const [excluded, setExcluded] = useState<string[]>([]);
  const [defaultScope, setDefaultScope] = useState<ScopeName>('recommended');
  const [primary, setPrimary] = useState({ region: anchor.region, practice: anchor.practice, industry: anchor.industry });
  const [locks, setLocks] = useState<Record<Dim, boolean>>({ region: false, industry: false, practice: false });
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    let alive = true;
    fetchOverrides().then((ov) => {
      if (!alive) return;
      setPins({ ...emptyMap(), ...(ov.pins ?? {}) } as DimMap);
      setHides({ ...emptyMap(), ...(ov.hides ?? {}) } as DimMap);
      setExcluded(ov.excludedEngagements ?? []);
      setDefaultScope((ov.defaultScope as ScopeName) ?? 'recommended');
    }).catch(() => {});
    return () => { alive = false; };
  }, []);

  const addTo = (set: React.Dispatch<React.SetStateAction<DimMap>>, key: DimKey, v: string) =>
    set((p) => (v && !p[key].includes(v) && p[key].length < 3 ? { ...p, [key]: [...p[key], v] } : p));
  const removeFrom = (set: React.Dispatch<React.SetStateAction<DimMap>>, key: DimKey, v: string) =>
    set((p) => ({ ...p, [key]: p[key].filter((x) => x !== v) }));

  const save = async () => {
    setBusy(true);
    try {
      const payload: OverridesPayload = { pins, hides, excludedEngagements: excluded, defaultScope };
      onApplied(await saveOverrides(payload));
      onClose();
    } catch { setBusy(false); }
  };
  const confirmPrimary = async () => {
    setBusy(true);
    try { onApplied(await savePrimary({ primaryRegion: primary.region, primaryPractice: primary.practice, primaryIndustry: primary.industry, locks })); }
    catch { /* ignore */ }
    setBusy(false);
  };
  const resetAll = async () => {
    setBusy(true);
    try { onApplied(await resetOverrides()); onClose(); } catch { setBusy(false); }
  };

  const label = { fontSize: 12, fontWeight: 700 as const, letterSpacing: '0.04em', textTransform: 'uppercase' as const, color: PAL.muted };
  const selStyle = { border: hairline, borderRadius: 8, padding: '6px 8px', fontSize: 13, background: PAL.surface, color: PAL.navy } as const;

  return (
    <div onClick={onClose} style={{ position: 'fixed', inset: 0, zIndex: 50, background: 'rgba(26,43,76,0.28)', display: 'flex', justifyContent: 'flex-end' }}>
      <div
        onClick={(e) => e.stopPropagation()}
        style={{ width: 'min(440px, 100%)', height: '100%', overflowY: 'auto', background: PAL.paper, borderLeft: hairline, padding: '22px 22px 40px' }}
      >
        <div className="flex items-start justify-between" style={{ marginBottom: 4 }}>
          <h3 style={{ fontFamily: SERIF, fontSize: 22, fontWeight: 600, color: PAL.navy, margin: 0 }}>Customize your view</h3>
          <button onClick={onClose} aria-label="Close" style={{ fontSize: 20, color: PAL.muted, lineHeight: 1 }}>×</button>
        </div>
        <p style={{ fontSize: 13, color: PAL.muted, margin: '0 0 18px' }}>
          Shape what shows up for you. Pins and hides never change what colleagues see — they only tune your own Recommended and Broaden sets.
        </p>

        {/* Pins */}
        {DIMS.map(({ key, label: lbl, values }) => {
          const anchorVal = anchorOf(anchor, key);
          const addable = values.filter((v) => v !== anchorVal && !pins[key].includes(v));
          return (
            <div key={`pin-${key}`} style={{ marginBottom: 14 }}>
              <div style={label}>Pin {lbl} <span style={{ color: PAL.muted, fontWeight: 500 }}>· {pins[key].length} of 3</span></div>
              {pins[key].map((v) => (
                <div key={v} className="flex items-center justify-between" style={{ fontSize: 13, color: PAL.navy, padding: '3px 0' }}>
                  <span>{v}</span>
                  <button onClick={() => removeFrom(setPins, key, v)} style={{ color: PAL.amber, fontSize: 12, textDecoration: 'underline' }}>remove</button>
                </div>
              ))}
              {pins[key].length < 3 && addable.length > 0 && (
                <select value="" onChange={(e) => addTo(setPins, key, e.target.value)} style={{ ...selStyle, marginTop: 4, width: '100%' }}>
                  <option value="">Add a {lbl.toLowerCase()}…</option>
                  {addable.map((v) => (<option key={v} value={v}>{v}</option>))}
                </select>
              )}
            </div>
          );
        })}

        <div style={{ borderTop: hairline, margin: '16px 0' }} />

        {/* Hides */}
        {DIMS.map(({ key, label: lbl, values }) => {
          const anchorVal = anchorOf(anchor, key);
          const addable = values.filter((v) => v !== anchorVal && !hides[key].includes(v));
          return (
            <div key={`hide-${key}`} style={{ marginBottom: 14 }}>
              <div style={label}>Hide {lbl}</div>
              {hides[key].map((v) => (
                <div key={v} className="flex items-center justify-between" style={{ fontSize: 13, color: PAL.navy, padding: '3px 0' }}>
                  <span>{v}</span>
                  <button onClick={() => removeFrom(setHides, key, v)} style={{ color: PAL.amber, fontSize: 12, textDecoration: 'underline' }}>unhide</button>
                </div>
              ))}
              {addable.length > 0 && (
                <select value="" onChange={(e) => addTo(setHides, key, e.target.value)} style={{ ...selStyle, marginTop: 4, width: '100%' }}>
                  <option value="">Hide a {lbl.toLowerCase()}…</option>
                  {addable.map((v) => (<option key={v} value={v}>{v}</option>))}
                </select>
              )}
            </div>
          );
        })}

        <div style={{ borderTop: hairline, margin: '16px 0' }} />

        {/* Engagements */}
        {engagements.length > 0 && (
          <div style={{ marginBottom: 14 }}>
            <div style={label}>Engagements used</div>
            <p style={{ fontSize: 12, color: PAL.muted, margin: '2px 0 6px' }}>Uncheck one to leave it out of your personalization.</p>
            {engagements.map((e) => {
              const on = !excluded.includes(e.engagementId);
              return (
                <label key={e.engagementId} className="flex items-center gap-2" style={{ fontSize: 13, color: PAL.navy, padding: '2px 0', cursor: 'pointer' }}>
                  <input
                    type="checkbox" checked={on}
                    onChange={() => setExcluded((p) => (on ? [...p, e.engagementId] : p.filter((x) => x !== e.engagementId)))}
                  />
                  <span>{e.name}</span>
                </label>
              );
            })}
          </div>
        )}

        <div style={{ borderTop: hairline, margin: '16px 0' }} />

        {/* Default scope */}
        <div style={{ marginBottom: 14 }}>
          <div style={label}>Default scope</div>
          <div className="flex gap-4" style={{ marginTop: 6 }}>
            {(['narrow', 'recommended', 'broaden'] as ScopeName[]).map((s) => (
              <label key={s} className="flex items-center gap-1.5" style={{ fontSize: 13, color: PAL.navy, cursor: 'pointer', textTransform: 'capitalize' }}>
                <input type="radio" name="defaultScope" checked={defaultScope === s} onChange={() => setDefaultScope(s)} />
                {s}
              </label>
            ))}
          </div>
        </div>

        <div style={{ borderTop: hairline, margin: '16px 0' }} />

        {/* Primary profile (confirm + lock) */}
        <div style={{ marginBottom: 10 }}>
          <div style={label}>Primary profile</div>
          <p style={{ fontSize: 12, color: PAL.muted, margin: '2px 0 8px' }}>Confirm your home region, practice and industry. A locked value fixes your Narrow anchor.</p>
          {([['region', 'Region', REGIONS], ['practice', 'Practice', PRACTICES], ['industry', 'Industry', INDUSTRIES]] as Array<[Dim, string, string[]]>).map(([dim, lbl, values]) => (
            <div key={dim} className="flex items-center gap-2" style={{ marginBottom: 6 }}>
              <select
                value={primary[dim]}
                onChange={(e) => setPrimary((p) => ({ ...p, [dim]: e.target.value }))}
                style={{ ...selStyle, flex: 1 }}
                aria-label={lbl}
              >
                {values.map((v) => (<option key={v} value={v}>{v}</option>))}
              </select>
              <label className="flex items-center gap-1" style={{ fontSize: 12, color: PAL.muted, cursor: 'pointer' }}>
                <input type="checkbox" checked={locks[dim]} onChange={() => setLocks((p) => ({ ...p, [dim]: !p[dim] }))} /> lock
              </label>
            </div>
          ))}
          <button onClick={confirmPrimary} disabled={busy} style={{ fontSize: 12, fontWeight: 700, color: PAL.navy, textDecoration: 'underline', textUnderlineOffset: 3 }}>
            Save profile
          </button>
        </div>

        <div style={{ borderTop: hairline, margin: '16px 0' }} />

        <div className="flex items-center justify-between">
          <button onClick={resetAll} disabled={busy} style={{ fontSize: 12, fontWeight: 700, color: PAL.amber, textDecoration: 'underline', textUnderlineOffset: 3 }}>
            Reset customizations
          </button>
          <div className="flex items-center gap-3">
            <button onClick={onClose} style={{ fontSize: 13, color: PAL.muted }}>Cancel</button>
            <button
              onClick={save} disabled={busy}
              style={{ fontSize: 13, fontWeight: 700, color: '#fff', background: PAL.navy, border: 'none', borderRadius: 8, padding: '8px 16px', cursor: 'pointer' }}
            >
              {busy ? 'Saving…' : 'Save'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
