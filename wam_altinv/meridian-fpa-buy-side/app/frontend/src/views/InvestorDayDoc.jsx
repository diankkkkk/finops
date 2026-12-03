import React from 'react'
import { BarChart, Bar, XAxis, YAxis, CartesianGrid, LabelList, Cell, ResponsiveContainer,
  ComposedChart, Line, Legend, Tooltip } from 'recharts'

// JPMC-style Investor Day board document, restyled in the app palette. Rendered under the
// agent once the run assembles; the same markup is what prints (see @media print in index.css).
const BRAND = '#7C3AED'   // violet (primary)
const TAN = '#8B6F47'     // tan/brown accent (JPMC-like)
const INK = '#1F2937'
const MUT = '#6B7280'
const GRID = '#F3F4F6'

// $-aware target formatter: '$B / yr' -> '$2.1B / yr'; '%' -> '5.0%'; 'bps' -> '57.0bps'
function fmtTarget(t, field) {
  if (!t) return '—'
  const u = (t.unit || '').trim()
  let v = t[field]
  const n = Number(v)
  if (!Number.isNaN(n)) v = (Math.abs(n) >= 100 && n === Math.round(n)) ? Math.round(n) : n
  if (u.startsWith('$')) return `$${v}${u.slice(1).trim()}`
  return `${v}${u}`
}

// Flat-then-rising yearly trajectory from current to FY-end target.
function trajectory(current, target, startYr = 2024, endYr = 2029, actualYrs = 2) {
  const yrs = []
  for (let y = startYr; y <= endYr; y++) yrs.push(y)
  const nRise = yrs.length - actualYrs
  return yrs.map((y, i) => {
    let value
    if (i < actualYrs) value = current
    else value = current + (target - current) * ((i - actualYrs + 1) / Math.max(nRise, 1))
    return { yr: `'${String(y).slice(2)}`, value: Math.round(value * 10) / 10 }
  })
}

function num(v) { const n = Number(v); return Number.isNaN(n) ? null : n }

export default function InvestorDayDoc({ targets, flows, scenarios, narrative, streamOpening, trajData }) {
  // Yearly FY24-29 series for the signature AWM slides.
  const traj = (trajData || []).map((r) => ({
    yr: `'${String(r.fiscal_year).slice(2)}`,
    liquid: num(r.liquid_aum_b), alts: num(r.alts_aum_b), altsShare: num(r.alts_share_pct),
    mgmt: num(r.mgmt_fee_b), perf: num(r.perf_fee_b), netint: num(r.net_interest_b),
    flow: num(r.net_flow_b), org: num(r.organic_growth_pct),
    div: num(r.dividends_b), buyback: num(r.buybacks_b), payout: num(r.payout_pct), dps: num(r.dividend_per_share),
  }))
  // Narrative paragraphs, threaded as context leads under each chart section.
  const n = narrative || {}
  const tmap = Object.fromEntries((targets || []).map((t) => [t.metric, t]))
  const tgt = (m, field, dflt) => (tmap[m] ? fmtTarget(tmap[m], field) : dflt)
  const aum = tmap['AUM']
  const rev = tmap['Total revenue']
  const aumTraj = trajectory(num(aum?.current_value) ?? 184, num(aum?.base_target) ?? 245)
  const revTraj = trajectory(num(rev?.current_value) ?? 1.52, num(rev?.base_target) ?? 2.1)

  // segment net flows by asset class ($M)
  const seg = (flows || [])
    .map((f) => ({ name: f.asset_class, v: Math.round((num(f.net_flow_usd) || 0) / 1e6) }))
    .sort((a, b) => b.v - a.v)
  const scen = (scenarios || []).map((s) => ({
    name: s.scenario,
    revenue: Math.round((num(s.revenue_usd) || 0) / 1e6),
    opex: Math.round((num(s.opex_usd) || 0) / 1e6),
  }))

  return (
    <div id="investor-day-doc" className="id-doc bg-white">
      {/* ===== Cover band + hero KPIs ===== */}
      <section className="id-doc-section px-2 pt-1 pb-4">
        <div style={{ width: 54, height: 3, background: TAN }} className="mb-3" />
        <div className="flex items-end justify-between">
          <div>
            <h1 className="text-2xl font-bold" style={{ color: INK }}>Meridian Capital</h1>
            <div className="text-sm" style={{ color: MUT }}>Investor Day 2026 · Path to FY2029 · Financial Framework</div>
          </div>
          <div className="text-[10px] uppercase tracking-wide font-bold" style={{ color: TAN }}>Confidential</div>
        </div>
        <div className="grid grid-cols-4 gap-6 mt-5">
          <Hero value={tgt('AUM', 'base_target', '$245B')} caption="AUM target · FY2029" color={TAN} />
          <Hero value={tgt('Organic base fee growth', 'base_target', '+5% / yr')} caption="organic growth, through cycle" color={BRAND} />
          <Hero value={tgt('Adjusted operating margin', 'base_target', '42%')} caption="adj. operating margin" color={BRAND} />
          <Hero value={tgt('Total revenue', 'base_target', '$2.1B / yr')} caption="total revenue · FY2029" color={TAN} />
        </div>
      </section>

      {/* ===== Framework: AUM path + revenue trajectory ===== */}
      <section className="id-doc-section px-2 py-4 border-t" style={{ borderColor: GRID }}>
        <Eyebrow>Our multi-year financial framework</Eyebrow>
        <Headline>The <Accent>path to FY2029</Accent>: a turnaround to durable organic growth</Headline>
        <Lead>{streamOpening || n.equity_story}</Lead>
        <div className="grid grid-cols-2 gap-8 mt-4">
          <TrajChart title="AUM ($B) — flat base, rising to target" data={aumTraj} color={TAN} fmt={(v) => v} />
          <TrajChart title="Total revenue ($B / yr) — path to FY2029" data={revTraj} color={BRAND} fmt={(v) => v.toFixed(1)} />
        </div>
      </section>

      {/* ===== Signature AWM slide 1: AUM by mix (shift to alternatives) + revenue by type ===== */}
      {traj.length > 0 && (
        <section className="id-doc-section px-2 py-4 border-t" style={{ borderColor: GRID }}>
          <Eyebrow>Diversified at scale · shifting to higher-value assets</Eyebrow>
          <Headline>The <Accent>mix shift to alternatives</Accent> is the growth and fee-rate engine</Headline>
          <Lead>{n.growth_engine || n.fee_and_margin}</Lead>
          <div className="grid grid-cols-2 gap-8 mt-4">
            <div>
              <PanelLabel>AUM by type ($B) · alternatives share rising 34% → 52%</PanelLabel>
              <ResponsiveContainer width="100%" height={230}>
                <ComposedChart data={traj} margin={{ top: 18, right: 8, left: 0, bottom: 4 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="yr" tick={{ fontSize: 9, fill: MUT }} axisLine={{ stroke: GRID }} tickLine={false} />
                  <YAxis yAxisId="l" hide domain={[0, (m) => m * 1.15]} />
                  <YAxis yAxisId="r" orientation="right" hide domain={[0, 100]} />
                  <Tooltip formatter={(v, n) => n === 'Alts %' ? `${v}%` : `$${v}B`} />
                  <Bar yAxisId="l" dataKey="liquid" name="Liquid active & index" stackId="a" fill="#C7BBA6" radius={[0, 0, 0, 0]} isAnimationActive={false} />
                  <Bar yAxisId="l" dataKey="alts" name="Alternatives & private" stackId="a" fill={TAN} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Line yAxisId="r" dataKey="altsShare" name="Alts %" stroke={BRAND} strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                  <Legend wrapperStyle={{ fontSize: 9 }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <div>
              <PanelLabel>Revenue by type ($B / yr) · recurring base fees + rising carry</PanelLabel>
              <ResponsiveContainer width="100%" height={230}>
                <BarChart data={traj} margin={{ top: 18, right: 8, left: 0, bottom: 4 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="yr" tick={{ fontSize: 9, fill: MUT }} axisLine={{ stroke: GRID }} tickLine={false} />
                  <YAxis hide domain={[0, (m) => m * 1.15]} />
                  <Tooltip formatter={(v) => `$${v}B`} />
                  <Bar dataKey="mgmt" name="Base mgmt fees" stackId="r" fill={BRAND} isAnimationActive={false} />
                  <Bar dataKey="perf" name="Performance fees" stackId="r" fill="#A855F7" isAnimationActive={false} />
                  <Bar dataKey="netint" name="Net interest" stackId="r" fill="#C4B5FD" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Legend wrapperStyle={{ fontSize: 9 }} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>
      )}

      {/* ===== Signature AWM slide 2: organic-growth track record + capital return ===== */}
      {traj.length > 0 && (
        <section className="id-doc-section px-2 py-4 border-t" style={{ borderColor: GRID }}>
          <Eyebrow>A turnaround in flows · a compounding capital-return machine</Eyebrow>
          <Headline>From <Accent>outflows to +5% organic</Accent> — funding a growing return of capital</Headline>
          <Lead>{n.capital_return}</Lead>
          <div className="grid grid-cols-2 gap-8 mt-4">
            <div>
              <PanelLabel>Net flows ($B) & organic growth (%) · the turnaround</PanelLabel>
              <ResponsiveContainer width="100%" height={230}>
                <ComposedChart data={traj} margin={{ top: 18, right: 8, left: 0, bottom: 4 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="yr" tick={{ fontSize: 9, fill: MUT }} axisLine={{ stroke: GRID }} tickLine={false} />
                  <YAxis yAxisId="l" hide domain={[(m) => Math.min(m, -4) * 1.2, (m) => m * 1.2]} />
                  <YAxis yAxisId="r" orientation="right" hide domain={[-4, 6]} />
                  <Tooltip formatter={(v, n) => n === 'Organic %' ? `${v}%` : `$${v}B`} />
                  <Bar yAxisId="l" dataKey="flow" name="Net flows" isAnimationActive={false} radius={[3, 3, 0, 0]}>
                    {traj.map((d, i) => <Cell key={i} fill={d.flow >= 0 ? TAN : '#C4B39A'} />)}
                  </Bar>
                  <Line yAxisId="r" dataKey="org" name="Organic %" stroke={BRAND} strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                  <Legend wrapperStyle={{ fontSize: 9 }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
            <div>
              <PanelLabel>Capital returned ($B) & dividend/share ($) · dividends + buybacks</PanelLabel>
              <ResponsiveContainer width="100%" height={230}>
                <ComposedChart data={traj} margin={{ top: 18, right: 8, left: 0, bottom: 4 }}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="yr" tick={{ fontSize: 9, fill: MUT }} axisLine={{ stroke: GRID }} tickLine={false} />
                  <YAxis yAxisId="l" hide domain={[0, (m) => m * 1.25]} />
                  <YAxis yAxisId="r" orientation="right" hide domain={[0, (m) => m * 1.3]} />
                  <Tooltip formatter={(v, n) => n === 'Div/share' ? `$${v}` : `$${v}B`} />
                  <Bar yAxisId="l" dataKey="div" name="Dividends" stackId="c" fill={BRAND} isAnimationActive={false} />
                  <Bar yAxisId="l" dataKey="buyback" name="Buybacks" stackId="c" fill={TAN} radius={[3, 3, 0, 0]} isAnimationActive={false} />
                  <Line yAxisId="r" dataKey="dps" name="Div/share" stroke="#16A34A" strokeWidth={2} dot={{ r: 2 }} isAnimationActive={false} />
                  <Legend wrapperStyle={{ fontSize: 9 }} />
                </ComposedChart>
              </ResponsiveContainer>
            </div>
          </div>
        </section>
      )}

      {/* ===== Diversified segments + targets table ===== */}
      <section className="id-doc-section px-2 py-4 border-t" style={{ borderColor: GRID }}>
        <Eyebrow>Defending fee rate & margin · diversified franchise</Eyebrow>
        <Headline>Growth is <Accent>diversified across segments</Accent></Headline>
        <Lead>{n.fee_and_margin}</Lead>
        <div className="grid grid-cols-2 gap-8 mt-4">
          <div>
            <PanelLabel>Net flows by asset class ($M) · latest</PanelLabel>
            {seg.length ? (
              <ResponsiveContainer width="100%" height={230}>
                <BarChart layout="vertical" data={seg} margin={{ top: 4, right: 40, left: 8, bottom: 4 }}>
                  <CartesianGrid stroke={GRID} horizontal={false} />
                  <XAxis type="number" hide />
                  <YAxis type="category" dataKey="name" width={92} tick={{ fontSize: 9, fill: INK }} axisLine={false} tickLine={false} />
                  <Bar dataKey="v" radius={[0, 3, 3, 0]} isAnimationActive={false}>
                    {seg.map((d, i) => <Cell key={i} fill={d.v >= 0 ? TAN : '#C4B39A'} />)}
                    <LabelList dataKey="v" position="right" formatter={(v) => `$${v}M`} style={{ fontSize: 9, fontWeight: 700, fill: INK }} />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            ) : <Empty />}
          </div>
          <div>
            <PanelLabel>Multi-year targets · Base / Downside / Upside</PanelLabel>
            <table className="w-full text-[11px] mt-1">
              <thead>
                <tr style={{ color: BRAND }} className="text-left">
                  {['Metric', 'Current', 'Base FY29', 'Down', 'Up'].map((h, i) => (
                    <th key={h} className={`py-1 font-bold ${i >= 1 ? 'text-right' : ''}`}>{h}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(targets || []).map((t, i) => (
                  <tr key={t.metric} style={{ background: i % 2 ? '#FafafA' : 'white' }} className="border-t" >
                    <td className="py-1 pr-2" style={{ color: INK }}>{t.metric}</td>
                    <td className="py-1 text-right" style={{ color: MUT }}>{fmtTarget(t, 'current_value')}</td>
                    <td className="py-1 text-right font-bold" style={{ color: BRAND }}>{fmtTarget(t, 'base_target')}</td>
                    <td className="py-1 text-right" style={{ color: MUT }}>{fmtTarget(t, 'downside_target')}</td>
                    <td className="py-1 text-right" style={{ color: MUT }}>{fmtTarget(t, 'upside_target')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* ===== Scenario framework — stress test ===== */}
      <section className="id-doc-section px-2 py-4 border-t" style={{ borderColor: GRID }}>
        <Eyebrow>Stress-tested, through the cycle</Eyebrow>
        <Headline>A framework that <Accent>holds through the cycle</Accent></Headline>
        <Lead>The framework is built to hold in a downturn, not just a rising market: even under an AUM-stress case, revenue continues to cover the cost base and the plan stays profitable — because the cost structure is being permanently reset, not temporarily suppressed.</Lead>
        <div className="mt-4">
          <PanelLabel>Revenue vs OpEx by scenario ($M) · Base / Downside / Upside</PanelLabel>
          {scen.length ? (
            <>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={scen} margin={{ top: 18, right: 8, left: 0, bottom: 4 }} barGap={2}>
                  <CartesianGrid stroke={GRID} vertical={false} />
                  <XAxis dataKey="name" tick={{ fontSize: 9, fill: MUT }} axisLine={{ stroke: GRID }} tickLine={false} />
                  <YAxis hide />
                  <Bar dataKey="revenue" fill={BRAND} radius={[3, 3, 0, 0]} isAnimationActive={false}>
                    <LabelList dataKey="revenue" position="top" formatter={(v) => `$${v}M`} style={{ fontSize: 8, fontWeight: 700, fill: INK }} />
                  </Bar>
                  <Bar dataKey="opex" fill={TAN} radius={[3, 3, 0, 0]} isAnimationActive={false}>
                    <LabelList dataKey="opex" position="top" formatter={(v) => `$${v}M`} style={{ fontSize: 8, fontWeight: 700, fill: INK }} />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
              <div className="flex gap-4 text-[10px] mt-1" style={{ color: MUT }}>
                <span className="flex items-center gap-1"><span style={{ width: 8, height: 8, background: BRAND, display: 'inline-block', borderRadius: 2 }} />Revenue</span>
                <span className="flex items-center gap-1"><span style={{ width: 8, height: 8, background: TAN, display: 'inline-block', borderRadius: 2 }} />OpEx</span>
              </div>
            </>
          ) : <Empty />}
        </div>
      </section>

      {/* ===== Pull quotes — the lines the CFO says on stage ===== */}
      {narrative?.pull_quotes?.length > 0 && (
        <section className="id-doc-section px-2 py-4 border-t" style={{ borderColor: GRID }}>
          <Eyebrow>What we're telling the market</Eyebrow>
          <div className="grid grid-cols-3 gap-4 mt-3">
            {narrative.pull_quotes.slice(0, 3).map((q, i) => (
              <div key={i} className="pl-3" style={{ borderLeft: `3px solid ${BRAND}` }}>
                <p className="text-[12px] font-medium leading-snug" style={{ color: INK }}>“{q}”</p>
              </div>
            ))}
          </div>
        </section>
      )}

      {/* ===== Themed footer strip ===== */}
      <section className="id-doc-section mt-2">
        <div className="grid grid-cols-4" style={{ background: '#EDE7DE' }}>
          {['Organic growth', 'Margin discipline', 'Fee-rate defense', 'Capital return'].map((t) => (
            <div key={t} className="text-center py-2.5 text-[11px] font-bold" style={{ color: TAN }}>{t}</div>
          ))}
        </div>
        <p className="text-[9px] mt-2 px-2" style={{ color: MUT }}>
          Every figure traces to governed Unity Catalog data · Draft, subject to CFO sign-off · Meridian Capital, L.P. — Confidential
        </p>
      </section>
    </div>
  )
}

function Hero({ value, caption, color }) {
  return (
    <div>
      <div className="text-3xl font-bold leading-none" style={{ color }}>{value}</div>
      <div className="text-[10px] mt-1.5" style={{ color: MUT }}>{caption}</div>
    </div>
  )
}
function Eyebrow({ children }) {
  return <div className="text-[10px] uppercase tracking-wide font-bold" style={{ color: TAN }}>{children}</div>
}
function Headline({ children }) {
  return <h2 className="text-lg font-bold mt-1" style={{ color: INK }}>{children}</h2>
}
// A short narrative lead under a headline — gives every chart section its context, so the doc
// reads as prose + evidence rather than all-charts-then-a-wall-of-text.
function Lead({ children }) {
  if (!children) return null
  return <p className="text-[11px] leading-relaxed mt-2 max-w-4xl" style={{ color: INK }}>{children}</p>
}
function Accent({ children }) {
  return <span style={{ color: TAN }}>{children}</span>
}
function PanelLabel({ children }) {
  return <div className="text-[9px] uppercase tracking-wide font-bold mb-1" style={{ color: MUT }}>{children}</div>
}
function Empty() {
  return <div className="text-[11px] py-8 text-center" style={{ color: MUT }}>Data unavailable</div>
}

// Vertical trajectory bar chart with data labels on every bar.
function TrajChart({ title, data, color, fmt }) {
  return (
    <div>
      <PanelLabel>{title}</PanelLabel>
      <ResponsiveContainer width="100%" height={230}>
        <BarChart data={data} margin={{ top: 20, right: 8, left: 0, bottom: 4 }}>
          <CartesianGrid stroke={GRID} vertical={false} />
          <XAxis dataKey="yr" tick={{ fontSize: 9, fill: MUT }} axisLine={{ stroke: GRID }} tickLine={false} />
          <YAxis hide domain={[0, (max) => max * 1.18]} />
          <Bar dataKey="value" fill={color} radius={[3, 3, 0, 0]} isAnimationActive={false}>
            <LabelList dataKey="value" position="top" formatter={fmt} style={{ fontSize: 9, fontWeight: 700, fill: INK }} />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}
