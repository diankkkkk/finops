/** Ontology concepts explainer — U11.
 *
 * Adapted from the requester's own brief (technical-concepts/genie-ontology-on-databricks.html), keeping
 * its argument arc and voice, with two changes: every illustration is rebuilt on this demo's P&C data
 * rather than the brief's retail example, and section 3 is new material the brief only implies.
 *
 * Section 3 is the argument the requester specifically asked for: semantics moved DOWN the stack. It
 * names Tableau, Power BI and Looker directly, and it is strictly about architectural placement — where
 * meaning lives and who can reach it — never about product quality (NFR-08). BI semantic layers solved
 * the problem they were built for. What changed is the consumer.
 *
 * "OntoRank" does not appear anywhere here. The brief flags it as an unverified, likely-internal
 * engineering name; the mechanism is shown using only publicly documented terms (ADR-0007).
 */
import { useState } from "react";
import { DriftPayload, pct, useApi } from "../api";
import { Card, ErrorState, Loading } from "./Common";
import { SemanticLayer, QuestionFlow } from "./Diagrams";

type Altitude = "bi" | "data";

export default function Explainer() {
  const { data, loading, error, reload } = useApi<DriftPayload>("/api/explainer/drift");
  const [altitude, setAltitude] = useState<Altitude>("data");

  return (
    <>
      {/* ---------------------------------------------------------------- 0 · orientation for newcomers */}
      <Card title="Basic idea behind Ontology"
            lede="A data ontology is simply the written-down meaning of your data — what each term means,
                  which definition is authoritative, how things relate. Humans carried that meaning in
                  their heads for decades. An AI can't. This whole demo is about putting that meaning
                  somewhere the AI can read it.">
        <SemanticLayer />
      </Card>

      {/* ---------------------------------------------------------------- 1 */}
      <Card title="1 · What an ontology actually is">
        <p style={{ maxWidth: "76ch" }}>
          Raw tables tell you what values <em>exist</em>. They do not tell you what those values
          <em> mean</em>. An ontology is the explicit, governed specification of that meaning: the
          entities your business recognizes, the attributes that describe them, the relationships between
          them, and — the part that matters most here — the <strong>vocabulary and rules</strong> that
          decide which of several defensible readings is the authoritative one.
        </p>
        <p style={{ maxWidth: "76ch" }}>
          In Databricks the human-modeled half of that is Unity Catalog semantics: <strong>metric
          views</strong> measure, <strong>domains</strong> organize, <strong>Pages</strong> define, and
          <strong> certification</strong> establishes trust. Genie fuses it with context it infers from
          your schema, keys, lineage and usage — and when the two disagree, the half you wrote down wins.
        </p>
        <div style={{ marginTop: 16 }}>
          <QuestionFlow />
        </div>
      </Card>

      {/* ---------------------------------------------------------------- 2 */}
      <Card title="2 · Why AI changed the stakes">
        <div className="grid two">
          <div>
            <div className="kpi-label">A human reading a dashboard needs</div>
            <ul style={{ fontSize: 13.5, paddingLeft: 20 }}>
              <li>A chart</li>
              <li>A title: “Loss Ratio by Line”</li>
              <li>Axis labels</li>
              <li>Their own knowledge of accident-year convention</li>
              <li>A colleague to ask when something looks odd</li>
            </ul>
            <p className="small muted" style={{ maxWidth: "46ch" }}>
              The human silently fills every gap from memory. That is exactly why BI-layer semantics were
              sufficient for thirty years.
            </p>
          </div>
          <div>
            <div className="kpi-label">An LLM answering the same question needs</div>
            <ul style={{ fontSize: 13.5, paddingLeft: 20 }}>
              <li>The measure’s exact expression</li>
              <li>Which of six bases this is, and which is the default</li>
              <li>Synonyms: <span className="mono">LR</span>, <span className="mono">AY LR</span>,
                  <span className="mono"> booked loss ratio</span></li>
              <li>That convention, written down and retrievable</li>
              <li>A citation it can hand back to the reader</li>
            </ul>
            <p className="small" style={{
              maxWidth: "46ch", background: "var(--nw-blue-soft)", padding: "10px 12px",
              borderRadius: 8, border: "1px solid var(--nw-line)",
            }}>
              <strong>There is no human at the end of the pipe to catch the error.</strong> An agent that
              cannot reach the definition does not stop and ask — it infers one from column names and
              answers with total confidence.
            </p>
          </div>
        </div>
      </Card>

      {/* ---------------------------------------------------------------- 3 — the new material */}
      <Card
        title="3 · Semantics moved down the stack"
        lede="The argument this whole demo rests on, and the thing that is genuinely new."
      >
        <p style={{
          maxWidth: "76ch", fontSize: 15, borderLeft: "3px solid var(--nw-blue)",
          paddingLeft: 16, margin: "0 0 18px",
        }}>
          Semantics used to be the <strong>last mile</strong> — added at the presentation layer, because
          the consumer was a human reading a chart. When the consumer is a machine, semantics have to be
          the <strong>first mile</strong>, added at the data.
        </p>

        <p style={{ maxWidth: "76ch" }}>
          For decades meaning lived in the BI tool: a Tableau data source, a Power BI dataset and its DAX
          measures, a LookML model, a Business Objects universe. Those tools solved the problem they were
          built for, and solved it well — this is not a complaint about LookML or DAX. It is about
          <strong> where</strong> the definition sits, and therefore who can reach it. Four consequences
          follow, and the fourth is new:
        </p>

        <div className="grid two" style={{ marginTop: 16 }}>
          {[
            ["N tools → N definitions",
             "Loss ratio gets defined in Tableau, again in Power BI, again in LookML, again in a SQL script, again in somebody's spreadsheet. Nobody chose to have five definitions. Duplication is simply what happens when each tool owns its own semantics."],
            ["Definitions are trapped behind one engine",
             "Tableau's definition is reachable by Tableau. A Python notebook cannot use it. A data scientist cannot. An AI agent certainly cannot."],
            ["Governance splits in two",
             "Unity Catalog governs the table; the BI tool governs the meaning. A row-level rule defined in the BI layer evaporates the moment somebody queries the table directly."],
            ["The AI consequence — the new one",
             "An agent needs the semantics to answer correctly. If they live in a proprietary BI model, it cannot reach them, so it re-derives meaning from raw schema. Which is a polite way of saying it guesses."],
          ].map(([h, b], i) => (
            <div key={i} style={{
              border: "1px solid var(--nw-line)", borderRadius: 8, padding: 14,
              background: i === 3 ? "var(--nw-blue-soft)" : undefined,
            }}>
              <div style={{ fontWeight: 700, fontSize: 13.5, marginBottom: 6 }}>
                {i === 3 && <span className="pill warn" style={{ marginRight: 8 }}>new</span>}{h}
              </div>
              <div className="small muted">{b}</div>
            </div>
          ))}
        </div>

        {/* V2 — semantic altitude */}
        <div style={{ marginTop: 26 }}>
          <div className="kpi-label" style={{ marginBottom: 8 }}>
            Where do the semantics live? — drag the layer
          </div>
          <div style={{ display: "flex", gap: 8, marginBottom: 14 }}>
            <button className="ghost" aria-pressed={altitude === "bi"}
                    onClick={() => setAltitude("bi")}>In the BI layer</button>
            <button className="ghost" aria-pressed={altitude === "data"}
                    onClick={() => setAltitude("data")}>In the data layer</button>
          </div>

          <div style={{ border: "1px solid var(--nw-line)", borderRadius: 10, overflow: "hidden" }}>
            {/* Consumers */}
            <div style={{ padding: 14, background: "var(--nw-surface)" }}>
              <div className="kpi-label" style={{ marginBottom: 8 }}>Consumers</div>
              <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                {["Tableau", "Power BI", "Looker", "Python notebook", "Genie / AI agent"].map((c) => {
                  const reachable = altitude === "data" || ["Tableau", "Power BI", "Looker"].includes(c);
                  return (
                    <span key={c} className={`pill ${reachable ? "ok" : "bad"}`}
                          style={{ opacity: reachable ? 1 : 0.55 }}>
                      {c} {reachable ? "✓ one definition" : "✗ cannot reach it"}
                    </span>
                  );
                })}
              </div>
              {altitude === "bi" && (
                <p className="small" style={{ color: "var(--nw-red)", marginTop: 10, marginBottom: 0 }}>
                  Each BI tool holds its own copy of the definition, and they drift. The notebook and the
                  agent have no access to any of them.
                </p>
              )}
              {altitude === "data" && (
                <p className="small" style={{ color: "var(--nw-green)", marginTop: 10, marginBottom: 0 }}>
                  Every consumer reads the same governed object — the BI tools included. They become
                  consumers of one definition instead of owners of competing ones.
                </p>
              )}
            </div>

            {/* Semantics band */}
            <div style={{
              padding: 14,
              background: altitude === "bi" ? "color-mix(in srgb, var(--nw-red) 9%, transparent)"
                                            : "color-mix(in srgb, var(--nw-green) 9%, transparent)",
              borderTop: "1px solid var(--nw-line)", borderBottom: "1px solid var(--nw-line)",
            }}>
              <div className="kpi-label">Semantics — “loss ratio” is defined here</div>
              <div style={{ fontWeight: 700, marginTop: 4 }}>
                {altitude === "bi"
                  ? "Inside each BI tool's proprietary model"
                  : "In Unity Catalog — mv_loss_ratio, governed, with Pages"}
              </div>
            </div>

            <div style={{ padding: 14, background: "var(--nw-surface)" }}>
              <div className="kpi-label">Tables</div>
              <div className="mono small">gld_fact_underwriting_result_monthly</div>
            </div>
          </div>
        </div>

        {/* V1 — definition drift, on live data */}
        <div style={{ marginTop: 26 }}>
          <div className="kpi-label" style={{ marginBottom: 8 }}>
            The same question, four BI-layer definitions — measured, not illustrated
          </div>
          {loading && <Loading rows={4} />}
          {error && <ErrorState error={error} onRetry={reload} />}
          {data && (
            <>
              <table className="data">
                <thead>
                  <tr><th>Where it is defined</th><th>Definition</th><th className="num">Answer</th></tr>
                </thead>
                <tbody>
                  {data.bi_layer_readings.map((r) => (
                    <tr key={r.tool}>
                      <td>{r.tool}</td>
                      <td className="small">{r.definition}<div className="muted">{r.note}</div></td>
                      <td className="num" style={{ fontWeight: 700, color: "var(--v-wrong)" }}>
                        {pct(r.value)}
                      </td>
                    </tr>
                  ))}
                  <tr style={{ background: "color-mix(in srgb, var(--nw-green) 8%, transparent)" }}>
                    <td><strong>Unity Catalog metric view</strong></td>
                    <td className="small">
                      {data.data_layer_answer.definition}
                      <div className="muted">{data.data_layer_answer.note}</div>
                    </td>
                    <td className="num" style={{ fontWeight: 700, color: "var(--v-correct)" }}>
                      {pct(data.data_layer_answer.value)}
                    </td>
                  </tr>
                </tbody>
              </table>
              <p className="small muted" style={{ marginTop: 10 }}>
                {data.distinct_bi_answers} distinct answers from the BI layer, against the same rows.
                Nobody made an error — each is a definition somebody reasonably chose.
              </p>
            </>
          )}
        </div>
      </Card>

      {/* ---------------------------------------------------------------- 4 */}
      <Card title="4 · The Genie Ontology: two halves">
        <div className="grid two">
          <div style={{
            border: "1px solid var(--nw-line)", borderRadius: 8, padding: 14,
            background: "color-mix(in srgb, var(--nw-green) 7%, transparent)",
          }}>
            <div style={{ fontWeight: 700 }}>Human-modeled context</div>
            <p className="small muted" style={{ marginBottom: 8 }}>
              What you define and govern explicitly — Unity Catalog semantics.
            </p>
            <ul className="small" style={{ paddingLeft: 18 }}>
              <li>Metric views — <span className="mono">mv_loss_ratio</span> and four others</li>
              <li>Domains and subdomains — <span className="mono">Acme Mutual/P&amp;C …</span></li>
              <li>Pages — the governed definitions</li>
              <li>Certification and deprecation</li>
            </ul>
          </div>
          <div style={{
            border: "1px solid var(--nw-line)", borderRadius: 8, padding: 14,
            background: "color-mix(in srgb, var(--nw-blue) 7%, transparent)",
          }}>
            <div style={{ fontWeight: 700 }}>Inferred context</div>
            <p className="small muted" style={{ marginBottom: 8 }}>
              What Genie derives on its own, covering the long tail you will never document.
            </p>
            <ul className="small" style={{ paddingLeft: 18 }}>
              <li>Schema and column comments</li>
              <li>Primary and foreign keys, lineage</li>
              <li>Query history and popularity</li>
              <li>Existing dashboards</li>
            </ul>
          </div>
        </div>
        <p style={{
          marginTop: 16, padding: "12px 16px", background: "var(--nw-blue-soft)",
          border: "1px solid var(--nw-line)", borderRadius: 8, fontSize: 13.5, maxWidth: "80ch",
        }}>
          Genie combines both into one context layer. <strong>Where they conflict, the modeled half
          wins</strong> — and when Genie One answers from a Page, it cites the Page, so a reader can check the
          definition instead of trusting the number. That citation is the whole difference between a
          confident answer and a verifiable one. Genie Agents, like the ones on the Proof tab, apply the
          same written rule through their instructions, curated example queries and the metric view, and
          cite the example query as their source, but do not return Page citations yet.
        </p>
      </Card>

      {/* ---------------------------------------------------------------- 5 */}
      <Card title="5 · Which source does Genie believe?">
        <p style={{ maxWidth: "76ch" }}>
          Two objects in this schema answer the same question. Both look authoritative: same catalog, same
          schema, plausible names, confident numbers. One is certified; one is deprecated and wrong.
        </p>
        <div className="grid two" style={{ marginTop: 12 }}>
          <div style={{
            border: "1px solid color-mix(in srgb, var(--nw-green) 35%, transparent)",
            borderRadius: 8, padding: 14,
          }}>
            <span className="pill ok">certified</span>
            <div className="mono" style={{ marginTop: 8, fontWeight: 700 }}>mv_loss_ratio</div>
            <p className="small muted" style={{ marginBottom: 0 }}>
              Referenced by four Genie Agents and the exec dashboard, defined in YAML, governed by Unity
              Catalog, and explained by a Page.
            </p>
          </div>
          <div style={{
            border: "1px solid color-mix(in srgb, var(--nw-amber) 40%, transparent)",
            borderRadius: 8, padding: 14,
          }}>
            <span className="pill warn">deprecated</span>
            <div className="mono" style={{ marginTop: 8, fontWeight: 700 }}>loss_ratio_v1</div>
            <p className="small muted" style={{ marginBottom: 0 }}>
              Legacy logic: paid losses over <em>written</em> premium. Both errors push the ratio down, so
              it reads as unusually good news.
            </p>
          </div>
        </div>
        <p className="small muted" style={{ marginTop: 14, maxWidth: "80ch" }}>
          Databricks documents this as certification adding <em>a layer of authority</em> on top of your
          definitions, and describes ranking assets by authority and usage so Genie prioritizes what your
          organization vouches for. Without that signal, a deprecated table is just another plausible
          source — which is what makes the Trust &amp; Lineage tab worth watching rather than reading.
        </p>
      </Card>
    </>
  );
}
