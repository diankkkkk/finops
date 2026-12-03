/** Explainer diagrams, built as themed CSS boxes (not hand-SVG) so they stay crisp in dark mode and
 * reflow on a projector. Two visuals:
 *   OntologyStack — what the ontology is made of, and that every consumer reads the same governed layer.
 *   QuestionFlow  — how one question resolves: raw guess vs governed-and-cited.
 */
import type { ReactNode } from "react";

function Box({ children, tone = "surface", style }: {
  children: ReactNode; tone?: "surface" | "data" | "semantic" | "genie"; style?: React.CSSProperties;
}) {
  const bg = {
    surface: "var(--nw-surface)",
    data: "color-mix(in srgb, var(--nw-muted) 12%, var(--nw-surface))",
    semantic: "color-mix(in srgb, var(--nw-green) 12%, var(--nw-surface))",
    genie: "color-mix(in srgb, var(--nw-blue) 14%, var(--nw-surface))",
  }[tone];
  return (
    <div style={{
      background: bg, border: "1px solid var(--nw-line)", borderRadius: 10,
      padding: "12px 14px", ...style,
    }}>{children}</div>
  );
}

const Up = () => (
  <div aria-hidden style={{ textAlign: "center", color: "var(--nw-muted)", lineHeight: 1, margin: "2px 0" }}>▲</div>
);

const Chip = ({ children, accent }: { children: ReactNode; accent?: string }) => (
  <span style={{
    display: "inline-flex", alignItems: "center", gap: 6, padding: "5px 11px", borderRadius: 999,
    fontSize: 13.5, fontWeight: 600, background: "var(--nw-surface)",
    border: `1px solid ${accent ?? "var(--nw-line)"}`, color: "var(--nw-ink)", whiteSpace: "nowrap",
  }}>{children}</span>
);

/** The headline diagram: components + where they sit + who consumes them. */
export function OntologyStack() {
  const components = [
    { name: "Metric views", verb: "measure", desc: "KPIs defined once (loss ratio, 6 bases)" },
    { name: "Domains & subdomains", verb: "organize", desc: "group assets by business area" },
    { name: "Pages", verb: "define", desc: "authoritative meaning of each term" },
    { name: "Certification", verb: "establish trust", desc: "mark what's vouched for" },
  ];
  return (
    <div>
      {/* consumers */}
      <div style={{ fontSize: 13.5, fontWeight: 700, letterSpacing: "0.06em", textTransform: "uppercase",
                    color: "var(--nw-muted)", marginBottom: 8 }}>
        Everyone reads the <em>same</em> governed meaning
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8, marginBottom: 4 }}>
        <Chip accent="color-mix(in srgb, var(--nw-blue) 45%, transparent)">🧭 Genie One</Chip>
        <Chip accent="color-mix(in srgb, var(--nw-blue) 45%, transparent)">🤖 Genie Agents</Chip>
        <Chip>📊 Power BI</Chip>
        <Chip>📈 Tableau</Chip>
        <Chip>🐍 Notebooks</Chip>
        <Chip>📓 AI/BI dashboards</Chip>
      </div>
      <Up />

      {/* the ontology */}
      <Box tone="genie">
        <div style={{ display: "flex", alignItems: "baseline", gap: 10, flexWrap: "wrap", marginBottom: 10 }}>
          <strong style={{ fontSize: 15 }}>The Genie Ontology</strong>
          <span className="small" style={{ color: "var(--nw-muted)" }}>
            modeled context you write <strong>+</strong> context Genie infers — modeled wins conflicts
          </span>
        </div>
        <div style={{ display: "grid", gridTemplateColumns: "repeat(4, 1fr)", gap: 8 }}
             className="onto-components">
          {components.map((c) => (
            <div key={c.name} style={{
              background: "var(--nw-surface)", border: "1px solid var(--nw-line)",
              borderRadius: 8, padding: "10px 11px",
            }}>
              <div style={{ fontWeight: 700, fontSize: 13 }}>{c.name}</div>
              <div style={{ fontSize: 13.5, fontWeight: 700, color: "var(--nw-green)",
                            textTransform: "uppercase", letterSpacing: "0.04em", margin: "2px 0 4px" }}>
                {c.verb}
              </div>
              <div className="small" style={{ color: "var(--nw-muted)" }}>{c.desc}</div>
            </div>
          ))}
        </div>
      </Box>
      <Up />

      {/* data */}
      <Box tone="data">
        <strong style={{ fontSize: 13 }}>Governed data</strong>
        <span className="small" style={{ color: "var(--nw-muted)", marginLeft: 8 }}>
          Unity Catalog tables — the same rows the whole company already shares
        </span>
      </Box>

      <p className="small" style={{ color: "var(--nw-muted)", marginTop: 12, maxWidth: "80ch" }}>
        The point of the picture: the meaning lives in the middle layer, <strong>on top of the data,
        below every tool</strong>. An AI agent reads it the same way Power BI does — so they can't
        disagree. Put that meaning inside a single BI tool instead and the agent can't reach it at all.
      </p>
    </div>
  );
}

/** How one question resolves — the contrast in two rows. */
export function QuestionFlow() {
  return (
    <div style={{ display: "grid", gap: 10 }}>
      <div style={{ fontSize: 13.5, fontWeight: 700 }}>
        “What was our loss ratio for Commercial General Liability, 2025?”
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: 10 }} className="flow-two">
        <Box style={{ borderColor: "color-mix(in srgb, var(--nw-red) 40%, transparent)" }}>
          <div style={{ fontWeight: 700, color: "var(--v-wrong)", marginBottom: 6 }}>Without ontology</div>
          <div className="small" style={{ color: "var(--nw-muted)" }}>
            Agent reads column names → picks a basis at random → <strong>“10.6%”</strong>, confidently,
            with no way for you to know it chose paid-over-written on a long-tail line.
          </div>
        </Box>
        <Box style={{ borderColor: "color-mix(in srgb, var(--nw-green) 40%, transparent)" }}>
          <div style={{ fontWeight: 700, color: "var(--v-correct)", marginBottom: 6 }}>With ontology</div>
          <div className="small" style={{ color: "var(--nw-muted)" }}>
            The governed definition says long-tail ⇒ ultimate basis → <strong>“52.1%”</strong>.
            Genie One <strong>cites the Page</strong> so you can check it; a Genie Agent applies the same
            rule from its instructions and the metric view.
          </div>
        </Box>
      </div>
    </div>
  );
}

/* ------------------------------------------------------------------ convergence diagram */

/** SemanticLayer — the headline "it all comes together" graphic.
 *
 * Four ontology components (table metadata, metric views, domains/subdomains, Pages) sit on the
 * governed data and CONVERGE (via connector lines) into a single Semantic Layer bar, which then FANS
 * OUT to every consumer surface — AI (Genie One, Genie Agents) and BI (Power BI, Tableau, dashboards).
 * The whole point is visual: many governed pieces -> one shared meaning -> every surface reads it.
 */
export function SemanticLayer() {
  const components = [
    { name: "Table metadata", sub: "comments · keys · lineage" },
    { name: "Metric views", sub: "governed KPIs (loss ratio)" },
    { name: "Domains & subdomains", sub: "organized by business area" },
    { name: "Pages", sub: "definitions Genie One cites" },
    { name: "Certification", sub: "which source to trust" },
  ];
  const consumers = [
    { label: "Genie One", kind: "ai" },
    { label: "Genie Agents", kind: "ai" },
    { label: "AI/BI dashboard", kind: "bi" },
    { label: "Power BI", kind: "bi" },
    { label: "Tableau", kind: "bi" },
  ];
  // Vertical rails: one straight line per grid column, centered under/over each box, connecting the
  // box row to the full-width semantic bar. (Columns are evenly spaced, so centers are (i+0.5)/n.)
  const Rails = ({ n }: { n: number }) => (
    <svg viewBox="0 0 100 10" preserveAspectRatio="none" aria-hidden
         style={{ width: "100%", height: 22, display: "block" }}>
      {Array.from({ length: n }).map((_, i) => {
        const x = ((i + 0.5) / n) * 100;
        return <line key={i} x1={x} y1={0} x2={x} y2={10}
                     stroke="var(--nw-blue)" strokeWidth={2} strokeOpacity={0.6}
                     vectorEffect="non-scaling-stroke" />;
      })}
    </svg>
  );
  // Boxes carry a clearly-lifted fill so they separate from the dark canvas (contrast request).
  const node = (bg: string, border: string): React.CSSProperties => ({
    background: bg, border: `1.5px solid ${border}`, borderRadius: 8, padding: "10px 11px",
    textAlign: "center" as const,
  });

  return (
    <div>
      {/* consumers */}
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${consumers.length}, 1fr)`, gap: 8 }}
           className="conv-row">
        {consumers.map((c) => (
          <div key={c.label} style={node(
            c.kind === "ai" ? "color-mix(in srgb, var(--nw-blue) 24%, var(--nw-surface))"
                            : "color-mix(in srgb, var(--nw-ink) 9%, var(--nw-surface))",
            c.kind === "ai" ? "color-mix(in srgb, var(--nw-blue) 60%, transparent)"
                            : "var(--nw-line)")}>
            <div style={{ fontSize: 14.5, fontWeight: 700 }}>{c.label}</div>
            <div className="small muted">{c.kind === "ai" ? "AI consumer" : "BI consumer"}</div>
          </div>
        ))}
      </div>

      <Rails n={consumers.length} />

      {/* the semantic layer bar */}
      <div style={{
        background: "color-mix(in srgb, var(--nw-green) 24%, var(--nw-surface))",
        border: "2px solid color-mix(in srgb, var(--nw-green) 70%, transparent)",
        borderRadius: 10, padding: "15px 18px", textAlign: "center",
      }}>
        <div style={{ fontSize: 17, fontWeight: 700 }}>Semantic layer — the Genie Ontology</div>
        <div className="small" style={{ marginTop: 2, color: "var(--nw-ink)", opacity: 0.85 }}>
          One governed definition of every term, read identically by every surface above
        </div>
      </div>

      <Rails n={components.length} />

      {/* the components that converge into it */}
      <div style={{ display: "grid", gridTemplateColumns: `repeat(${components.length}, 1fr)`, gap: 8 }}
           className="conv-row">
        {components.map((c) => (
          <div key={c.name} style={node(
            "color-mix(in srgb, var(--nw-blue) 16%, var(--nw-surface))",
            "color-mix(in srgb, var(--nw-blue) 50%, transparent)")}>
            <div style={{ fontSize: 14, fontWeight: 700 }}>{c.name}</div>
            <div className="small muted">{c.sub}</div>
          </div>
        ))}
      </div>

      <Up />

      {/* the data underneath */}
      <div style={node("color-mix(in srgb, var(--nw-ink) 11%, var(--nw-surface))", "var(--nw-line)")}>
        <div style={{ fontSize: 14, fontWeight: 700 }}>Governed data — Unity Catalog tables</div>
        <div className="small muted">the same rows the whole company already shares</div>
      </div>

      <p className="small" style={{ marginTop: 16, maxWidth: "84ch" }}>
        Read it top to bottom: five governed pieces — <strong>table metadata, metric views,
        domains &amp; subdomains, Pages, and certification</strong> — come together into one
        <strong> semantic layer</strong>. Every consumer above, whether an <strong>AI agent</strong> or a
        <strong> BI tool</strong>, reads that single layer, so they all compute “loss ratio” the same way.
        Put the meaning inside any one tool instead and the others — especially the AI — can’t reach it.
      </p>
    </div>
  );
}
