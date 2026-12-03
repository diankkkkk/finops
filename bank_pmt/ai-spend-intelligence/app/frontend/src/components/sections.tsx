import { useMemo, useState } from "react"
import {
  ResponsiveContainer, ComposedChart, BarChart, Bar, Line, XAxis, YAxis,
  CartesianGrid, Tooltip, Area, AreaChart,
} from "recharts"
import type { Dashboard } from "../lib/types"
import type { EmailRequest as EmailReq } from "./EmailModal"
import { fmtK, pct, compactInt } from "../lib/format"

// Chart chrome reads from CSS variables so charts follow the light/dark theme.
// SVG accepts var() in stroke/fill; data-series colors come from the backend and stay fixed.
const GRID = "var(--chart-grid)"
const AXIS = "var(--chart-axis)"
const TICK = "var(--chart-tick)"

function H({ html, ...rest }: { html: string; className?: string; style?: React.CSSProperties }) {
  return <span {...rest} dangerouslySetInnerHTML={{ __html: html }} />
}
function Hd({ html, className, style }: { html: string; className?: string; style?: React.CSSProperties }) {
  return <div className={className} style={style} dangerouslySetInnerHTML={{ __html: html }} />
}
function stripHtml(s: string): string {
  return s.replace(/<[^>]+>/g, "").replace(/&amp;/g, "&").replace(/&nbsp;/g, " ").replace(/\s+/g, " ").trim()
}

function MoneyTip({ active, payload, label, unit }: any) {
  if (!active || !payload?.length) return null
  const fmt = unit === "M" ? (v: number) => `$${v}M` : (v: number) => fmtK(v)
  return (
    <div style={{ background: "var(--tooltip-bg)", color: "var(--tooltip-ink)", fontSize: 12, padding: "8px 11px", borderRadius: 7, lineHeight: 1.5 }}>
      <b>{label}</b>
      {payload.filter((p: any) => p.value != null && p.value !== 0).reverse().map((p: any) => (
        <div key={p.dataKey} style={{ color: p.color }}>{p.name}: {fmt(p.value)}</div>
      ))}
    </div>
  )
}

/* ============================ EXECUTIVE SUMMARY ============================ */
export function ExecSection({ kpis, insights, onJump, onAsk, kpiOrder, kpiHot, personaName, personaRole }: {
  kpis: Dashboard["kpis"]; insights: Dashboard["exec"]["insights"]; onJump: (id: string) => void
  onAsk: (q: string) => void; kpiOrder: number[]; kpiHot: number[]; personaName: string; personaRole: string
}) {
  const order = kpiOrder && kpiOrder.length === kpis.length ? kpiOrder : kpis.map((_, i) => i)
  return (
    <>
      <div className="kpis">
        {order.map((oi, pos) => {
          const k = kpis[oi]
          if (!k) return null
          const hot = kpiHot?.includes(oi)
          return (
            <div className={`kpi${hot ? " hot" : ""}`} key={oi} style={{ animationDelay: `${pos * 38}ms` }}>
              <Hd className="t" html={k.t} />
              <div className={`v ${k.vc}`}>{k.v}</div>
              <div className="d"><span className={k.dir}>{k.d.split(" ")[0]}</span>{k.d.includes(" ") ? k.d.slice(k.d.indexOf(" ")) : ""}</div>
            </div>
          )
        })}
      </div>
      <section className="sec" id="sec-exec">
        <div className="eyebrow">Key insights · {personaRole}</div>
        <h2>What matters most right now</h2>
        <p className="sub">Click any insight to drill in with Genie, or jump to the section that owns the decision.</p>
        <div className="insights">
          {insights.map((it, i) => (
            <div className={`${it.cls} clickable`} key={i} onClick={() => onAsk(stripHtml(it.html))} role="button" tabIndex={0}
              onKeyDown={(e) => { if (e.key === "Enter") onAsk(stripHtml(it.html)) }}>
              <div className="bulb">{it.bulb}</div>
              <Hd className="tx" html={it.html} />
              <div className="act" onClick={(e) => e.stopPropagation()}>
                <button className="gbtn ghost sm" onClick={() => onAsk(stripHtml(it.html))}>Ask Genie</button>
                <button className="gbtn sm" onClick={() => onJump(it.jump)}>{it.act}</button>
              </div>
            </div>
          ))}
        </div>
      </section>
    </>
  )
}

/* ============================== AI AS % OF OPEX =========================== */
export function OpexSection({ opex, onJump }: { opex: Dashboard["opex"]; onJump: (id: string) => void }) {
  const data = opex.months.map((m, i) => {
    const row: Record<string, number | string> = { month: m, budget: opex.budget.values[i] }
    opex.stacks.forEach((s) => { row[s.name] = s.values[i] })
    return row
  })
  const pctData = opex.months.map((m, i) => ({ month: m, v: +opex.ai_pct_opex[i].toFixed(3) }))
  const legend = opex.stacks.slice().reverse()
  return (
    <section className="sec" id="sec-opex">
      <div className="eyebrow">See it · the new expense line</div>
      <h2>AI as % of Opex</h2>
      <p className="sub">AI Platform has stopped being a rounding error inside Technology and now stands on its own as an expense line. Two views of the same fact: its absolute size against every other opex category, and its share of total opex over time.</p>
      <div className="chart-flex">
        <div className="card" style={{ flex: "2 1 560px", minWidth: 0 }}>
          <div className="chart-title">Group Opex by Category — AI Platform Highlighted</div>
          <ResponsiveContainer width="100%" height={320}>
            <ComposedChart data={data} margin={{ top: 10, right: 16, left: 4, bottom: 4 }}>
              <CartesianGrid vertical={false} stroke={GRID} />
              <XAxis dataKey="month" tick={{ fontSize: 11, fill: TICK }} axisLine={{ stroke: GRID }} tickLine={false} />
              <YAxis tickFormatter={(v) => `$${v}M`} tick={{ fontSize: 11, fill: AXIS }} axisLine={false} tickLine={false} width={48} />
              <Tooltip content={<MoneyTip unit="M" />} cursor={{ fill: "var(--chart-cursor)" }} />
              {opex.stacks.map((s) => (
                <Bar key={s.name} dataKey={s.name} stackId="o" fill={s.color} maxBarSize={46}
                  radius={s.name === "Other" ? [3, 3, 0, 0] : undefined} />
              ))}
              <Line type="monotone" dataKey="budget" name={opex.budget.name} stroke={opex.budget.color} strokeWidth={2.4} dot={{ r: 3, fill: "#fff", stroke: opex.budget.color, strokeWidth: 2 }} />
            </ComposedChart>
          </ResponsiveContainer>
          <div className="axis-title">Month</div>
          <div className="hlegend">
            {legend.map((s) => (
              <div className={`li${s.hot ? " hot" : ""}`} key={s.name}>
                <span className="sw" style={{ background: s.color }} />{s.name}
                {s.hot && <span className="pill new" style={{ marginLeft: 6 }}>NEW</span>}
              </div>
            ))}
            <div className="li"><span className="sw line" />{opex.budget.name}</div>
          </div>
        </div>
        <div className="card" style={{ flex: "1 1 320px", minWidth: 0 }}>
          <div className="chart-title">AI Platform as % of Total Opex</div>
          <ResponsiveContainer width="100%" height={200}>
            <AreaChart data={pctData} margin={{ top: 14, right: 16, left: 4, bottom: 4 }}>
              <defs>
                <linearGradient id="aiPct" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="#ee9b00" stopOpacity={0.28} />
                  <stop offset="100%" stopColor="#ee9b00" stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <CartesianGrid vertical={false} stroke={GRID} />
              <XAxis dataKey="month" tick={{ fontSize: 11, fill: TICK }} axisLine={{ stroke: GRID }} tickLine={false} />
              <YAxis tickFormatter={(v) => `${v.toFixed(1)}%`} tick={{ fontSize: 11, fill: AXIS }} axisLine={false} tickLine={false} width={46} domain={[0, "auto"]} />
              <Tooltip formatter={(v: number) => [`${v.toFixed(2)}%`, "AI as % of opex"]}
                contentStyle={{ fontSize: 12, borderRadius: 8, background: "var(--tooltip-bg)", border: "none", color: "var(--tooltip-ink)" }}
                labelStyle={{ color: "var(--tooltip-ink)" }} itemStyle={{ color: "var(--tooltip-ink)" }} />
              <Area type="monotone" dataKey="v" stroke="#ee9b00" strokeWidth={2.6} fill="url(#aiPct)" dot={{ r: 3, fill: "#fff", stroke: "#ee9b00", strokeWidth: 2 }} />
            </AreaChart>
          </ResponsiveContainer>
          <div className="capgrid three" style={{ marginTop: 14 }}>
            {opex.stats.map((s) => (
              <div className="capstat" key={s.k}>
                <div className="k">{s.k}</div>
                <div className={`n${s.bad ? " bad" : ""}${s.good ? " good" : ""}`}>{s.n}</div>
                <div className="sub">{s.sub}</div>
              </div>
            ))}
          </div>
        </div>
      </div>
      <div className="hookbar">
        <Hd className="tx" html={opex.hook} />
        <button className="gbtn" onClick={() => onJump("sec-mix")}>See what it is being spent on →</button>
      </div>
    </section>
  )
}

/* ========================= MODEL PROVIDERS / COCKPIT ===================== */
const PROVIDER_COLOR: Record<string, string> = { Anthropic: "#2e7d32", OpenAI: "#1b7f79", Google: "#5b7794", "Open-weight": "#81c784", "Fine-tuned": "#a5d6a7" }
export function ProvidersSection({ providers, activeProvider }: { providers: Dashboard["providers"]; activeProvider?: string | null }) {
  const [mode, setMode] = useState<"provider" | "surface">("provider")
  const tax = providers.tax

  const { data, keys } = useMemo(() => {
    const keys: { name: string; color: string }[] = []
    const data = tax.map((r) => ({ short: r.short, name: r.name, budget: r.budget } as Record<string, number | string>))
    if (mode === "provider") {
      if (activeProvider) {
        keys.push({ name: activeProvider, color: PROVIDER_COLOR[activeProvider] || "#2e7d32" })
        tax.forEach((r, i) => { (data[i] as Record<string, number>)[activeProvider] = +r.spend.toFixed(1) })
      } else {
        const bottomUp = [...providers.nonfrontier].reverse().concat([...providers.frontier].reverse())
        bottomUp.forEach((p) => {
          keys.push({ name: p.name, color: p.color })
          const isFrontier = providers.frontier.some((f) => f.name === p.name)
          tax.forEach((r, i) => {
            const b = isFrontier ? r.spend * r.frontier / 100 : r.spend * (100 - r.frontier) / 100
            ;(data[i] as Record<string, number>)[p.name] = +(b * p.share).toFixed(1)
          })
        })
      }
    } else {
      ;[...providers.surfaces].reverse().forEach((s) => {
        keys.push({ name: s.name, color: s.color })
        tax.forEach((r, i) => { (data[i] as Record<string, number>)[s.name] = +(r.spend * s.share).toFixed(1) })
      })
    }
    return { data, keys }
  }, [mode, tax, providers, activeProvider])

  return (
    <section className="sec" id="sec-mix">
      <div className="eyebrow">See it</div>
      <h2>AI Spend &amp; Budget Cockpit</h2>
      <p className="sub">AI spend vs. budget for {tax.length} LOBs and cost centres, as booked — flip the breakdown between model provider and platform surface. Same spend, two slicings: the bars do not change, the composition does.</p>
      <div className="card">
        <div className="lens" role="group" aria-label="Spend breakdown">
          <button className={mode === "provider" ? "on" : ""} onClick={() => setMode("provider")}>By model provider</button>
          <button className={mode === "surface" ? "on" : ""} onClick={() => setMode("surface")}>By platform surface</button>
        </div>
        <div className="chart-title">
          AI Spend vs. Budget by LOB / Cost Centre — {mode === "provider" ? (activeProvider ? activeProvider + " only" : "by Model Provider") : "by Platform Surface"}
        </div>
        {(
          <div className="chart-flex">
            <div className="plot">
              <ResponsiveContainer width="100%" height={360}>
                <ComposedChart data={data} margin={{ top: 10, right: 14, left: 4, bottom: 40 }}>
                  <CartesianGrid vertical={false} stroke={GRID} />
                  <XAxis dataKey="short" tick={{ fontSize: 10.5, fill: TICK }} angle={-32} textAnchor="end" interval={0} height={60} axisLine={{ stroke: GRID }} tickLine={false} />
                  <YAxis tickFormatter={(v) => `$${v}K`} tick={{ fontSize: 11, fill: AXIS }} axisLine={false} tickLine={false} width={52} />
                  <Tooltip content={<MoneyTip unit="K" />} cursor={{ fill: "var(--chart-cursor)" }} />
                  {keys.map((k) => <Bar key={k.name} dataKey={k.name} stackId="s" fill={k.color} maxBarSize={46} />)}
                  <Line type="monotone" dataKey="budget" name="AI Budget" stroke="#1b4332" strokeWidth={2.2} dot={{ r: 3, fill: "#fff", stroke: "#1b4332", strokeWidth: 2 }} />
                </ComposedChart>
              </ResponsiveContainer>
              <div className="axis-title">Line of business / cost centre &nbsp;·&nbsp; <span style={{ color: "var(--faint)" }}>first {providers.lob_count} are LOBs, rest are cost centres</span></div>
            </div>
            <div className="vlegend">
              {mode === "provider" ? (activeProvider ? (
                <>
                  <div className="li"><span className="sw" style={{ background: PROVIDER_COLOR[activeProvider] || "#2e7d32" }} />{activeProvider} (filtered)</div>
                  <div className="fnote">Filtered to a single provider — bars show that provider's slice of each entity's spend.</div>
                  <div className="li"><span className="sw line" />AI Budget</div>
                </>
              ) : (
                <>
                  {providers.frontier.map((p) => (
                    <div className="li" key={p.name}><span className="sw" style={{ background: p.color }} />{p.short} — {pct(p.share * 100, 0)}</div>
                  ))}
                  <div className="fnote" style={{ margin: "2px 0 4px" }}>Frontier subtotal {Math.round(providers.frontier_pct)}% of spend</div>
                  {providers.nonfrontier.map((p) => (
                    <div className="li" key={p.name}><span className="sw" style={{ background: p.color }} />{p.short}</div>
                  ))}
                  <div className="li"><span className="sw line" />AI Budget</div>
                </>
              )) : (
                <>
                  {providers.surfaces.map((s) => (
                    <div className="li" key={s.name}><span className="sw" style={{ background: s.color }} />{s.name} — {pct(s.share * 100, 0)}</div>
                  ))}
                  <div className="li"><span className="sw line" />AI Budget</div>
                </>
              )}
            </div>
          </div>
        )}
        <div className="method">{mode === "provider" ? providers.method_provider : providers.method_surface}</div>
      </div>

      {(providers.roster.length > 0 || providers.telemetry.requests_3d) && (
        <div className="card" style={{ marginTop: 14 }}>
          <div className="chart-title" style={{ textAlign: "left" }}>Gateway telemetry</div>
          <div className="capgrid three" style={{ marginBottom: 12 }}>
            <div className="capstat"><div className="k">Requests (last {providers.telemetry.days ?? 3}d)</div><div className="n">{providers.telemetry.requests_3d ? compactInt(providers.telemetry.requests_3d) : "—"}</div><div className="sub">system.serving.endpoint_usage</div></div>
            <div className="capstat"><div className="k">Active endpoints</div><div className="n">{providers.telemetry.endpoints ?? "—"}</div><div className="sub">distinct served entities</div></div>
            <div className="capstat"><div className="k">External providers</div><div className="n good">{providers.live.provider ? providers.frontier.length + providers.nonfrontier.length : "—"}</div><div className="sub">from system.ai_gateway.external_model_spend</div></div>
          </div>
          {providers.roster.length > 0 && (
            <>
              <div className="method" style={{ marginTop: 0, marginBottom: 6 }}>Models seen on the gateway (by call volume):</div>
              <div className="rosterwrap">
                {providers.roster.map((r) => (
                  <span className="rchip" key={r.model}><b>{r.model}</b><span className="cnt">{r.calls}</span></span>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </section>
  )
}

/* ================================= GENIE ================================= */
export function GenieSection({ genie, onAsk }: { genie: Dashboard["genie"]; onAsk: (q: string) => void }) {
  return (
    <section className="sec" id="sec-genie">
      <div className="eyebrow">Understand it</div>
      <h2>Genie on the Cockpit</h2>
      <p className="sub">Genie sits on top of the cockpit — ask the anchor questions in plain language and it queries the governed tables on demand.</p>
      <div className="chips">
        {genie.questions.map((q) => (
          <button className="chip" key={q} onClick={() => onAsk(q)}>{q}</button>
        ))}
      </div>
    </section>
  )
}

/* ============================ SPEND CONTROLS ============================= */
function Badge({ status }: { status: string }) {
  const map: Record<string, { t: string; c: string; bg: string }> = {
    critical: { t: "OVER", c: "#c1121f", bg: "#fdecea" },
    warning: { t: "AT RISK", c: "#a35c00", bg: "#fdf1dc" },
    good: { t: "ON TRACK", c: "#1e7a46", bg: "#e8f5ee" },
  }
  const m = map[status] || map.good
  return <span className="badge" style={{ color: m.c, background: m.bg }}>{m.t}</span>
}
export function ControlSection({ control, onEmail }: {
  control: Dashboard["control"]; onEmail: (req: EmailReq) => void
}) {
  const [showAll, setShowAll] = useState(false)
  const rows = showAll ? control.rows : control.rows.slice(0, 6)
  return (
    <section className="sec" id="sec-control">
      <div className="eyebrow">Control it</div>
      <h2>Enforce Internal Spend Controls</h2>
      <p className="sub">Two jobs: manage the budgets already set, and catch the spend nobody put a budget on. Budgets attach at any level — group, LOB, cost centre, or project — so each control shows at its own scope.</p>
      <div className="capgrid three" style={{ marginBottom: 14 }}>
        {control.stats.map((s) => (
          <div className="capstat" key={s.k}>
            <div className="k">{s.k}</div>
            <div className={`n${s.bad ? " bad" : ""}${s.good ? " good" : ""}`}>{s.n}</div>
            <div className="sub">{s.sub}</div>
          </div>
        ))}
      </div>
      <div className="card">
        <div className="chart-title" style={{ textAlign: "left" }}>Budget Performance — {control.rows.length} LOBs and cost centres, sorted by utilization</div>
        <div style={{ marginTop: 6 }}>
          {rows.map((b) => {
            const color = b.status === "critical" ? "var(--red-d)" : b.status === "warning" ? "var(--orange)" : "#4caf50"
            return (
              <div className="utilrow" key={b.name}>
                <div className="nm">{b.name}<span className={`chipScope ${b.kind}`}>{b.kind === "lob" ? "LOB" : "COST CENTRE"}</span> <Badge status={b.status} /></div>
                <div className="utiltrack">
                  <div className="utilfill" style={{ width: `${Math.min(b.util / 120 * 100, 100).toFixed(1)}%`, background: color }} />
                  <div className="utilmark" style={{ left: "83.3%" }} />
                </div>
                <div className="amt"><b>{fmtK(b.spend)}</b> of {fmtK(b.budget)} · <b style={{ color }}>{Math.round(b.util)}%</b></div>
                <div className="act">
                  {b.status === "critical" || b.status === "warning"
                    ? <button className="gbtn sm" onClick={() => onEmail({
                        action: "Nudge owner", title: `Nudge ${b.owner || "owner"} — ${b.name}`,
                        context: `${b.name} (${b.kind === "lob" ? "line of business" : "cost centre"}) AI spend is ${fmtK(b.spend)}/mo against a ${fmtK(b.budget)} budget (${Math.round(b.util)}% utilization, status: ${b.status}). Budget owner: ${b.owner || "unknown"}${b.owner_title ? ", " + b.owner_title : ""}.`,
                      })}>Nudge owner</button>
                    : <span style={{ fontSize: 12, color: "var(--faint)" }}>On track</span>}
                </div>
              </div>
            )
          })}
        </div>
        {control.rows.length > 6 && (
          <button className="seemore" onClick={() => setShowAll((s) => !s)}>
            {showAll ? "Show fewer" : `Show all ${control.rows.length}`}
          </button>
        )}
        <div className="method">Bar scale runs to 120% of budget; the gray tick marks 100%. "Nudge owner" drafts a Claude email to the budget owner — a flag for human review, never an automatic change.</div>
      </div>
    </section>
  )
}

/* ============================== REALLOCATION ============================= */
export function ReallocSection({ realloc }: { realloc: Dashboard["realloc"] }) {
  const data = realloc.lob_net.map((n, li) => {
    const row: Record<string, number | string> = { short: n.short, name: n.name, direct: n.direct }
    realloc.rows.forEach((cc) => { row[cc.cc] = cc.amounts[li] })
    return row
  })
  return (
    <section className="sec" id="sec-realloc">
      <div className="eyebrow">Charge it back</div>
      <h2>Reallocating cost centre AI spend to LOBs</h2>
      <p className="sub"><b>{fmtK(realloc.cc_total)}/month ({realloc.cc_pct}% of group AI spend)</b> is booked to cost centres that do not carry revenue — Claims, Finance, Operations, Technology, HR and Others. This is the chargeback step: each cost centre's AI spend is pushed out to the lines of business on the driver Finance already uses.</p>
      <div className="card" style={{ marginBottom: 14 }}>
        <div className="chart-title">Net AI Spend per Line of Business — Direct plus Reallocated Cost-Centre Spend</div>
        <div className="chart-flex">
          <div className="plot">
            <ResponsiveContainer width="100%" height={340}>
              <BarChart data={data} margin={{ top: 10, right: 14, left: 4, bottom: 40 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="short" tick={{ fontSize: 11, fill: TICK }} angle={-20} textAnchor="end" interval={0} height={56} axisLine={{ stroke: GRID }} tickLine={false} />
                <YAxis tickFormatter={(v) => `$${v}K`} tick={{ fontSize: 11, fill: AXIS }} axisLine={false} tickLine={false} width={52} />
                <Tooltip content={<MoneyTip unit="K" />} cursor={{ fill: "var(--chart-cursor)" }} />
                <Bar dataKey="direct" name="Direct — own attributed spend" stackId="r" fill="#1b5e20" maxBarSize={70} />
                {realloc.rows.map((cc) => (
                  <Bar key={cc.cc} dataKey={cc.cc} name={`from ${cc.cc}`} stackId="r" fill={cc.color} maxBarSize={70} />
                ))}
              </BarChart>
            </ResponsiveContainer>
            <div className="axis-title">Line of business</div>
          </div>
          <div className="vlegend">
            <div className="li"><span className="sw" style={{ background: "#1b5e20" }} />Direct — own attributed spend</div>
            {realloc.rows.map((cc) => (
              <div className="li" key={cc.cc}><span className="sw" style={{ background: cc.color }} />from {cc.cc}</div>
            ))}
            <div className="fnote">Hover a bar for the full build-up. Claims allocates entirely to P&amp;C / Life Insurance.</div>
          </div>
        </div>
        <div className="method">Each bar is the LOB total after chargeback: its own directly-attributed AI spend, plus its share of every cost centre. Bars sum to group AI spend, so nothing is created or lost in the reallocation.</div>
      </div>
      <div className="tblwrap">
        <table className="tbl">
          <thead><tr><th>Cost centre</th><th className="tnum">AI spend (booked)</th><th>Allocation basis</th><th>Largest recipient</th><th className="tnum">Share to that LOB</th><th>Action</th></tr></thead>
          <tbody>
            {realloc.rows.map((cc) => (
              <tr key={cc.cc}>
                <td><b>{cc.cc}</b></td>
                <td className="tnum">{fmtK(cc.spend)}</td>
                <td className="basis">{cc.basis}</td>
                <td>{cc.top_lob}</td>
                <td className="tnum">{cc.top_share}%</td>
                <td><button className="gbtn">Post to LOBs</button></td>
              </tr>
            ))}
            <tr className="totalrow">
              <td>Total reallocated</td>
              <td className="tnum">{fmtK(realloc.cc_total)}</td>
              <td className="basis">6 cost centres → {realloc.lob_net.length} LOBs</td>
              <td>P&amp;C / Life Insurance</td>
              <td className="tnum">{realloc.total_to_pc}%</td>
              <td></td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  )
}

/* ============================== VALUE LENS ============================== */
export function ValueSection({ value }: { value: Dashboard["value"] }) {
  return (
    <section className="sec" id="sec-value">
      <div className="eyebrow">Value</div>
      <h2>AI Value Lens — Run the Bank vs. Change the Bank<span className="pill prop">Proposed</span></h2>
      <p className="sub">One cost spine, two questions. <b>Run the Bank</b> spend is an operating cost, so it is measured against <b>opex</b>. <b>Change the Bank</b> spend is an investment expected to earn its keep, so it is measured against <b>revenue</b>. Both use net LOB spend, after the reallocation above.</p>
      <div className="grid2x2">
        {value.cells.map((c, i) => (
          <div className={`vcell ${c.cls}`} key={i}>
            <div className="lane">{c.lane}</div>
            <div className="k">{c.k}</div>
            <div className="n">{c.n}</div>
            <div className="sub">{c.sub}</div>
          </div>
        ))}
      </div>
      <div className="method">Method: net AI spend per LOB (direct + reallocated, from Module 3) is split into run and change using the project/BAU tag already on the work. Run the Bank is measured against that LOB's opex — the right denominator for an operating cost; Change the Bank against its revenue — the right denominator for an investment.</div>
    </section>
  )
}

/* ========================== WORKFORCE LEVERAGE ========================== */
const WF_AI = "#ee9b00", WF_HC = "#1b7f79"
function WorkforceTip({ active, payload, label }: any) {
  if (!active || !payload?.length) return null
  const ai = payload.find((p: any) => p.dataKey === "ai")
  const hc = payload.find((p: any) => p.dataKey === "hc")
  return (
    <div style={{ background: "var(--tooltip-bg)", color: "var(--tooltip-ink)", fontSize: 12, padding: "8px 11px", borderRadius: 7, lineHeight: 1.55 }}>
      <b>{label}</b>
      {ai && <div style={{ color: WF_AI }}>AI spend: {fmtK(ai.value)}/mo</div>}
      {hc && <div style={{ color: "#7fd0c9" }}>Headcount: {compactInt(hc.value)} FTE</div>}
    </div>
  )
}
export function WorkforceSection({ workforce }: { workforce: Dashboard["workforce"] }) {
  const [showAll, setShowAll] = useState(false)
  const data = workforce.months.map((m, i) => ({ month: m, ai: workforce.ai_trend[i], hc: workforce.hc_trend[i] }))
  const rows = showAll ? workforce.rows : workforce.rows.slice(0, 7)
  return (
    <section className="sec" id="sec-workforce">
      <div className="eyebrow">The CFO KPI · workforce leverage</div>
      <h2>AI Spend vs. Workforce Cost</h2>
      <p className="sub">The cleanest executive read on AI's payoff: as token spend rises, headcount runs below plan and the people cost of that gap is avoided. Shown at the altitude a CFO manages to — by organizational unit — with a Workday-style headcount plan washed against AI spend on the same structure.</p>
      <div className="capgrid" style={{ marginBottom: 14 }}>
        {workforce.stats.map((s) => (
          <div className="capstat" key={s.k}>
            <div className="k">{s.k}</div>
            <div className={`n${s.bad ? " bad" : ""}${s.good ? " good" : ""}`}>{s.n}</div>
            <div className="sub">{s.sub}</div>
          </div>
        ))}
      </div>
      <div className="card" style={{ marginBottom: 14 }}>
        <div className="chart-title">AI Spend ▲ vs. Headcount ▼ — group trend</div>
        <div className="chart-flex">
          <div className="plot">
            <ResponsiveContainer width="100%" height={320}>
              <ComposedChart data={data} margin={{ top: 10, right: 16, left: 4, bottom: 4 }}>
                <CartesianGrid vertical={false} stroke={GRID} />
                <XAxis dataKey="month" tick={{ fontSize: 11, fill: TICK }} axisLine={{ stroke: GRID }} tickLine={false} />
                <YAxis yAxisId="spend" tickFormatter={(v) => fmtK(v)} tick={{ fontSize: 11, fill: AXIS }} axisLine={false} tickLine={false} width={54} />
                <YAxis yAxisId="hc" orientation="right" tickFormatter={(v) => compactInt(v)} tick={{ fontSize: 11, fill: AXIS }} axisLine={false} tickLine={false} width={46} domain={["dataMin - 300", "dataMax + 300"]} />
                <Tooltip content={<WorkforceTip />} cursor={{ fill: "var(--chart-cursor)" }} />
                <Bar yAxisId="spend" dataKey="ai" name="AI spend" fill={WF_AI} maxBarSize={42} radius={[3, 3, 0, 0]} />
                <Line yAxisId="hc" type="monotone" dataKey="hc" name="Headcount" stroke={WF_HC} strokeWidth={2.8} dot={{ r: 3, fill: "#fff", stroke: WF_HC, strokeWidth: 2 }} />
              </ComposedChart>
            </ResponsiveContainer>
            <div className="axis-title">Month &nbsp;·&nbsp; <span style={{ color: "var(--faint)" }}>left: AI spend $K/mo · right: headcount FTE</span></div>
          </div>
          <div className="vlegend">
            <div className="li"><span className="sw" style={{ background: WF_AI }} />AI spend ($K/mo) — rising</div>
            <div className="li"><span className="sw line" style={{ borderTopColor: WF_HC }} />Headcount (FTE) — below plan</div>
            <div className="fnote">Timing isn't lockstep, but the direction is the point: token spend up, people cost down.</div>
          </div>
        </div>
      </div>
      <div className="hookbar" style={{ marginBottom: 14 }}>
        <Hd className="tx" html={workforce.hook} />
      </div>
      <div className="tblwrap">
        <table className="tbl">
          <thead><tr><th>Org unit</th><th className="tnum">HC plan</th><th className="tnum">HC actual</th><th className="tnum">Δ FTE vs plan</th><th className="tnum">People cost / mo</th><th className="tnum">AI spend / mo</th><th className="tnum">AI as % of people</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.name}>
                <td><b>{r.name}</b><span className={`chipScope ${r.kind}`}>{r.kind === "lob" ? "LOB" : "COST CENTRE"}</span></td>
                <td className="tnum">{compactInt(r.hc_budget)}</td>
                <td className="tnum">{compactInt(r.hc_actual)}</td>
                <td className="tnum" style={{ color: r.delta_fte > 0 ? "var(--good)" : "var(--muted)" }}>{r.delta_fte > 0 ? `▼ ${r.delta_fte}` : r.delta_fte}</td>
                <td className="tnum">{fmtK(r.people_cost_k)}</td>
                <td className="tnum">{fmtK(r.ai_spend_k)}</td>
                <td className="tnum">{pct(r.ai_pct_people, 1)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {workforce.rows.length > 7 && (
        <button className="seemore" onClick={() => setShowAll((s) => !s)}>
          {showAll ? "Show fewer" : `Show all ${workforce.rows.length}`}
        </button>
      )}
      <div className="method">People cost is fully-loaded (salary, benefits, overhead) at each unit's average cost per FTE, from the Workday headcount plan. "Δ FTE vs plan" is budgeted minus actual headcount — the roles AI let the group not backfill. AI as % of people sizes token spend against the workforce it augments.</div>
    </section>
  )
}

/* ============================== PROVIDER RISK =========================== */
export function RiskSection({ risk, onEmail }: { risk: Dashboard["risk"]; onEmail: (req: EmailReq) => void }) {
  return (
    <section className="sec" id="sec-risk">
      <div className="eyebrow">Risk</div>
      <h2>Provider Concentration<span className="pill prop">Proposed</span></h2>
      <Hd className="sub" html={risk.sub} />
      <div className="tblwrap">
        <table className="tbl">
          <thead><tr><th>LOB / cost centre</th><th>Initiative</th><th>Dominant provider</th><th className="tnum">% on one provider</th><th>Exposure if it fails</th><th>Action</th></tr></thead>
          <tbody>
            {risk.rows.map((r, i) => {
              const sev = r.p >= 85 ? "var(--red-d)" : r.p >= 75 ? "var(--orange)" : "var(--muted)"
              return (
                <tr key={i}>
                  <td>{r.entity}</td><td>{r.init}</td><td>{r.prov}</td>
                  <td className="tnum" style={{ color: sev }}>{r.p}% {r.p >= 85 && <span className="badge" style={{ color: "#c1121f", background: "#fdecea" }}>HIGH</span>}</td><td>{r.exp}</td>
                  <td><button className="gbtn sm" onClick={() => onEmail({
                    action: "Set fallbacks", title: `Set fallbacks — ${r.init}`,
                    context: `The "${r.init}" initiative in ${r.entity} routes ${r.p}% of its AI calls through ${r.prov} — a single-provider dependency. Business exposure if that provider fails: ${r.exp}. Recommend staging a fallback route in the AI Gateway and validating with Model Risk.`,
                  })}>Set Fallbacks</button></td>
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
      <div className="method">{risk.method}</div>
    </section>
  )
}
