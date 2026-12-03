/** The Ontology Maturity Ladder — the app's centerpiece.
 *
 * One question, nine levels of ontology maturity, a live value at each. Drag the slider and watch the
 * answer move from confidently wrong to correct-and-cited.
 *
 * THE HONESTY RULE THAT SHAPES THIS COMPONENT: five of the nine rungs do not move the number. They add
 * synonyms, scoping, trust signals, instructions, evals — things that change whether the answer is
 * reachable, reproducible or provable, but not what it is. Those rungs are rendered as explicitly flat,
 * with a "same number" marker and an explanation of what they actually buy.
 *
 * Faking a smooth climb would be a better animation and a worse argument, and it would undercut the one
 * thing this whole demo is about. The real shape is more interesting anyway: a step at rung 2 when named
 * measures appear, the decisive jump at rung 5 when a Page states which basis is authoritative, then a
 * deliberate plateau — because everything after rung 5 exists to keep the number correct rather than to
 * change it.
 */
import { useMemo, useState } from "react";
import { LadderPayload, num, pct, useApi } from "../api";
import { CacheBadge, Card, ErrorState, Loading, Sql } from "./Common";
import { COMPONENTS, decodeComponents } from "../ontology";

const verdictColor = (v: string) =>
  /^correct/i.test(v) ? "var(--v-correct)"
  : /wrong/i.test(v) ? "var(--v-wrong)"
  : "var(--v-partial)";

export default function Ladder() {
  const { data, loading, error, reload } = useApi<LadderPayload>("/api/ladder");
  const [at, setAt] = useState(0);

  const rungs = data?.rungs ?? [];
  const current = rungs[Math.min(at, rungs.length - 1)];

  // Chart geometry from the measured values only — no interpolation, no invented points.
  const geom = useMemo(() => {
    const vals = rungs.map((r) => num(r.value)).filter((v): v is number => v !== null);
    if (!vals.length) return null;
    const hi = Math.max(...vals), lo = Math.min(...vals);
    const pad = (hi - lo) * 0.18 || 5;
    return { hi: hi + pad, lo: Math.max(0, lo - pad) };
  }, [rungs]);

  if (loading) return <Card title="Ontology Maturity Ladder"><Loading rows={6} label="Running nine queries…" /></Card>;
  if (error) return <Card title="Ontology Maturity Ladder"><ErrorState error={error} onRetry={reload} /></Card>;
  if (!data || !rungs.length) return <Card title="Ontology Maturity Ladder"><ErrorState error="No rungs returned." onRetry={reload} /></Card>;

  const span = data.span ?? {};
  const y = (v: number | null) => {
    if (v === null || !geom) return 100;
    return 100 - ((v - geom.lo) / (geom.hi - geom.lo)) * 100;
  };

  return (
    <>
      <Card
        title="Ontology Maturity Ladder"
        lede="One question, nine levels of ontology maturity, every value a live query. Drag the slider."
        right={<CacheBadge data={data} />}
      >
        <blockquote style={{
          margin: "0 0 18px", padding: "12px 16px", borderLeft: "3px solid var(--nw-blue)",
          background: "var(--nw-blue-soft)", borderRadius: "0 8px 8px 0", fontSize: 15, fontWeight: 600,
        }}>
          “{data.question}”
        </blockquote>

        <div className="grid three" style={{ marginBottom: 20 }}>
          <div>
            <div className="kpi-label">At rung 0 — no ontology</div>
            <div className="kpi" style={{ color: "var(--v-wrong)" }}>{pct(span.from_value)}</div>
            <div className="small muted">paid losses ÷ written premium</div>
          </div>
          <div>
            <div className="kpi-label">At rung 5 — Pages</div>
            <div className="kpi" style={{ color: "var(--v-correct)" }}>{pct(span.to_value)}</div>
            <div className="small muted">ultimate ÷ earned premium</div>
          </div>
          <div>
            <div className="kpi-label">Difference</div>
            <div className="kpi">{span.multiple ? `${span.multiple}×` : "—"}</div>
            <div className="small muted">
              {span.points !== undefined ? `${span.points} percentage points` : ""}
            </div>
          </div>
        </div>

        {/* Slider */}
        <label className="kpi-label" htmlFor="rung">Ontology maturity</label>
        <input
          id="rung" type="range" min={0} max={rungs.length - 1} step={1} value={at}
          onChange={(e) => setAt(Number(e.target.value))}
          style={{ width: "100%", marginTop: 6, accentColor: "var(--nw-blue)" }}
          aria-valuetext={`Rung ${at}: ${current?.title}`}
        />
        <div style={{ display: "flex", justifyContent: "space-between" }} className="small muted">
          <span>0 · raw tables</span><span>8 · fully governed</span>
        </div>

        {/* Climb chart. The SVG draws only the connecting lines (stretching a line is fine); every
         * label is HTML positioned by percentage, so text is never distorted by the viewBox scale —
         * which is what made the old all-SVG version look stretched. Flat segments are dashed/grey so
         * the deliberate plateau reads as intentional, not missing data. */}
        <div style={{ position: "relative", height: 190, marginTop: 24 }}>
          <svg viewBox="0 0 100 100" preserveAspectRatio="none"
               style={{ position: "absolute", inset: 0, width: "100%", height: "100%", overflow: "visible" }}
               aria-hidden>
            {rungs.slice(0, -1).map((r, i) => {
              const nx = rungs[i + 1];
              const x1 = (i / (rungs.length - 1)) * 100, x2 = ((i + 1) / (rungs.length - 1)) * 100;
              const y1 = y(num(r.value)), y2 = y(num(nx.value));
              const flat = !nx.changes_answer;
              return (
                <g key={i}>
                  <line x1={x1} y1={y1} x2={x2} y2={y1}
                        stroke={flat ? "var(--nw-muted)" : "var(--nw-blue)"}
                        strokeWidth={1.6} vectorEffect="non-scaling-stroke"
                        strokeDasharray={flat ? "4 4" : undefined} />
                  {!flat && <line x1={x2} y1={y1} x2={x2} y2={y2}
                                  stroke="var(--nw-blue)" strokeWidth={1.6}
                                  vectorEffect="non-scaling-stroke" />}
                </g>
              );
            })}
          </svg>
          {rungs.map((r, i) => {
            const left = (i / (rungs.length - 1)) * 100, top = y(num(r.value));
            const on = i === at;
            const col = verdictColor(r.verdict);
            return (
              <div key={r.rung} onClick={() => setAt(r.rung)}
                   style={{ position: "absolute", left: `${left}%`, top: `${top}%`,
                            transform: "translate(-50%, -50%)", cursor: "pointer",
                            display: "flex", flexDirection: "column", alignItems: "center", gap: 3 }}>
                <span style={{ fontSize: on ? 17 : 13, fontWeight: 700,
                               color: on ? col : "var(--nw-muted)", whiteSpace: "nowrap" }}>
                  {r.value ? `${r.value}%` : "—"}
                </span>
                <span style={{ width: on ? 13 : 9, height: on ? 13 : 9, borderRadius: "50%",
                               background: on ? col : "var(--nw-surface)",
                               border: `2px solid ${col}` }} />
              </div>
            );
          })}
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", marginTop: 4 }} className="small muted">
          <span>rung 0 · raw tables</span><span>rung 8 · fully governed</span>
        </div>
      </Card>

      {/* The selected rung in detail */}
      {current && (
        <Card>
          <div style={{ display: "flex", alignItems: "baseline", gap: 12, flexWrap: "wrap" }}>
            <span className="pill neutral">rung {current.rung}</span>
            <h2 style={{ margin: 0, flex: 1 }}>{current.title}</h2>
            <span className="pill" style={{
              background: `color-mix(in srgb, ${verdictColor(current.verdict)} 13%, transparent)`,
              color: verdictColor(current.verdict),
              borderColor: `color-mix(in srgb, ${verdictColor(current.verdict)} 32%, transparent)`,
            }}>{current.verdict}</span>
          </div>

          {/* Decoded ontology components this rung turns on — the O# codes spelled out inline. */}
          {decodeComponents(current.component).length > 0 && (
            <div style={{ marginTop: 10, display: "flex", flexDirection: "column", gap: 6 }}>
              <div className="kpi-label">Ontology components added at this rung</div>
              {decodeComponents(current.component).map((c) => (
                <div key={c.id} style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
                  <span className="pill neutral mono" style={{ flex: "0 0 auto" }}>{c.id}</span>
                  <span className="small"><strong>{c.name}</strong> — <span className="muted">{c.blurb}</span></span>
                </div>
              ))}
            </div>
          )}

          <div className="grid two" style={{ marginTop: 16 }}>
            <div>
              <div className="kpi-label">Answer at this rung</div>
              <div className="kpi" style={{ color: verdictColor(current.verdict) }}>
                {pct(current.value)}
              </div>
              <div className="small muted" style={{ marginTop: 2 }}>{current.basis}</div>

              <div style={{ marginTop: 14 }}>
                <div className="kpi-label">Adds</div>
                <div className="small">{current.adds}</div>
              </div>

              <div style={{ marginTop: 12, display: "flex", gap: 8, flexWrap: "wrap" }}>
                <span className={`pill ${current.source === "governed" ? "ok" : "bad"}`}>
                  {current.source === "governed" ? "governed tables" : "ungoverned tables"}
                </span>
                {current.changes_answer
                  ? <span className="pill warn">moves the number</span>
                  : <span className="pill neutral">same number as the rung below</span>}
                {current.cites_page &&
                  <span className="pill ok">defined by Page: {current.cites_page}</span>}
              </div>
            </div>

            <div>
              <div className="kpi-label">What this rung actually buys</div>
              <p style={{ marginTop: 6, fontSize: 13.5, maxWidth: "62ch" }}>{current.why}</p>
              {!current.changes_answer && (
                <p className="small" style={{
                  background: "var(--nw-blue-soft)", border: "1px solid var(--nw-line)",
                  borderRadius: 8, padding: "10px 12px", marginTop: 10,
                }}>
                  <strong>This rung does not change the answer, and the chart shows that honestly.</strong>{" "}
                  The number became correct at rung 5. Everything above it exists to keep the answer
                  correct when the question changes, the data is rebuilt, or somebody else asks.
                </p>
              )}
            </div>
          </div>

          <Sql sql={current.sql} label={`SQL an agent would run at rung ${current.rung}`} />
          {current.error && (
            <div className="state err" style={{ marginTop: 12 }}>{current.error}</div>
          )}
        </Card>
      )}

      {/* All rungs at a glance */}
      <Card title="Every rung" lede="The plateau from rung 5 onward is the point, not a gap in the data.">
        <table className="data">
          <thead>
            <tr>
              <th>Rung</th><th>Adds</th><th>Component</th>
              <th className="num">Answer</th><th>Moves it?</th><th>Verdict</th>
            </tr>
          </thead>
          <tbody>
            {rungs.map((r) => (
              <tr key={r.rung} onClick={() => setAt(r.rung)} style={{ cursor: "pointer" }}
                  aria-selected={r.rung === at}>
                <td><strong>{r.rung}</strong></td>
                <td>{r.title}</td>
                <td className="mono small muted">{r.component ?? "—"}</td>
                <td className="num" style={{ fontWeight: 700, color: verdictColor(r.verdict) }}>
                  {pct(r.value)}
                </td>
                <td>{r.changes_answer
                  ? <span className="pill warn">yes</span>
                  : <span className="pill neutral">no</span>}</td>
                <td className="small">{r.verdict}</td>
              </tr>
            ))}
          </tbody>
        </table>

        {/* Full decoder ring — every O# the ladder references, spelled out. */}
        <details style={{ marginTop: 14 }}>
          <summary className="small" style={{ cursor: "pointer", fontWeight: 700, color: "var(--nw-blue)" }}>
            Decoder ring — what the O# codes mean
          </summary>
          <div style={{ marginTop: 10, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8 }}
               className="gloss-grid">
            {Array.from(new Set(rungs.flatMap((r) => decodeComponents(r.component).map((c) => c.id))))
              .sort((a, b) => Number(a.slice(1)) - Number(b.slice(1)))
              .map((id) => (
                <div key={id} style={{ display: "flex", gap: 8, alignItems: "baseline" }}>
                  <span className="pill neutral mono" style={{ flex: "0 0 auto" }}>{id}</span>
                  <span className="small">
                    <strong>{COMPONENTS[id]?.name}</strong>
                    <span className="muted"> — {COMPONENTS[id]?.blurb}</span>
                  </span>
                </div>
              ))}
          </div>
          <p className="small muted" style={{ marginTop: 10 }}>
            These are the ontology components the ladder switches on. The full set of 20 (including Genie
            Agents, lineage, ABAC and the dashboard) is on the Ontology Health tab.
          </p>
        </details>
      </Card>
    </>
  );
}
