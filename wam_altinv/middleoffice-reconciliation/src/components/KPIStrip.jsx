import Odometer from './Odometer'

export default function KPIStrip({ kpis, loading }) {
  if (loading || !kpis) {
    return (
      <div className="kpi-strip">
        {[...Array(8)].map((_, i) => (
          <div key={i} className="kpi-card" style={{ opacity: 0.45 }}>
            <div className="kpi-label">—</div>
            <div className="kpi-value">—</div>
          </div>
        ))}
      </div>
    )
  }

  // formatters for the odometer (operate on the tweened numeric value)
  const money = (n) => {
    if (n == null || isNaN(n)) return '—'
    const abs = Math.abs(n)
    if (abs >= 1e9) return '$' + (n / 1e9).toFixed(1) + 'B'
    if (abs >= 1e6) return '$' + (n / 1e6).toFixed(1) + 'M'
    if (abs >= 1e3) return '$' + (n / 1e3).toFixed(0) + 'K'
    return '$' + n.toFixed(0)
  }
  const pct = (n) => (n == null || isNaN(n)) ? '—' : n.toFixed(1) + '%'   // already a %, no ×100
  const int = (n) => Math.round(n).toLocaleString()

  const breaks = kpis.breaks ?? 0
  const reconciledPct = kpis.total_trades ? ((kpis.reconciled ?? 0) / kpis.total_trades * 100).toFixed(1) : '0'
  const breakRate = kpis.total_trades ? (breaks / kpis.total_trades * 100) : 0

  return (
    <div className="kpi-strip">
      <div className="kpi-card">
        <div className="kpi-label">Total Trades</div>
        <div className="kpi-value"><Odometer value={kpis.total_trades} format={int} /></div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Reconciled</div>
        <div className="kpi-value accent"><Odometer value={kpis.reconciled} format={int} /></div>
        <div className="kpi-sub">{reconciledPct}% of book</div>
      </div>
      <div className={`kpi-card ${breaks > 0 ? 'alarm' : ''}`}>
        <div className="kpi-label">Breaks</div>
        <div className={`kpi-value ${breaks > 0 ? 'alarm' : 'accent'}`}><Odometer value={breaks} format={int} /></div>
      </div>
      <div className={`kpi-card ${breakRate > 0 ? 'alarm' : ''}`}>
        <div className="kpi-label">Break Rate</div>
        <div className={`kpi-value ${breakRate > 0 ? 'alarm' : 'accent'}`}><Odometer value={breakRate} format={pct} duration={500} /></div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Pending</div>
        <div className="kpi-value"><Odometer value={kpis.pending} format={int} /></div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">Total Notional</div>
        <div className="kpi-value"><Odometer value={kpis.total_notional} format={money} /></div>
      </div>
      <div className={`kpi-card ${(kpis.breaking_notional ?? 0) > 0 ? 'alarm' : ''}`}>
        <div className="kpi-label">Breaking Notional</div>
        <div className={`kpi-value ${(kpis.breaking_notional ?? 0) > 0 ? 'alarm' : 'accent'}`}>
          <Odometer value={kpis.breaking_notional} format={money} />
        </div>
      </div>
      <div className="kpi-card">
        <div className="kpi-label">STP Rate</div>
        <div className="kpi-value accent"><Odometer value={kpis.stp_pct} format={pct} duration={500} /></div>
      </div>
    </div>
  )
}
