/** Loss Ratio Roulette — the cold open.
 *
 * Six independent choices, one book of business, six defensible answers. The toggles are wired to the
 * governed measures that implement each basis, so a combination the ontology does not define cannot be
 * selected — the screen can only show answers the semantic layer actually stands behind.
 *
 * The argument this surface has to land in about twenty seconds: nobody here is lying, nobody has bad
 * data, and the spread is still four-and-a-half times. That is what an ontology is for.
 */
import { useMemo, useState } from "react";
import { RoulettePayload, money, num, pct, useApi } from "../api";
import { CacheBadge, Card, ErrorState, Loading, ScopeNote, Sql } from "./Common";

export default function Roulette() {
  const { data, loading, error, reload } = useApi<RoulettePayload>("/api/roulette");
  // Every axis starts on its default option, so there is ALWAYS exactly one blue selection per axis
  // and the headline number is never unexplained. Selection is radio-style (one per axis), not a
  // toggle you can turn fully off.
  const defaults = useMemo<Record<string, string>>(() => {
    if (!data) return {};
    const d: Record<string, string> = {};
    for (const ax of data.axes) d[ax.axis] = ax.options[0].key; // first option = the default basis
    return d;
  }, [data]);
  const [sel, setSel] = useState<Record<string, string>>({});
  const choice = { ...defaults, ...sel }; // defaults filled in until the user overrides an axis

  // Resolve the current combination to the governed measure that implements it. The numerator axis is
  // the primary driver; a non-default modifier axis (net, calendar, ex-cat, capped, +ALAE) switches to
  // its specialized measure. "Most specific selected measure wins."
  const resolved = useMemo(() => {
    if (!data) return null;
    let measure = "incurred_lr";
    for (const ax of data.axes) {
      const opt = ax.options.find((o) => o.key === choice[ax.axis]);
      if (opt?.measure) measure = opt.measure;
    }
    // A plain-language readout of exactly what's selected, across all axes.
    const reading = data.axes.map((ax) => {
      const opt = ax.options.find((o) => o.key === choice[ax.axis]);
      return opt?.label ?? "";
    }).filter(Boolean).join(" · ");
    return { measure, reading, value: data.values?.[measure] ?? null };
  }, [data, choice]);

  if (loading) return <Card title="Loss Ratio Roulette"><Loading rows={5} /></Card>;
  if (error) return <Card title="Loss Ratio Roulette"><ErrorState error={error} onRetry={reload} /></Card>;
  if (!data) return <Card title="Loss Ratio Roulette"><ErrorState error="No data." onRetry={reload} /></Card>;

  const lo = num(data.spread?.low), hi = num(data.spread?.high);
  const isDefault = resolved?.measure === data.governed_default;

  return (
    <>
      <Card
        title="Same question. Six answers. Nobody is lying."
        lede={`Same rows, same book (${data.sub_lob}, ${data.year}). Flip the switches: one question, ${data.distinct_answers} defensible answers.`}
        right={<CacheBadge data={data} />}
      >
        <div className="grid three" style={{ marginBottom: 14 }}>
          <div>
            <div className="kpi-label">This reading</div>
            <div className="kpi" style={{ color: isDefault ? "var(--v-correct)" : "var(--nw-blue)" }}>
              {pct(resolved?.value)}
            </div>
            <div className="small muted mono">MEASURE({resolved?.measure})</div>
            {isDefault && <span className="pill ok" style={{ marginTop: 6 }}>the governed default for this line</span>}
          </div>
          <div>
            <div className="kpi-label">Spread across all bases</div>
            <div className="kpi sm">{pct(data.spread?.low)} – {pct(data.spread?.high)}</div>
            <div className="small muted">
              {lo && hi ? `${(hi / lo).toFixed(1)}× between the lowest and highest` : ""}
            </div>
          </div>
          <div>
            <div className="kpi-label">Earned premium</div>
            <div className="kpi sm">{money(data.earned_premium)}</div>
            <div className="small muted">the denominator, held constant throughout</div>
          </div>
        </div>

        {/* Explicit, plain-language readout so it's never a mystery what produced the number above. */}
        <div style={{
          marginBottom: 16, padding: "10px 14px", borderRadius: 8,
          background: "var(--nw-blue-soft)", border: "1px solid var(--nw-line)",
          display: "flex", gap: 8, alignItems: "baseline", flexWrap: "wrap",
        }}>
          <span className="kpi-label">You're viewing</span>
          <strong style={{ fontSize: 14.5 }}>{resolved?.reading}</strong>
        </div>

        <div className="grid three">
          {data.axes.map((ax) => (
            <div key={ax.axis}>
              <div className="kpi-label" style={{ marginBottom: 6 }}>{ax.label}</div>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                {ax.options.map((o) => {
                  const on = choice[ax.axis] === o.key;
                  return (
                    <button
                      key={o.key}
                      className="ghost"
                      aria-pressed={on}
                      // Radio-style: pick this option for the axis (can't turn the axis fully off).
                      onClick={() => setSel((s) => ({ ...s, [ax.axis]: o.key }))}
                      title={o.measure ? `MEASURE(${o.measure})` : "the default for this axis"}
                    >
                      {o.label}
                    </button>
                  );
                })}
              </div>
            </div>
          ))}
        </div>

        <p style={{
          marginTop: 20, padding: "12px 16px", background: "var(--nw-blue-soft)",
          border: "1px solid var(--nw-line)", borderRadius: 8, fontSize: 13.5, maxWidth: "80ch",
        }}>
          <strong>This is the problem the Genie Ontology solves.</strong> Six defensible definitions
          existed before anyone wrote a line of SQL. Ask an AI agent “what was our loss ratio?” against
          raw tables and it will pick one — confidently, without telling you which, and without any way
          for you to check. The fix is not a better model. It is writing down which definition is
          authoritative, in a place both people and the model can read.
        </p>

        <Sql sql={data.sql} label="One query, every basis" />
        <ScopeNote>
          Synthetic, illustrative data. Reserve-based figures carry no actuarial opinion.
        </ScopeNote>
      </Card>

      <Card title="All bases side by side">
        <table className="data">
          <thead>
            <tr><th>Governed measure</th><th className="num">Answer</th><th>What it means</th></tr>
          </thead>
          <tbody>
            {Object.entries(data.values).map(([m, v]) => (
              <tr key={m}>
                <td className="mono">{m}</td>
                <td className="num" style={{
                  fontWeight: 700,
                  color: m === data.governed_default ? "var(--v-correct)" : undefined,
                }}>{pct(v)}</td>
                <td className="small muted">
                  {m === data.governed_default
                    ? "The authoritative basis for this line, per the Loss Ratio Page."
                    : m === "paid_lr" ? "Cash out the door only. Structurally too low while a period is immature."
                    : m === "incurred_lr" ? "Paid plus case reserves. Excludes IBNR."
                    : m === "ultimate_lr" ? "Case-incurred developed to ultimate. An estimate, not a fact."
                    : m === "net_lr" ? "Net of reinsurance — what the company retains."
                    : m === "ex_cat_lr" ? "Excludes designated catastrophe events."
                    : m === "loss_and_lae_ratio" ? "Includes allocated loss adjustment expense."
                    : m === "calendar_year_lr" ? "Everything booked this period, including prior-year development."
                    : m === "capped_lr" ? "Each claim capped at the line's large-loss threshold."
                    : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
