import { useEffect, useState } from 'react'
import { api } from '../api'
import type { DemandSummary, FlowResponse, ForecastResponse } from '../types'
import { intc, usdCompact } from '../format'
import { ForecastChart } from './ForecastChart'
import { InfoButton } from './InfoButton'

/** Primary centerpiece — quantitative demand & flow intelligence over the
 *  executed-flow star schema: demand by asset class, the ai_forecast curve,
 *  and flow concentration. The narrative brief now lives in Brief Studio. */
export function DemandIntelligence() {
  const [summary, setSummary] = useState<DemandSummary | null>(null)
  const [flow, setFlow] = useState<FlowResponse | null>(null)
  const [forecast, setForecast] = useState<ForecastResponse | null>(null)
  const [product, setProduct] = useState<string | null>(null)
  const [fcLoading, setFcLoading] = useState(false)

  useEffect(() => {
    api.demandSummary().then(setSummary).catch(console.error)
    api.demandFlow().then(setFlow).catch(console.error)
    api
      .demandForecast()
      .then((r) => {
        setForecast(r)
        setProduct(r.product)
      })
      .catch(console.error)
  }, [])

  function selectProduct(p: string) {
    if (p === product) return
    setProduct(p)
    setFcLoading(true)
    api
      .demandForecast(p)
      .then(setForecast)
      .catch(console.error)
      .finally(() => setFcLoading(false))
  }

  const rows = summary?.rows || []
  const maxNotional = Math.max(1, ...rows.map((r) => r.notional_usd))
  const totalNotional = rows.reduce((a, r) => a + r.notional_usd, 0)
  const window = summary?.window_days ?? 90

  const venues = flow?.by_venue || []
  const segments = flow?.by_segment || []
  const maxVenue = Math.max(1, ...venues.map((v) => v.notional_usd))
  const maxSeg = Math.max(1, ...segments.map((s) => s.notional_usd))

  return (
    <section className="block di">
      <div className="di-headrow">
        <h2 className="block-title">
          Demand intelligence
          <InfoButton feature="delta" />
        </h2>
        <span className="di-window">Executed client flow · last {window} days · {usdCompact(totalNotional)} notional</span>
      </div>

      {/* Demand by asset class */}
      <div className="panel di-panel">
        <h3>
          Demand by asset class
          <InfoButton feature="genie" />
          <span className="di-sub">Traded notional and trade count, with trend vs prior window</span>
        </h3>
        <div className="di-bars">
          {rows.map((r) => {
            const trend = r.trend_pct
            return (
              <div className="di-bar-row" key={r.asset_class}>
                <span className="di-bar-label">{r.asset_class}</span>
                <div className="di-bar-track">
                  <div className="di-bar-fill" style={{ width: `${(r.notional_usd / maxNotional) * 100}%` }} />
                </div>
                <span className="di-bar-val">{usdCompact(r.notional_usd)}</span>
                <span className="di-bar-trades">{intc(r.trades)} trades</span>
                <span className={`di-bar-trend ${trend == null ? '' : trend >= 0 ? 'up' : 'down'}`}>
                  {trend == null ? '—' : `${trend >= 0 ? '▲' : '▼'} ${Math.abs(trend).toFixed(1)}%`}
                </span>
              </div>
            )
          })}
          {rows.length === 0 && <div className="empty">Loading demand…</div>}
        </div>
      </div>

      {/* Demand forecast — the ai_forecast showcase */}
      <div className="panel di-panel">
        <h3>
          Demand forecast
          <InfoButton feature="ai-forecast" />
          <span className="di-sub">Actuals plus the forward ai_forecast line with confidence band</span>
        </h3>
        <div className="di-fc-tabs">
          {(forecast?.products || []).map((p) => (
            <button
              key={p}
              className={`di-fc-tab ${p === product ? 'active' : ''}`}
              onClick={() => selectProduct(p)}
            >
              {p}
            </button>
          ))}
        </div>
        <div className="di-fc-chart">
          {forecast && !fcLoading ? (
            <ForecastChart series={forecast.series} />
          ) : (
            <div className="loading"><span className="spinner" /> Loading forecast…</div>
          )}
        </div>
        <div className="di-fc-legend">
          <span className="di-leg"><span className="di-leg-line actual" /> Actual</span>
          <span className="di-leg"><span className="di-leg-line forecast" /> ai_forecast</span>
          <span className="di-leg"><span className="di-leg-band" /> Confidence band (lo–hi)</span>
        </div>
      </div>

      {/* Flow breakdown */}
      <div className="di-flow-grid">
        <div className="panel di-panel">
          <h3>Flow by venue and region<span className="di-sub">Where the flow clears</span></h3>
          {venues.map((v) => (
            <div className="di-conc-row" key={`${v.region}-${v.venue_type}`}>
              <span className="di-conc-label">{v.region} · {v.venue_type}</span>
              <div className="di-conc-track"><div className="di-conc-fill" style={{ width: `${(v.notional_usd / maxVenue) * 100}%` }} /></div>
              <span className="di-conc-val">{usdCompact(v.notional_usd)}</span>
            </div>
          ))}
          {venues.length === 0 && <div className="empty">Loading…</div>}
        </div>
        <div className="panel di-panel">
          <h3>Flow by client segment<span className="di-sub">Who is driving demand</span></h3>
          {segments.map((s) => (
            <div className="di-conc-row" key={s.segment}>
              <span className="di-conc-label">{s.segment}</span>
              <div className="di-conc-track"><div className="di-conc-fill seg" style={{ width: `${(s.notional_usd / maxSeg) * 100}%` }} /></div>
              <span className="di-conc-val">{usdCompact(s.notional_usd)}</span>
            </div>
          ))}
          {segments.length === 0 && <div className="empty">Loading…</div>}
        </div>
      </div>
    </section>
  )
}
