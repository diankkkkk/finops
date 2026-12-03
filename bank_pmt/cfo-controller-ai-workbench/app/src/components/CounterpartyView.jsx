import React, { useMemo, useState } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Cell,
  ResponsiveContainer, PieChart, Pie, LabelList, Treemap, Legend,
} from 'recharts';
import { formatGBP, BREAK_TYPE_META } from '../data/mockData';

const STATE_BADGE_CLASS = {
  'Open': 'state-open', 'Investigating': 'state-investigating', 'On Hold': 'state-hold',
  'Resolution Proposed': 'state-proposed', 'Approved': 'state-approved',
  'Applied': 'state-applied', 'Verified': 'state-verified', 'Closed': 'state-closed',
  'Escalated': 'state-escalated', 'False Positive': 'state-false',
  'Auto-Resolved (Data Corrected)': 'state-auto-resolved',
};

const STRIP_PATTERNS = [/^Secured:\s*/i, /^CRM haircut:\s*/i, /^LEI:\s*/i];
function tidyValue(v) {
  if (v == null || v === '') return '—';
  let s = String(v);
  for (const p of STRIP_PATTERNS) s = s.replace(p, '');
  if (s.length > 42) s = s.slice(0, 40) + '…';
  return s;
}
function MismatchPair({ gl, risk }) {
  return (
    <div className="mm-pair">
      <div className="mm-row mm-gl"><span className="mm-tag">GL</span><span className="mm-val">{tidyValue(gl)}</span></div>
      <div className="mm-row mm-risk"><span className="mm-tag">Risk</span><span className="mm-val">{tidyValue(risk)}</span></div>
    </div>
  );
}

function CustomTooltip({ active, payload, label }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="chart-tooltip">
      <p className="chart-tooltip-label">{label}</p>
      {payload.map((p, i) => (
        <p key={i} style={{ color: p.color }}>
          {p.name}: {typeof p.value === 'number' && p.value > 10000 ? formatGBP(p.value) : p.value}
        </p>
      ))}
    </div>
  );
}

export default function CounterpartyView({ breaks, selected, onSelect, onBreakSelect }) {
  const [search, setSearch] = useState('');

  const counterparties = useMemo(() => {
    const map = {};
    breaks.forEach(b => {
      if (!map[b.counterparty]) {
        map[b.counterparty] = {
          name: b.counterparty, lei: b.lei, sector: b.sector, country: b.country,
          breaks: [], total_excess: 0, total_notional: 0, types: new Set(),
          critical: 0, open: 0, byType: {},
        };
      }
      const e = map[b.counterparty];
      e.breaks.push(b);
      e.total_excess += b.rwa_excess || 0;
      e.total_notional += b.notional_gbp || 0;
      e.types.add(b.break_type);
      e.byType[b.break_type] = (e.byType[b.break_type] || 0) + (b.rwa_excess || 0);
      if (b.severity === 'Critical') e.critical += 1;
      if (!['Closed', 'False Positive', 'Auto-Resolved (Data Corrected)'].includes(b.state || b.status)) e.open += 1;
    });
    return Object.values(map)
      .map(c => ({ ...c, types: [...c.types] }))
      .sort((a, b) => b.total_excess - a.total_excess);
  }, [breaks]);

  const filtered = useMemo(() => {
    if (!search.trim()) return counterparties;
    const q = search.trim().toLowerCase();
    return counterparties.filter(c =>
      c.name.toLowerCase().includes(q) ||
      (c.lei || '').toLowerCase().includes(q) ||
      (c.sector || '').toLowerCase().includes(q) ||
      (c.country || '').toLowerCase().includes(q)
    );
  }, [counterparties, search]);

  const active = selected ? counterparties.find(c => c.name === selected) : null;

  // ============== DETAIL VIEW ==============
  if (active) {
    // Charts for the detail view
    const byTypeData = Object.entries(active.byType)
      .filter(([_, v]) => v > 0)
      .map(([type, value]) => ({
        name: BREAK_TYPE_META[type]?.short || type,
        value,
        color: BREAK_TYPE_META[type]?.color || '#94a3b8',
      }))
      .sort((a, b) => b.value - a.value);

    const byAssetData = [...active.breaks]
      .sort((a, b) => b.rwa_excess - a.rwa_excess)
      .slice(0, 10)
      .map(b => ({
        asset: b.asset_id,
        rwa: b.rwa_excess,
        color: BREAK_TYPE_META[b.break_type]?.color || '#94a3b8',
        type: b.break_type,
      }));

    return (
      <div className="cp-view">
        <button className="back-btn" onClick={() => onSelect(null)}>&larr; Back to counterparties</button>

        <div className="cp-header">
          <div>
            <h2 className="cp-title">{active.name}</h2>
            <p className="cp-meta">
              <span className="mono">LEI: {active.lei}</span> &middot; {active.sector} &middot; {active.country}
            </p>
          </div>
          <div className="cp-stats">
            <div className="cp-stat"><span className="cp-stat-label">Total Breaks</span><span className="cp-stat-value">{active.breaks.length}</span></div>
            <div className="cp-stat"><span className="cp-stat-label">Open</span><span className="cp-stat-value">{active.open}</span></div>
            <div className="cp-stat"><span className="cp-stat-label">Critical</span><span className="cp-stat-value">{active.critical}</span></div>
            <div className="cp-stat"><span className="cp-stat-label">RWA Excess</span><span className="cp-stat-value release-value">{formatGBP(active.total_excess)}</span></div>
            <div className="cp-stat"><span className="cp-stat-label">Notional</span><span className="cp-stat-value">{formatGBP(active.total_notional)}</span></div>
          </div>
        </div>

        {/* Charts row */}
        <div className="cp-charts">
          <div className="chart-card">
            <h3 className="chart-title">RWA Excess by break type</h3>
            <ResponsiveContainer width="100%" height={240}>
              <PieChart>
                <Pie data={byTypeData} dataKey="value" nameKey="name" cx="50%" cy="50%"
                     innerRadius={50} outerRadius={88}
                     label={({ name, value, percent }) => `${name} ${(percent*100).toFixed(0)}%`}>
                  {byTypeData.map((d, i) => <Cell key={i} fill={d.color} />)}
                </Pie>
                <Tooltip formatter={(v) => formatGBP(v)} />
              </PieChart>
            </ResponsiveContainer>
          </div>

          <div className="chart-card chart-wide">
            <h3 className="chart-title">Top assets by RWA excess</h3>
            <ResponsiveContainer width="100%" height={240}>
              <BarChart data={byAssetData} layout="vertical" margin={{ top: 5, right: 20, left: 20, bottom: 5 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis type="number" tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(v)} />
                <YAxis type="category" dataKey="asset" tick={{ fill: '#475569', fontSize: 11 }} width={80} />
                <Tooltip content={<CustomTooltip />} />
                <Bar dataKey="rwa" radius={[0, 4, 4, 0]}>
                  {byAssetData.map((d, i) => <Cell key={i} fill={d.color} />)}
                  <LabelList dataKey="rwa" position="right" formatter={(v) => formatGBP(v)} style={{ fontSize: 10, fill: '#334155', fontWeight: 600 }} />
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="cp-breaks">
          <h3 className="section-title">Breaks for {active.name}</h3>
          <div className="table-wrapper">
            <table className="breaks-table">
              <thead>
                <tr>
                  <th>ID</th><th>Asset</th><th>Type</th>
                  <th>Mismatch (GL &rarr; Risk)</th>
                  <th>RWA Excess</th><th>Severity</th><th>Aging</th><th>Status</th>
                </tr>
              </thead>
              <tbody>
                {active.breaks.map(b => {
                  const meta = BREAK_TYPE_META[b.break_type] || { color: '#94a3b8', label: b.break_type, short: b.break_type };
                  return (
                    <tr
                      key={b.break_id}
                      className={`break-row clickable ${(b.severity||'').toLowerCase()}-row`}
                      onClick={() => onBreakSelect(b)}
                      title="Open break detail"
                    >
                      <td className="mono">{b.break_id}</td>
                      <td className="mono">{b.asset_id}</td>
                      <td><span className="type-badge" style={{ background: `${meta.color}22`, color: meta.color }}>{meta.label}</span></td>
                      <td className="mismatch-cell">
                        <MismatchPair gl={b.gl_value} risk={b.risk_value} />
                      </td>
                      <td className="money">{formatGBP(b.rwa_excess)}</td>
                      <td><span className={`severity-badge ${(b.severity||'').toLowerCase()}`}>{b.severity}</span></td>
                      <td><span className={`aging-pill ${b.sla_breached ? 'breach' : ''}`}>{b.days_outstanding}d / {b.sla_days}d</span></td>
                      <td><span className={`state-badge ${STATE_BADGE_CLASS[b.state || b.status] || 'state-open'}`}>{b.state || b.status}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    );
  }

  // ============== LIST VIEW ==============
  const totalCps = counterparties.length;
  const totalExcess = counterparties.reduce((s, c) => s + c.total_excess, 0);
  const top5Excess = counterparties.slice(0, 5).reduce((s, c) => s + c.total_excess, 0);
  const top5Pct = totalExcess > 0 ? (top5Excess / totalExcess) * 100 : 0;
  const totalCritical = counterparties.reduce((s, c) => s + c.critical, 0);

  // Top 10 counterparties stacked by break type
  const allBreakTypes = Object.keys(BREAK_TYPE_META);
  const top10Stacked = counterparties.slice(0, 10).map(c => {
    const row = { name: c.name.length > 18 ? c.name.slice(0, 16) + '…' : c.name };
    allBreakTypes.forEach(t => { row[t] = c.byType[t] || 0; });
    row._total = c.total_excess;
    return row;
  });

  // Sector treemap data
  const bySector = {};
  counterparties.forEach(c => {
    if (!bySector[c.sector]) bySector[c.sector] = { name: c.sector, size: 0, count: 0 };
    bySector[c.sector].size += c.total_excess;
    bySector[c.sector].count += 1;
  });
  const sectorTree = Object.values(bySector).filter(s => s.size > 0).sort((a, b) => b.size - a.size);

  return (
    <div className="cp-view">
      <div className="breaks-header">
        <h2 className="section-title">Counterparty Exposure Breakdown</h2>
        <input
          type="text"
          placeholder="Search name, LEI, sector, country..."
          value={search}
          onChange={e => setSearch(e.target.value)}
          className="filter-search"
          style={{ maxWidth: 360 }}
        />
      </div>

      {/* KPIs */}
      <div className="cp-kpis">
        <div className="cp-kpi">
          <span className="cp-kpi-label">Counterparties with breaks</span>
          <span className="cp-kpi-value">{totalCps}</span>
        </div>
        <div className="cp-kpi">
          <span className="cp-kpi-label">Total RWA excess</span>
          <span className="cp-kpi-value release-value">{formatGBP(totalExcess)}</span>
        </div>
        <div className="cp-kpi">
          <span className="cp-kpi-label">Top-5 concentration</span>
          <span className="cp-kpi-value">{top5Pct.toFixed(0)}%</span>
        </div>
        <div className="cp-kpi">
          <span className="cp-kpi-label">Critical breaks</span>
          <span className="cp-kpi-value" style={{ color: '#ef4444' }}>{totalCritical}</span>
        </div>
      </div>

      {/* Charts row */}
      <div className="cp-charts">
        <div className="chart-card chart-wide">
          <h3 className="chart-title">Top 10 counterparties by RWA excess</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={top10Stacked} layout="vertical" margin={{ top: 5, right: 30, left: 30, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(v)} />
              <YAxis type="category" dataKey="name" tick={{ fill: '#475569', fontSize: 11 }} width={130} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: 11 }} />
              {allBreakTypes.map(t => (
                <Bar key={t} dataKey={t} name={BREAK_TYPE_META[t].short} stackId="a" fill={BREAK_TYPE_META[t].color} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-card">
          <h3 className="chart-title">RWA excess by sector</h3>
          <ResponsiveContainer width="100%" height={300}>
            <Treemap
              data={sectorTree}
              dataKey="size"
              ratio={4/3}
              stroke="#fff"
              fill="#3b82f6"
              content={<SectorTreemapNode />}
            />
          </ResponsiveContainer>
        </div>
      </div>

      {/* Cards grid */}
      <div className="cp-grid">
        {filtered.map(c => (
          <button key={c.name} className="cp-card" onClick={() => onSelect(c.name)}>
            <div className="cp-card-head">
              <div>
                <div className="cp-card-name">{c.name}</div>
                <div className="cp-card-meta">{c.sector} &middot; {c.country}</div>
              </div>
              {c.critical > 0 && <span className="severity-badge critical">{c.critical} critical</span>}
            </div>
            <div className="cp-card-lei mono">{c.lei}</div>
            <div className="cp-card-metrics">
              <div>
                <span className="cp-metric-label">RWA Excess</span>
                <span className="cp-metric-value release-value">{formatGBP(c.total_excess)}</span>
              </div>
              <div>
                <span className="cp-metric-label">Notional</span>
                <span className="cp-metric-value">{formatGBP(c.total_notional)}</span>
              </div>
              <div>
                <span className="cp-metric-label">Open / Total</span>
                <span className="cp-metric-value">{c.open} / {c.breaks.length}</span>
              </div>
            </div>
            <div className="cp-card-types">
              {c.types.map(t => {
                const meta = BREAK_TYPE_META[t] || { color: '#94a3b8', short: t };
                return <span key={t} className="cp-type-chip" style={{ background: `${meta.color}22`, color: meta.color }}>{meta.short}</span>;
              })}
            </div>
          </button>
        ))}
      </div>
    </div>
  );
}

const SECTOR_COLORS = ['#3b82f6', '#8b5cf6', '#10b981', '#f59e0b', '#ec4899', '#06b6d4', '#14b8a6', '#ef4444', '#6366f1'];
function SectorTreemapNode({ x, y, width, height, index, name, size }) {
  if (width < 1 || height < 1) return null;
  const color = SECTOR_COLORS[index % SECTOR_COLORS.length];
  const showLabel = width > 60 && height > 28;
  return (
    <g>
      <rect x={x} y={y} width={width} height={height} fill={color} stroke="#fff" strokeWidth={2} />
      {showLabel && (
        <>
          <text x={x + 8} y={y + 18} fill="#fff" fontSize={12} fontWeight={600}>{name}</text>
          <text x={x + 8} y={y + 34} fill="rgba(255,255,255,0.85)" fontSize={11}>{formatGBP(size)}</text>
        </>
      )}
    </g>
  );
}
