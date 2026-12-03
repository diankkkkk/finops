import React, { useState, useMemo } from 'react';
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, ResponsiveContainer, Cell, LabelList
} from 'recharts';
import { formatGBP, BREAK_TYPE_META } from '../data/mockData';

const TYPES = Object.keys(BREAK_TYPE_META);

function pct(n) { return `${(n * 100).toFixed(2)}%`; }

export default function CapitalImpact({ breaks, capital }) {
  // Toggle per type: include in "resolution" simulation
  const [resolveToggles, setResolveToggles] = useState(
    TYPES.reduce((a, t) => ({ ...a, [t]: true }), {})
  );

  const data = useMemo(() => {
    const excessByType = {};
    const countByType = {};
    TYPES.forEach(t => {
      const subset = breaks.filter(b => b.break_type === t && b.status !== 'Resolved');
      excessByType[t] = subset.reduce((s, b) => s + b.rwa_excess, 0);
      countByType[t] = subset.length;
    });
    const totalOpenExcess = Object.values(excessByType).reduce((a, b) => a + b, 0);
    const selectedRelease = TYPES.filter(t => resolveToggles[t]).reduce((s, t) => s + excessByType[t], 0);
    const rwaToday = capital.rwa_baseline_clean_gbp + totalOpenExcess;
    const rwaAfter = rwaToday - selectedRelease;

    const cet1Today = capital.cet1_capital_gbp / rwaToday;
    const cet1After = capital.cet1_capital_gbp / rwaAfter;
    const upliftBps = Math.round((cet1After - cet1Today) * 10000);

    // Build waterfall bars: today RWA -> subtract each selected type -> resulting RWA
    const waterfall = [{ name: 'RWA Today', value: rwaToday, kind: 'start' }];
    let running = rwaToday;
    TYPES.forEach(t => {
      if (resolveToggles[t] && excessByType[t] > 0) {
        running -= excessByType[t];
        waterfall.push({
          name: BREAK_TYPE_META[t].short,
          value: -excessByType[t],
          running,
          kind: 'reduction',
          color: BREAK_TYPE_META[t].color,
        });
      }
    });
    waterfall.push({ name: 'RWA Post-Fix', value: rwaAfter, kind: 'end' });

    return {
      excessByType, countByType, totalOpenExcess, selectedRelease,
      rwaToday, rwaAfter, cet1Today, cet1After, upliftBps, waterfall,
    };
  }, [breaks, resolveToggles, capital]);

  const regBufferBps = Math.round((data.cet1After - capital.cet1_regulatory_minimum) * 10000);
  const targetDistanceBps = Math.round((capital.cet1_target_ratio - data.cet1After) * 10000);

  return (
    <div className="capital-view">
      {/* Headline cards */}
      <div className="capital-headline">
        <div className="capital-card">
          <span className="capital-label">CET1 Ratio &mdash; Today</span>
          <span className="capital-value">{pct(data.cet1Today)}</span>
          <span className="capital-sub">Reported RWA: {formatGBP(data.rwaToday)}</span>
        </div>
        <div className="capital-arrow">
          <svg width="32" height="32" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <line x1="5" y1="12" x2="19" y2="12" /><polyline points="12 5 19 12 12 19" />
          </svg>
        </div>
        <div className="capital-card highlight">
          <span className="capital-label">CET1 Ratio &mdash; Post-Resolution</span>
          <span className="capital-value release-value">{pct(data.cet1After)}</span>
          <span className="capital-sub">+{data.upliftBps} bps uplift</span>
        </div>
        <div className="capital-card">
          <span className="capital-label">Capital Freed Up</span>
          <span className="capital-value">{formatGBP(data.selectedRelease)}</span>
          <span className="capital-sub">RWA reduction on selected fixes</span>
        </div>
        <div className="capital-card">
          <span className="capital-label">Distance to Target</span>
          <span className={`capital-value ${targetDistanceBps > 0 ? 'bad' : 'good'}`}>
            {targetDistanceBps > 0 ? `-${targetDistanceBps}` : `+${-targetDistanceBps}`} bps
          </span>
          <span className="capital-sub">Target {pct(capital.cet1_target_ratio)} &middot; Min {pct(capital.cet1_regulatory_minimum)}</span>
        </div>
      </div>

      {/* Waterfall */}
      <div className="chart-card capital-waterfall">
        <h3 className="chart-title">RWA Waterfall &middot; Resolution Simulation</h3>
        <ResponsiveContainer width="100%" height={340}>
          <BarChart data={data.waterfall} margin={{ top: 30, right: 20, left: 20, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
            <XAxis dataKey="name" tick={{ fill: '#475569', fontSize: 11 }} />
            <YAxis tick={{ fill: '#475569', fontSize: 11 }} tickFormatter={v => formatGBP(Math.abs(v))} />
            <Tooltip
              formatter={(v) => formatGBP(Math.abs(v))}
              contentStyle={{ background: '#ffffff', border: '1px solid #cbd5e1', borderRadius: 8, color: '#0f172a' }}
              labelStyle={{ color: '#0f172a', fontWeight: 600 }}
            />
            <Bar dataKey="value" radius={[4, 4, 0, 0]}>
              {data.waterfall.map((entry, i) => (
                <Cell
                  key={i}
                  fill={entry.kind === 'start' ? '#ef4444' : entry.kind === 'end' ? '#10b981' : entry.color}
                />
              ))}
              <LabelList dataKey="value" position="top" formatter={(v) => formatGBP(Math.abs(v))} style={{ fontSize: 10, fill: '#475569' }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </div>

      {/* Toggle panel */}
      <div className="chart-card">
        <h3 className="chart-title">Which break types to resolve?</h3>
        <div className="toggle-grid">
          {TYPES.map(t => {
            const meta = BREAK_TYPE_META[t];
            const on = resolveToggles[t];
            const excess = data.excessByType[t];
            const count = data.countByType[t];
            return (
              <button
                key={t}
                className={`toggle-card ${on ? 'on' : ''}`}
                style={on ? { borderColor: meta.color, background: `${meta.color}12` } : {}}
                onClick={() => setResolveToggles(prev => ({ ...prev, [t]: !prev[t] }))}
              >
                <div className="toggle-head">
                  <span className="toggle-dot" style={{ background: meta.color }} />
                  <span className="toggle-name">{meta.label}</span>
                  <span className="toggle-state">{on ? '✓ Resolving' : 'Paused'}</span>
                </div>
                <div className="toggle-metrics">
                  <span>{count} open breaks</span>
                  <span className="money">{formatGBP(excess)}</span>
                </div>
              </button>
            );
          })}
        </div>
      </div>

      {/* Regulatory context */}
      <div className="chart-card">
        <h3 className="chart-title">Regulatory context</h3>
        <div className="reg-bars">
          <RegBar label="Regulatory minimum" ratio={capital.cet1_regulatory_minimum} color="#64748b" />
          <RegBar label="Management target" ratio={capital.cet1_target_ratio} color="#3b82f6" />
          <RegBar label="Today (with breaks)" ratio={data.cet1Today} color="#ef4444" />
          <RegBar label="Post-resolution" ratio={data.cet1After} color="#10b981" />
        </div>
        <p className="capital-footnote">
          +{Math.round((data.cet1After - data.cet1Today) * 10000)} bps headroom &middot; {formatGBP(data.selectedRelease)} RWA released on selected fixes
        </p>
      </div>
    </div>
  );
}

function RegBar({ label, ratio, color }) {
  const maxRatio = 0.17;
  const width = Math.min(100, (ratio / maxRatio) * 100);
  return (
    <div className="reg-bar-row">
      <span className="reg-bar-label">{label}</span>
      <div className="reg-bar-track">
        <div className="reg-bar-fill" style={{ width: `${width}%`, background: color }}>
          <span className="reg-bar-value">{(ratio * 100).toFixed(2)}%</span>
        </div>
      </div>
    </div>
  );
}
