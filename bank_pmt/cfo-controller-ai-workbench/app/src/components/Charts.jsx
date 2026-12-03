import React from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  LineChart, Line, ResponsiveContainer, Cell, PieChart, Pie,
  ComposedChart, LabelList
} from 'recharts';
import { formatGBP, BREAK_TYPE_META } from '../data/mockData';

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

const COUNTRY_NAMES = { GB: 'United Kingdom', US: 'United States', FR: 'France', DE: 'Germany', JP: 'Japan', KR: 'South Korea', AU: 'Australia', IT: 'Italy', ES: 'Spain' };

export default function Charts({ breaks: allBreaks, trend }) {
  // Charts focus on OPEN (non-terminal) breaks — terminal breaks have had their RWA excess released
  // and shouldn't be counted as "trapped capital" any more.
  const TERMINAL = ['Closed', 'False Positive', 'Auto-Resolved (Data Corrected)'];
  const breaks = (allBreaks || []).filter(b => !TERMINAL.includes(b.state));

  // RWA by break type
  const byType = Object.entries(
    breaks.reduce((acc, b) => {
      acc[b.break_type] = (acc[b.break_type] || 0) + b.rwa_excess;
      return acc;
    }, {})
  )
    .map(([type, value]) => ({ type: BREAK_TYPE_META[type].label, value, color: BREAK_TYPE_META[type].color }))
    .sort((a, b) => b.value - a.value);

  // Severity distribution
  const bySeverity = Object.entries(
    breaks.reduce((acc, b) => {
      acc[b.severity] = (acc[b.severity] || 0) + 1;
      return acc;
    }, {})
  ).map(([name, value]) => ({
    name, value,
    color: name === 'Critical' ? '#f0736a' : name === 'High' ? '#e7b24d' : '#7f8ea3'
  }));

  // Geographic breakdown
  const byCountry = Object.entries(
    breaks.reduce((acc, b) => {
      acc[b.country] = acc[b.country] || { breaks: 0, rwa: 0 };
      acc[b.country].breaks += 1;
      acc[b.country].rwa += b.rwa_excess;
      return acc;
    }, {})
  ).map(([c, v]) => ({ country: c, label: COUNTRY_NAMES[c] || c, ...v }))
   .sort((a, b) => b.rwa - a.rwa);

  // Sector breakdown
  const sectorMap = {};
  breaks.forEach(b => {
    if (!sectorMap[b.sector]) sectorMap[b.sector] = { sector: b.sector };
    sectorMap[b.sector][b.break_type] = (sectorMap[b.sector][b.break_type] || 0) + b.rwa_excess;
  });
  const bySector = Object.values(sectorMap)
    .map(s => ({ ...s, total: Object.keys(BREAK_TYPE_META).reduce((sum, t) => sum + (s[t] || 0), 0) }))
    .sort((a, b) => b.total - a.total)
    .slice(0, 8);

  // Waterfall: incremental contribution to RWA excess by break type
  // (baseline £284bn dwarfs everything visually, so we keep it as context, not as a bar)
  const baseline = 284_000_000_000;
  const waterfall = [];
  let running = 0;
  ['COLLATERAL_GAP', 'FX_MISMATCH', 'MISCLASSIFICATION', 'CRM_INELIGIBLE', 'MATURITY_MISMATCH', 'LEI_MAPPING_GAP'].forEach(t => {
    const excess = breaks.filter(b => b.break_type === t).reduce((s, b) => s + b.rwa_excess, 0);
    if (excess <= 0) return;
    waterfall.push({
      name: BREAK_TYPE_META[t].label,
      base: running,                    // invisible base for "floating" effect
      excess,                            // visible coloured delta
      runningEnd: running + excess,
      color: BREAK_TYPE_META[t].color,
      type: 'excess',
    });
    running += excess;
  });
  const totalExcess = running;
  // Final summary bar
  waterfall.push({
    name: 'Total Excess',
    base: 0,
    excess: totalExcess,
    runningEnd: totalExcess,
    color: '#3ccfd4',
    type: 'total',
  });
  const inflationPct = totalExcess / baseline * 100;

  // Top 10 by RWA impact
  const top10 = [...breaks].sort((a, b) => b.rwa_excess - a.rwa_excess).slice(0, 10);

  // Trend
  const trendFormatted = trend.map(t => ({
    ...t,
    total: t.collateral + t.fx + t.misclass + (t.crm || 0) + (t.maturity || 0) + (t.lei || 0),
    rwa_excess_m: Math.round(t.total_rwa_excess / 1000000),
  }));

  return (
    <div className="charts-section">
      {/* Row 1: waterfall + break-type bar */}
      <div className="charts-row row-2-1">
        <div className="chart-card chart-wide">
          <h3 className="chart-title">RWA Excess Waterfall &middot; Contribution by break type</h3>
          <p className="chart-caption">Total: <strong>{formatGBP(totalExcess)}</strong> ({inflationPct.toFixed(2)}% of £284bn baseline)</p>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={waterfall} margin={{ top: 30, right: 20, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="name" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(v)} />
              <Tooltip
                cursor={{ fill: 'rgba(148,163,184,0.08)' }}
                content={({ active, payload, label }) => {
                  if (!active || !payload?.length) return null;
                  const d = payload[0].payload;
                  return (
                    <div className="chart-tooltip">
                      <p className="chart-tooltip-label">{label}</p>
                      <p style={{ color: d.color }}>
                        {d.type === 'total' ? 'Total RWA excess: ' : 'Contribution: '}
                        <strong>{formatGBP(d.excess)}</strong>
                      </p>
                      {d.type !== 'total' && (
                        <p style={{ color: '#64748b', fontSize: 11 }}>
                          Running total: {formatGBP(d.runningEnd)}
                        </p>
                      )}
                    </div>
                  );
                }}
              />
              {/* Invisible base creates the "floating" waterfall effect */}
              <Bar dataKey="base" stackId="a" fill="transparent" />
              <Bar dataKey="excess" stackId="a" radius={[4, 4, 0, 0]}>
                {waterfall.map((entry, i) => (
                  <Cell key={i} fill={entry.color} />
                ))}
                <LabelList
                  dataKey="excess"
                  position="top"
                  formatter={(v) => formatGBP(v)}
                  style={{ fontSize: 10, fill: '#1f2937', fontWeight: 600 }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-card">
          <h3 className="chart-title">RWA Excess by Break Type</h3>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={byType} margin={{ top: 10, right: 20, left: 10, bottom: 5 }} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis type="number" tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(v)} />
              <YAxis dataKey="type" type="category" tick={{ fill: '#475569', fontSize: 11 }} width={150} />
              <Tooltip content={<CustomTooltip />} />
              <Bar dataKey="value" name="RWA Excess" radius={[0, 4, 4, 0]}>
                {byType.map((entry, i) => (<Cell key={i} fill={entry.color} />))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Row 2: trend + geographic */}
      <div className="charts-row">
        <div className="chart-card">
          <h3 className="chart-title">Break Trend (6 Months)</h3>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={trendFormatted} margin={{ top: 10, right: 20, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="month" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis yAxisId="left" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis yAxisId="right" orientation="right" tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => `£${v}m`} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ color: '#475569', fontSize: 11 }} />
              <Line yAxisId="left" type="monotone" dataKey="collateral" stroke="#3987e5" name="Collateral" strokeWidth={2} />
              <Line yAxisId="left" type="monotone" dataKey="fx" stroke="#d95926" name="FX" strokeWidth={2} />
              <Line yAxisId="left" type="monotone" dataKey="misclass" stroke="#199e70" name="Misclass" strokeWidth={2} />
              <Line yAxisId="left" type="monotone" dataKey="crm" stroke="#c98500" name="CRM" strokeWidth={2} />
              <Line yAxisId="left" type="monotone" dataKey="maturity" stroke="#d55181" name="Maturity" strokeWidth={2} />
              <Line yAxisId="left" type="monotone" dataKey="lei" stroke="#4aa35e" name="LEI" strokeWidth={2} />
              <Line yAxisId="right" type="monotone" dataKey="rwa_excess_m" stroke="#3ccfd4" name="RWA Excess (£m)" strokeWidth={2} strokeDasharray="5 5" />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-card">
          <h3 className="chart-title">RWA Excess by Country</h3>
          <ResponsiveContainer width="100%" height={280}>
            <ComposedChart data={byCountry} margin={{ top: 10, right: 20, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="country" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis yAxisId="left" tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(v)} />
              <YAxis yAxisId="right" orientation="right" tick={{ fill: '#475569', fontSize: 11 }} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ color: '#475569', fontSize: 11 }} />
              <Bar yAxisId="left" dataKey="rwa" name="RWA Excess" fill="#3987e5" radius={[4, 4, 0, 0]} />
              <Line yAxisId="right" dataKey="breaks" name="# Breaks" stroke="#e7b24d" strokeWidth={2} />
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Row 3: severity + sector */}
      <div className="charts-row row-1-2">
        <div className="chart-card chart-small">
          <h3 className="chart-title">Severity Distribution</h3>
          <ResponsiveContainer width="100%" height={240}>
            <PieChart>
              <Pie data={bySeverity} cx="50%" cy="50%" outerRadius={80} dataKey="value" nameKey="name" label={({ name, value }) => `${name}: ${value}`}>
                {bySeverity.map((entry, i) => (<Cell key={i} fill={entry.color} />))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-card chart-wide">
          <h3 className="chart-title">RWA Excess by Sector &middot; Stacked by Break Type</h3>
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={bySector} margin={{ top: 10, right: 20, left: 20, bottom: 5 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis dataKey="sector" tick={{ fill: '#475569', fontSize: 11 }} />
              <YAxis tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(v)} />
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ color: '#475569', fontSize: 11 }} />
              {Object.entries(BREAK_TYPE_META).map(([t, meta]) => (
                <Bar key={t} dataKey={t} name={meta.label} stackId="a" fill={meta.color} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>

      {/* Row 4: top 10 */}
      <div className="charts-row single">
        <div className="chart-card chart-full">
          <h3 className="chart-title">Top 10 Breaks by RWA Impact</h3>
          <div className="top10-table">
            <table>
              <thead>
                <tr>
                  <th>Rank</th>
                  <th>Asset ID</th>
                  <th>Counterparty</th>
                  <th>Type</th>
                  <th>Country</th>
                  <th>Book</th>
                  <th>RWA Excess</th>
                  <th>Severity</th>
                  <th>Status</th>
                </tr>
              </thead>
              <tbody>
                {top10.map((b, i) => {
                  const meta = BREAK_TYPE_META[b.break_type];
                  return (
                    <tr key={b.break_id}>
                      <td>{i + 1}</td>
                      <td className="mono">{b.asset_id}</td>
                      <td>{b.counterparty}</td>
                      <td><span className={`type-badge ${b.break_type.toLowerCase()}`}>{meta.label}</span></td>
                      <td>{b.country}</td>
                      <td>{b.book}</td>
                      <td className="money">{formatGBP(b.rwa_excess)}</td>
                      <td><span className={`severity-badge ${b.severity.toLowerCase()}`}>{b.severity}</span></td>
                      <td><span className={`status-badge ${b.status.toLowerCase().replace(/ /g, '-')}`}>{b.status}</span></td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
