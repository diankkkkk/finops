import React, { useState, useMemo } from 'react';
import { formatGBP, BREAK_TYPE_META } from '../data/mockData';

const ALL_TYPES = Object.keys(BREAK_TYPE_META);

function downloadCSV(rows, filename) {
  if (!rows.length) return;
  const cols = ['break_id', 'asset_id', 'counterparty', 'lei', 'sector', 'country', 'booking_entity', 'book', 'break_type', 'gl_value', 'risk_value', 'notional_gbp', 'rwa_current', 'rwa_correct', 'rwa_excess', 'severity', 'state', 'assignee', 'reviewer', 'approver', 'root_cause', 'external_ticket_ref', 'detected_date', 'days_outstanding', 'sla_days', 'sla_breached'];
  const header = cols.join(',');
  const body = rows.map(r => cols.map(c => {
    const v = r[c];
    if (v == null) return '';
    const s = String(v).replace(/"/g, '""');
    return /[,"\n]/.test(s) ? `"${s}"` : s;
  }).join(',')).join('\n');
  const csv = `${header}\n${body}`;
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url; a.download = filename;
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

const STATE_BADGE_CLASS = {
  'Open':                'state-open',
  'Investigating':       'state-investigating',
  'On Hold':             'state-hold',
  'Resolution Proposed': 'state-proposed',
  'Approved':            'state-approved',
  'Applied':             'state-applied',
  'Verified':            'state-verified',
  'Closed':              'state-closed',
  'Escalated':           'state-escalated',
  'False Positive':      'state-false',
  'Auto-Resolved (Data Corrected)': 'state-auto-resolved',
};


const STATE_OPTIONS = ['All', 'Open', 'Investigating', 'On Hold', 'Resolution Proposed', 'Approved', 'Applied', 'Verified', 'Closed', 'Escalated', 'False Positive'];

export default function BreaksTable({ breaks, onSelect, onCounterpartyClick, typeFilter, setTypeFilter }) {
  const [sortField, setSortField] = useState('rwa_excess');
  const [sortDir, setSortDir] = useState('desc');
  const [stateFilter, setStateFilter] = useState('All');
  const [severityFilter, setSeverityFilter] = useState('All');
  const [sectorFilter, setSectorFilter] = useState('All');
  const [countryFilter, setCountryFilter] = useState('All');
  const [bookFilter, setBookFilter] = useState('All');
  const [slaFilter, setSlaFilter] = useState('All');
  const [needsReviewOnly, setNeedsReviewOnly] = useState(false);
  const [search, setSearch] = useState('');

  const sectors = useMemo(() => ['All', ...new Set(breaks.map(b => b.sector))], [breaks]);
  const countries = useMemo(() => ['All', ...new Set(breaks.map(b => b.country))], [breaks]);

  const handleSort = (field) => {
    if (sortField === field) setSortDir(d => d === 'asc' ? 'desc' : 'asc');
    else { setSortField(field); setSortDir('desc'); }
  };

  const typeCounts = useMemo(() => {
    const counts = { All: breaks.length };
    ALL_TYPES.forEach(t => counts[t] = breaks.filter(b => b.break_type === t).length);
    return counts;
  }, [breaks]);

  const filtered = useMemo(() => {
    let result = breaks;
    if (typeFilter !== 'All') result = result.filter(b => b.break_type === typeFilter);
    if (stateFilter !== 'All') result = result.filter(b => (b.state || b.status) === stateFilter);
    if (severityFilter !== 'All') result = result.filter(b => b.severity === severityFilter);
    if (sectorFilter !== 'All') result = result.filter(b => b.sector === sectorFilter);
    if (countryFilter !== 'All') result = result.filter(b => b.country === countryFilter);
    if (bookFilter !== 'All') result = result.filter(b => b.book === bookFilter);
    if (slaFilter === 'Breached') result = result.filter(b => b.sla_breached);
    if (slaFilter === 'Within SLA') result = result.filter(b => !b.sla_breached);
    if (needsReviewOnly) result = result.filter(b => (b.state || b.status) === 'Resolution Proposed');
    if (search.trim()) {
      const q = search.trim().toLowerCase();
      result = result.filter(b =>
        b.break_id.toLowerCase().includes(q) ||
        b.asset_id.toLowerCase().includes(q) ||
        b.counterparty.toLowerCase().includes(q) ||
        (b.lei && b.lei.toLowerCase().includes(q)) ||
        (b.assignee && b.assignee.toLowerCase().includes(q))
      );
    }
    result = [...result].sort((a, b) => {
      const av = a[sortField], bv = b[sortField];
      if (typeof av === 'number') return sortDir === 'asc' ? av - bv : bv - av;
      return sortDir === 'asc' ? String(av ?? '').localeCompare(String(bv ?? '')) : String(bv ?? '').localeCompare(String(av ?? ''));
    });
    return result;
  }, [breaks, typeFilter, stateFilter, severityFilter, sectorFilter, countryFilter, bookFilter, slaFilter, needsReviewOnly, search, sortField, sortDir]);

  const needsReviewCount = useMemo(() => breaks.filter(b => (b.state || b.status) === 'Resolution Proposed').length, [breaks]);

  const SortIcon = ({ field }) => (
    <span className="sort-icon">
      {sortField === field ? (sortDir === 'asc' ? ' ▲' : ' ▼') : ' ▽'}
    </span>
  );

  const resetFilters = () => {
    setTypeFilter('All'); setStateFilter('All'); setSeverityFilter('All');
    setSectorFilter('All'); setCountryFilter('All'); setBookFilter('All');
    setSlaFilter('All'); setNeedsReviewOnly(false); setSearch('');
  };

  return (
    <div className="breaks-section">
      <div className="breaks-header">
        <h2 className="section-title">Reconciliation Breaks</h2>
        <div className="breaks-header-actions">
          {needsReviewCount > 0 && (
            <button
              className={`secondary-btn ${needsReviewOnly ? 'active-filter' : ''}`}
              onClick={() => setNeedsReviewOnly(v => !v)}
            >
              {needsReviewOnly ? '✓ ' : ''}Needs review ({needsReviewCount})
            </button>
          )}
          <button className="secondary-btn" onClick={resetFilters}>Reset filters</button>
          <button className="secondary-btn" onClick={() => downloadCSV(filtered, `breaks_${new Date().toISOString().slice(0, 10)}.csv`)}>
            &darr; Export CSV
          </button>
        </div>
      </div>

      <div className="type-chips">
        <button
          className={`type-chip ${typeFilter === 'All' ? 'active' : ''}`}
          onClick={() => setTypeFilter('All')}
        >
          All <span className="chip-count">{typeCounts.All}</span>
        </button>
        {ALL_TYPES.map(t => {
          const meta = BREAK_TYPE_META[t];
          const active = typeFilter === t;
          return (
            <button
              key={t}
              className={`type-chip ${active ? 'active' : ''}`}
              onClick={() => setTypeFilter(t)}
            >
              <span className="type-dot" style={{ background: meta.color }} />
              {meta.label} <span className="chip-count">{typeCounts[t]}</span>
            </button>
          );
        })}
      </div>

      <div className="filter-row">
        <label className="filter-field filter-field-search">
          <span className="filter-label">Search</span>
          <input
            type="text"
            placeholder="Break ID, asset, counterparty, LEI, assignee..."
            value={search}
            onChange={e => setSearch(e.target.value)}
            className="filter-search"
          />
        </label>
        <label className="filter-field">
          <span className="filter-label">Workflow state</span>
          <select value={stateFilter} onChange={e => setStateFilter(e.target.value)} className="filter-select">
            {STATE_OPTIONS.map(s => <option key={s}>{s}</option>)}
          </select>
        </label>
        <label className="filter-field">
          <span className="filter-label">Severity</span>
          <select value={severityFilter} onChange={e => setSeverityFilter(e.target.value)} className="filter-select">
            <option>All</option><option>Critical</option><option>High</option><option>Medium</option>
          </select>
        </label>
        <label className="filter-field">
          <span className="filter-label">Sector</span>
          <select value={sectorFilter} onChange={e => setSectorFilter(e.target.value)} className="filter-select">
            {sectors.map(s => <option key={s}>{s}</option>)}
          </select>
        </label>
        <label className="filter-field">
          <span className="filter-label">Country</span>
          <select value={countryFilter} onChange={e => setCountryFilter(e.target.value)} className="filter-select">
            {countries.map(c => <option key={c}>{c}</option>)}
          </select>
        </label>
        <label className="filter-field">
          <span className="filter-label">Book</span>
          <select value={bookFilter} onChange={e => setBookFilter(e.target.value)} className="filter-select">
            <option>All</option><option>Banking</option><option>Trading</option>
          </select>
        </label>
        <label className="filter-field">
          <span className="filter-label">SLA status</span>
          <select value={slaFilter} onChange={e => setSlaFilter(e.target.value)} className="filter-select">
            <option>All</option><option>Breached</option><option>Within SLA</option>
          </select>
        </label>
        <span className="result-count">{filtered.length} breaks</span>
      </div>

      <div className="table-wrapper">
        <table className="breaks-table">
          <thead>
            <tr>
              <th onClick={() => handleSort('break_id')}>ID <SortIcon field="break_id" /></th>
              <th onClick={() => handleSort('asset_id')}>Asset <SortIcon field="asset_id" /></th>
              <th onClick={() => handleSort('counterparty')}>Counterparty <SortIcon field="counterparty" /></th>
              <th onClick={() => handleSort('break_type')}>Type <SortIcon field="break_type" /></th>
              <th>Mismatch (GL &rarr; Risk)</th>
              <th onClick={() => handleSort('rwa_excess')}>RWA Excess <SortIcon field="rwa_excess" /></th>
              <th onClick={() => handleSort('severity')}>Severity <SortIcon field="severity" /></th>
              <th onClick={() => handleSort('days_outstanding')}>Aging <SortIcon field="days_outstanding" /></th>
              <th>Assignee</th>
              <th onClick={() => handleSort('state')}>State <SortIcon field="state" /></th>
            </tr>
          </thead>
          <tbody>
            {filtered.map(b => {
              const meta = BREAK_TYPE_META[b.break_type];
              return (
                <tr
                  key={b.break_id}
                  className={`break-row clickable ${b.severity.toLowerCase()}-row`}
                  onClick={() => onSelect(b)}
                  title="Open break detail"
                >
                  <td className="mono">{b.break_id}</td>
                  <td className="mono">{b.asset_id}</td>
                  <td>
                    <button
                      className="cp-link"
                      onClick={(e) => { e.stopPropagation(); onCounterpartyClick(b.counterparty); }}
                    >
                      {b.counterparty}
                    </button>
                  </td>
                  <td>
                    <span className={`type-badge ${b.break_type.toLowerCase()}`}>
                      {meta.label}
                    </span>
                  </td>
                  <td className="mismatch-cell">
                    <MismatchPair gl={b.gl_value} risk={b.risk_value} />
                  </td>
                  <td className="money">{formatGBP(b.rwa_excess)}</td>
                  <td><span className={`severity-badge ${b.severity.toLowerCase()}`}>{b.severity}</span></td>
                  <td>
                    <span className={`aging-pill ${b.sla_breached ? 'breach' : ''}`}>
                      {b.days_outstanding}d / {b.sla_days}d
                    </span>
                  </td>
                  <td className="assignee-cell">{b.assignee || <span className="unassigned">—</span>}</td>
                  <td>
                    <span className={`state-badge ${STATE_BADGE_CLASS[b.state || b.status] || 'state-open'}`}>
                      {b.state || b.status}
                    </span>
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </div>
  );
}

// Strips the per-break-type noise prefixes so the column reads cleanly across
// rows. The break-type badge in the same row already conveys the context.
const STRIP_PATTERNS = [
  /^Secured:\s*/i,           // COLLATERAL_GAP GL value
  /^CRM haircut:\s*/i,       // CRM_INELIGIBLE
  /^LEI:\s*/i,               // LEI_MAPPING_GAP
];
function tidyValue(v) {
  if (v == null || v === '') return '—';
  let s = String(v);
  for (const p of STRIP_PATTERNS) s = s.replace(p, '');
  // Truncate long LEIs / collateral refs for the table; full text is in detail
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
