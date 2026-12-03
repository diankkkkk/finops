import React from 'react';
import { formatGBP } from '../data/mockData';

function pct(n) { return `${(n * 100).toFixed(2)}%`; }

export default function ExecutiveSummary({ stats, capital }) {
  const resolutionRate = stats.totalBreaks > 0
    ? Math.round((stats.resolvedCount / stats.totalBreaks) * 100)
    : 0;

  // RWA is currently inflated by the open breaks only — resolved breaks are no longer inflating it.
  const rwaWithOpenBreaks = capital.rwa_baseline_clean_gbp + stats.inflatedRWA;
  const cet1Current = capital.cet1_capital_gbp / rwaWithOpenBreaks;
  // Releasing the *remaining* inflated RWA = resolving every open break
  const cet1PostResolution = capital.cet1_capital_gbp / (rwaWithOpenBreaks - stats.inflatedRWA);
  const cet1UpliftBps = Math.round((cet1PostResolution - cet1Current) * 10000);

  return (
    <div className="summary-grid summary-grid-5">
      <div className="summary-card">
        <div className="summary-icon open-icon">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"/>
            <line x1="12" y1="9" x2="12" y2="13"/><line x1="12" y1="17" x2="12.01" y2="17"/>
          </svg>
        </div>
        <div className="summary-content">
          <span className="summary-label">Open Breaks</span>
          <span className="summary-value">{stats.openBreaks}</span>
          <span className="summary-sub">
            {stats.criticalCount} critical &middot; {stats.slaBreachedCount} SLA breach
          </span>
        </div>
      </div>

      <div className="summary-card highlight">
        <div className="summary-icon excess-icon">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="22 12 18 12 15 21 9 3 6 12 2 12"/>
          </svg>
        </div>
        <div className="summary-content">
          <span className="summary-label" title="Capital trapped right now: sum of RWA excess across all OPEN breaks. Resolving them all returns this much to CET1.">
            Inflated RWA (open)
          </span>
          <span className="summary-value release-value">{formatGBP(stats.inflatedRWA)}</span>
          <span className="summary-sub">capital trapped right now</span>
        </div>
      </div>

      <div className="summary-card">
        <div className="summary-icon resolved-icon">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <polyline points="20 6 9 17 4 12"/>
          </svg>
        </div>
        <div className="summary-content">
          <span className="summary-label" title="Capital already recovered: sum of RWA excess across breaks already closed or auto-resolved.">
            Released to date
          </span>
          <span className="summary-value">{formatGBP(stats.releasedToDate)}</span>
          <span className="summary-sub">{stats.resolvedCount} breaks resolved</span>
        </div>
      </div>

      <div className="summary-card cet1-card">
        <div className="summary-icon cet1-icon">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/>
          </svg>
        </div>
        <div className="summary-content">
          <span className="summary-label">CET1 Uplift if all resolved</span>
          <span className="summary-value cet1-value">+{cet1UpliftBps} bps</span>
          <span className="summary-sub">
            {pct(cet1Current)} &rarr; {pct(cet1PostResolution)}
          </span>
        </div>
      </div>

      <div className="summary-card">
        <div className="summary-icon resolved-icon">
          <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2">
            <path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>
          </svg>
        </div>
        <div className="summary-content">
          <span className="summary-label">Resolution Rate</span>
          <span className="summary-value">{resolutionRate}%</span>
          <span className="summary-sub">{stats.resolvedCount} of {stats.totalBreaks} resolved</span>
        </div>
      </div>
    </div>
  );
}
