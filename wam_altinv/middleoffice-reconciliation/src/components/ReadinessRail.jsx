export default function ReadinessRail({ data, loading, embedded = false, activeCurrency = '', onCurrencyClick }) {
  const header = !embedded && (
    <>
      <div className="intel-title">Settlement Readiness</div>
      <div className="intel-sub">Funding & inventory coverage by resource</div>
    </>
  )
  // Loading → animated skeleton (never a bare "No data" that reads as broken).
  if (loading) {
    return (
      <div>
        {header}
        <div className="readiness-rail" aria-busy="true">
          {Array.from({ length: 4 }).map((_, i) => (
            <div className="readiness-item" key={i}>
              <div className="skeleton-shimmer" style={{ height: 12, width: '38%', borderRadius: 3, marginBottom: 8 }} />
              <div className="skeleton-shimmer" style={{ height: 10, width: '100%', borderRadius: 5 }} />
            </div>
          ))}
        </div>
      </div>
    )
  }
  // Done loading but empty → an ERROR (a pod/book always has funding rows), not
  // an idle "No data". For a pod filter it can legitimately be "this pod has no
  // readiness rows," so word it as unexpected and offer the escape.
  if (!data || data.length === 0) {
    return (
      <div>
        {header}
        <div className="intel-empty intel-error">
          Readiness data unavailable — no funding rows returned. This is
          unexpected; try clearing the filter or reloading.
        </div>
      </div>
    )
  }

  const money = (value) => {
    const n = Number(value ?? 0)
    if (isNaN(n)) return '—'
    const abs = Math.abs(n)
    if (abs >= 1e9) return (n / 1e9).toFixed(2) + 'B'
    if (abs >= 1e6) return (n / 1e6).toFixed(1) + 'M'
    if (abs >= 1e3) return (n / 1e3).toFixed(0) + 'K'
    return n.toFixed(0)
  }

  const label = (rt) => (rt || '').replace(/_/g, ' ').replace(/\b\w/g, c => c.toUpperCase())

  const rows = data.slice(0, 5).map((item) => {
    const total = Number(item.total_required_amount ?? 0)
    const available = Number(item.total_available_amount ?? 0)
    const atRisk = Number(item.total_shortfall_amount ?? 0)
    const coverage = total > 0 ? (available / total) * 100 : 100
    return { item, total, available, atRisk, coverage }
  })

  // Bullet-bar scale: one SHARED axis for every row so coverages are comparable,
  // with 100% (the settle-or-fail target) marked as a fixed reference tick. The
  // fill extends PAST the tick to show cushion or falls SHORT (red) when under —
  // so 130% and 150% read differently instead of both clamping to a full bar.
  // Axis tops out at the largest coverage (padded), floored at 110 so 100% never
  // sits at the very edge.
  const axisMax = Math.max(110, ...rows.map(r => r.coverage)) * 1.06
  const pos = (pct) => (pct / axisMax) * 100          // % → track position
  const targetPos = pos(100)                          // where the 100% tick sits

  return (
    <div>
      {!embedded && <>
        <div className="intel-title">Settlement Readiness</div>
        <div className="intel-sub">Funding & inventory coverage by resource · worst first</div>
      </>}
      <div className="readiness-rail">
        {rows.map(({ item, total, available, atRisk, coverage }, i) => {
          const netGap = Math.max(0, total - available)
          const hasNetGap = netGap > 0
          // blue = good, red = bad, per bar. Fill splits at the 100% target:
          //  · BLUE base = coverage up to 100% (what you have that counts toward target)
          //  · OVER-covered  → RED surplus (100→cov): capital deployed BEYOND requirement
          //    (a deviation — over-funding is not free), sits past the tick
          //  · UNDER-covered → RED shortfall (cov→100): the gap you're missing, up to the tick
          const basePos = pos(Math.min(coverage, 100))
          const surplusPos = coverage > 100 ? pos(coverage) - targetPos : 0
          const shortfallPos = coverage < 100 ? targetPos - pos(coverage) : 0
          const hasSeg = surplusPos > 0 || shortfallPos > 0
          const cur = item.currency
          const clickable = !!(cur && onCurrencyClick)
          const active = clickable && activeCurrency === cur
          // Dim non-selected rows when a CURRENCY filter is active. (Pod scoping
          // is now handled by refetching the pod's own data upstream, so the rail
          // re-aggregates rather than dimming — no podCurrencies needed here.)
          const dimmed = !!activeCurrency && !active
          return (
            <div
              key={i}
              className={`readiness-item ${clickable ? 'clickable' : ''} ${active ? 'is-active' : ''} ${dimmed ? 'is-dimmed' : ''}`}
              onClick={clickable ? () => onCurrencyClick(cur) : undefined}
              title={clickable ? `Filter blotter to ${cur} trades` : undefined}
            >
              <div className="readiness-top">
                <span className="readiness-label">
                  {label(item.resource_type)} {cur && <span className="ccy">· {cur}</span>}
                </span>
                <span className={`readiness-pct ${hasNetGap ? 'gap' : 'ok'}`}>{coverage.toFixed(0)}%</span>
              </div>
              {/* Bullet track on a shared scale: BLUE base = coverage to 100%; RED
                  surplus beyond 100% (over-deployed) OR RED shortfall gap up to 100%
                  (under-covered); a bold 100% target marker. First row labels it. */}
              <div className="readiness-bar">
                <div className="readiness-bar-fill"
                  style={{
                    width: Math.max(1.5, basePos) + '%',
                    backgroundColor: 'var(--accent)',
                    borderRadius: hasSeg ? '4px 0 0 4px' : '4px',
                  }} />
                {surplusPos > 0 && (
                  <div className="readiness-bar-surplus"
                    style={{ left: targetPos + '%', width: surplusPos + '%' }} />
                )}
                {shortfallPos > 0 && (
                  <div className="readiness-bar-shortfall"
                    style={{ left: basePos + '%', width: shortfallPos + '%' }} />
                )}
                <div className="readiness-target" style={{ left: targetPos + '%' }} title="100% required">
                  {i === 0 && <span className="readiness-target-lbl">100%</span>}
                </div>
              </div>
              <div className="readiness-text">
                {money(available)} avail / {money(total)} req
                {hasNetGap
                  ? <span style={{ color: 'var(--bad)' }}> · net short {money(netGap)}</span>
                  : (atRisk > 0 && <span style={{ color: 'var(--muted)' }}> · {money(atRisk)} at risk · {coverage.toFixed(0)}% funded</span>)}
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}
