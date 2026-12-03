import { useState } from 'react'

const MON = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec']
const WD = ['Sun','Mon','Tue','Wed','Thu','Fri','Sat']

// "2026-09-11" → "Sep 11" (compact axis tick); passes through non-date labels.
const fmtDate = (d) => {
  const s = String(d ?? '')
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s)
  if (!m) return s
  return `${MON[+m[2] - 1]} ${+m[3]}`
}
// "2026-09-11" → "Fri, Sep 11 2026" (full tooltip header)
const fmtDateFull = (d) => {
  const s = String(d ?? '')
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(s)
  if (!m) return s
  const dt = new Date(+m[1], +m[2] - 1, +m[3])
  return `${WD[dt.getDay()]}, ${MON[+m[2] - 1]} ${+m[3]} ${m[1]}`
}

export default function AnomalyChart({ data, loading, embedded = false }) {
  // Hovered lollipop → a designed tooltip card (replaces the bare title attr).
  // {point, rate, thr, mean, sigma, x%} — x is the point's horizontal position so
  // the card can anchor over the dot and flip side near the right edge.
  const [tip, setTip] = useState(null)
  // When embedded in a CollapsiblePanel the panel bar carries the title/subtitle,
  // so suppress the internal ones to avoid a doubled heading.
  const header = !embedded && (
    <>
      <div className="intel-title">Failure Rate · 3σ Control Chart</div>
      <div className="intel-sub">Daily reconciliation failure rate vs. statistical control limit</div>
    </>
  )
  // Loading → animated skeleton (never the bare "No data", which reads as broken).
  if (loading) {
    return (
      <div>
        {header}
        <div className="anomaly-wrap" aria-busy="true">
          <div className="skeleton-shimmer" style={{ flex: 1, minHeight: 160, borderRadius: 4, marginTop: 8 }} />
        </div>
      </div>
    )
  }
  // Done loading but genuinely empty → this is an ERROR, not an idle state: the
  // failure-rate series should always have rows. Say so, don't whisper "No data".
  if (!data || data.length === 0) {
    return (
      <div>
        {header}
        <div className="intel-empty intel-error">
          Failure-rate data unavailable — the series returned no rows. This is
          unexpected; try clearing the pod filter or reloading.
        </div>
      </div>
    )
  }

  // Values from vw_failure_anomaly arrive already as PERCENTAGES (e.g. 25.78 =
  // 25.78%, threshold ~38%) — NOT fractions. So never multiply by 100 here.
  const series = data.slice(-30)
  const rates = series.map(d => d.observed_failure_rate ?? 0)
  const thresholds = series.map(d => d.three_sigma_threshold ?? 0)
  // Peak of the y-window: the larger of observed peak and the control limit, padded.
  const peak = Math.max(...rates, ...thresholds, 1) * 1.1
  // Average 3σ threshold → a single reference line (thresholds are near-constant).
  const avgThreshold = thresholds.reduce((a, b) => a + b, 0) / (thresholds.length || 1)
  const thresholdTop = peak > 0 ? (1 - avgThreshold / peak) * 100 : 0

  return (
    <div>
      {!embedded && <>
        <div className="intel-title">Failure Rate · 3σ Control Chart</div>
        <div className="intel-sub">Daily reconciliation failure rate vs. statistical control limit · last {series.length} sessions</div>
      </>}
      <div className="anomaly-wrap">
        <div className="anomaly-chart">
          {avgThreshold > 0 && (
            <div className="anomaly-threshold" style={{ top: `${Math.max(0, Math.min(100, thresholdTop))}%` }}>
              <span className="anomaly-threshold-lbl">3σ · {avgThreshold.toFixed(1)}%</span>
            </div>
          )}
          {series.map((point, i) => {
            const r = point.observed_failure_rate ?? 0
            const h = peak > 0 ? (r / peak) * 100 : 0
            const spike = !!point.detected_spike_flag
            // Lollipop: a thin recessive stem rises from the baseline to the
            // value, capped by a solid dot AT the value. Blue = in control,
            // red = a day that spiked above the 3σ limit.
            const y = Math.max(1, Math.min(99, h))   // dot height off the baseline, %
            const xPct = series.length > 1 ? (i / (series.length - 1)) * 100 : 50
            return (
              <div key={i}
                className={`anomaly-lolli ${spike ? 'spike' : ''} ${tip && tip.i === i ? 'active' : ''}`}
                onMouseEnter={() => setTip({
                  i, point, r, spike, y,
                  thr: point.three_sigma_threshold,
                  mean: point.prior_mean,
                  sigma: point.prior_stddev,
                  xPct,
                })}
                onMouseLeave={() => setTip(t => (t && t.i === i ? null : t))}>
                {/* stem grows from baseline up to the dot; dot sits AT the value */}
                <span className="anomaly-stem" style={{ height: y + '%' }} />
                <span className="anomaly-dot" style={{ bottom: `calc(${y}% - 4px)` }} />
              </div>
            )
          })}

          {/* Designed hover tooltip — a glass card matching the pod/trade-map tips.
              Anchored horizontally over the hovered dot (flips to the left half
              past mid-chart so it never runs off the right edge) and vertically
              just above the dot. Tells the control-chart story: the rate, whether
              it's in control vs a 3σ spike, the limit it's measured against, and
              how far it sits from the trailing mean (in σ). */}
          {tip && (() => {
            const flip = tip.xPct > 55
            const dev = (tip.mean != null && tip.sigma) ? (tip.r - tip.mean) / tip.sigma : null
            return (
              <div className={`anomaly-tip ${tip.spike ? 'bad' : ''} ${flip ? 'flip' : ''}`}
                   style={{ left: `${tip.xPct}%`, bottom: `calc(${tip.y}% + 14px)` }}>
                <div className="anomaly-tip-date">{fmtDateFull(tip.point.trade_date)}</div>
                <div className="anomaly-tip-rate">
                  {tip.r.toFixed(2)}<span className="anomaly-tip-pct">%</span>
                  <span className={`anomaly-tip-badge ${tip.spike ? 'bad' : 'ok'}`}>
                    {tip.spike ? '▲ 3σ breach' : '● in control'}
                  </span>
                </div>
                <div className="anomaly-tip-rows">
                  <div className="anomaly-tip-row">
                    <span>Failure rate</span><b>{tip.r.toFixed(2)}%</b>
                  </div>
                  {tip.thr != null && (
                    <div className="anomaly-tip-row">
                      <span>3σ control limit</span><b>{Number(tip.thr).toFixed(2)}%</b>
                    </div>
                  )}
                  {tip.mean != null && (
                    <div className="anomaly-tip-row">
                      <span>Trailing mean</span><b>{Number(tip.mean).toFixed(2)}%</b>
                    </div>
                  )}
                  {dev != null && (
                    <div className="anomaly-tip-row">
                      <span>Deviation</span>
                      <b className={dev > 0 ? 'up' : 'down'}>
                        {dev >= 0 ? '+' : ''}{dev.toFixed(1)}σ
                      </b>
                    </div>
                  )}
                </div>
              </div>
            )
          })()}
        </div>
        {/* X-axis: date ticks under the lollipops. One cell per point (matches the
            chart's flex layout); label a handful of evenly-spaced dates so the
            time span reads without crowding. */}
        <div className="anomaly-axis">
          {series.map((point, i) => {
            const step = Math.ceil(series.length / 6)
            const show = i % step === 0 || i === series.length - 1
            return (
              <div key={i} className="anomaly-tick">
                {show && <span className="anomaly-tick-lbl">{fmtDate(point.trade_date)}</span>}
              </div>
            )
          })}
        </div>
      </div>
    </div>
  )
}
