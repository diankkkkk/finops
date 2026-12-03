import React, { useState, useEffect, useMemo, useCallback } from 'react';
import { AS_OF_DATE } from './data/mockData';
import {
  fetchBreaks, fetchTrend, fetchCapital, fetchFsm,
  transitionBreak, resetDemo,
} from './data/api';
import { useActor, actorRole, actorLimit, findUser, formatLimit } from './data/actor';
import ExecutiveSummary from './components/ExecutiveSummary';
import BreaksTable from './components/BreaksTable';
import Charts from './components/Charts';
import BreakDetail from './components/BreakDetail';
import CounterpartyView from './components/CounterpartyView';
import CapitalImpact from './components/CapitalImpact';
import Uploads from './components/Uploads';
// Workflow tab removed (replaced by Uploads as the operational entry point)

const TABS = ['Overview', 'Breaks', 'Counterparties', 'Capital Impact', 'Uploads'];

export default function App() {
  const { actor, setActor, users, usersLoading } = useActor();
  const me = findUser(users, actor);

  const [activeTab, setActiveTab] = useState('Overview');
  const [selectedBreak, setSelectedBreak] = useState(null);
  const [selectedCounterparty, setSelectedCounterparty] = useState(null);
  const [typeFilter, setTypeFilter] = useState('All');

  const [breaks, setBreaks] = useState([]);
  const [trend, setTrend] = useState([]);
  const [capital, setCapital] = useState(null);
  const [fsm, setFsm] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  const reloadBreaks = useCallback(async () => setBreaks(await fetchBreaks()), []);

  useEffect(() => {
    (async () => {
      try {
        const [b, t, c, f] = await Promise.all([fetchBreaks(), fetchTrend(), fetchCapital(), fetchFsm()]);
        setBreaks(b); setTrend(t); setCapital(c); setFsm(f);
      } catch (e) {
        setError(e.message);
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const stats = useMemo(() => {
    const TERMINAL = ['Closed', 'False Positive', 'Auto-Resolved (Data Corrected)'];
    const open = breaks.filter(b => !TERMINAL.includes(b.state));
    const resolved = breaks.filter(b => TERMINAL.includes(b.state));
    const inflated = open.reduce((s, b) => s + (b.rwa_excess || 0), 0);
    const released = resolved.reduce((s, b) => s + (b.rwa_excess || 0), 0);
    return {
      totalBreaks: breaks.length,
      openBreaks: open.length,
      inflatedRWA: inflated,           // capital trapped RIGHT NOW (open breaks)
      releasedToDate: released,         // capital already recovered (terminal-state breaks)
      totalRWAExcess: inflated,         // kept for back-compat; identical to inflatedRWA
      potentialRelease: inflated,       // resolving all open breaks releases this much
      resolvedCount: resolved.length,
      criticalCount: open.filter(b => b.severity === 'Critical').length,
      slaBreachedCount: open.filter(b => b.sla_breached).length,
      needsReviewCount: breaks.filter(b => b.state === 'Resolution Proposed').length,
    };
  }, [breaks]);

  const handleTransition = async (breakId, body) => {
    await transitionBreak(breakId, { ...body, actor });
    await reloadBreaks();
  };

  const handleCounterpartyDrill = (cpName) => {
    setSelectedCounterparty(cpName);
    setActiveTab('Counterparties');
  };

  const [resetting, setResetting] = useState(false);
  const [resetMsg, setResetMsg] = useState(null);
  const handleResetDemo = async () => {
    if (!window.confirm(
      'Reset the demo to its original starting point?\n\n' +
      'This reverses every applied fix, clears all workflow history (assignments, ' +
      'proposals, approvals, comments) and re-runs detection so all breaks return as Open. ' +
      'Golden config and reference data are untouched. Use this to re-show the demo to a fresh audience.'
    )) return;
    setResetting(true); setResetMsg(null);
    try {
      const res = await resetDemo(actor);
      // Full reload of every dataset so the whole UI reflects the reset.
      const [b, t, c, f] = await Promise.all([fetchBreaks(), fetchTrend(), fetchCapital(), fetchFsm()]);
      setBreaks(b); setTrend(t); setCapital(c); setFsm(f);
      setSelectedBreak(null); setSelectedCounterparty(null);
      setTypeFilter('All'); setActiveTab('Overview');
      setResetMsg(`Demo reset — ${res?.detection?.breaks_detected ?? b.length} breaks restored to Open.`);
    } catch (e) {
      setResetMsg(`Reset failed: ${e.message}`);
    } finally {
      setResetting(false);
    }
  };

  return (
    <div className="app">
      <header className="header">
        <div className="header-left">
          <div className="logo">
            <svg width="34" height="34" viewBox="0 0 32 32" fill="none">
              <rect width="32" height="32" rx="8" fill="#ffffff" fillOpacity="0.12" stroke="#ffffff" strokeOpacity="0.35"/>
              <path d="M8 16L14 22L24 10" stroke="#ffffff" strokeWidth="3" strokeLinecap="round" strokeLinejoin="round"/>
            </svg>
          </div>
          <div>
            <h1 className="header-title">Agentic Controller Workbench</h1>
            <p className="header-subtitle">CFO Office &middot; GL &harr; Risk System Reconciliation</p>
          </div>
        </div>
        <div className="header-right">
          <div className="acting-as">
            <span className="acting-label">Acting as</span>
            {usersLoading ? (
              <span className="muted" style={{ fontSize: 12 }}>Loading users…</span>
            ) : (
              <select value={actor || ''} onChange={e => setActor(e.target.value)} className="actor-select">
                {users.map(u => (
                  <option key={u.email} value={u.display_name}>
                    {u.display_name} — {u.team || u.role}
                  </option>
                ))}
              </select>
            )}
          </div>
          <span className="header-badge live">{loading ? 'Loading' : error ? 'Error' : 'Live'}</span>
          <span className="header-date">As of {AS_OF_DATE} &middot; COB</span>
        </div>
      </header>

      {error && (
        <div className="error-banner">
          <strong>Backend error:</strong> {error}
        </div>
      )}

      {loading ? (
        <div className="loading">Loading breaks from Unity Catalog + Lakebase…</div>
      ) : (
        <>
          {capital && <ExecutiveSummary stats={stats} capital={capital} />}

          <nav className="tabs">
            {TABS.map(tab => (
              <button
                key={tab}
                className={`tab ${activeTab === tab ? 'active' : ''}`}
                onClick={() => { setActiveTab(tab); setSelectedBreak(null); setSelectedCounterparty(null); }}
              >
                {tab}
                {tab === 'Breaks' && (
                  <>
                    <span className="tab-count">{breaks.length}</span>
                    {stats.needsReviewCount > 0 && (
                      <span className="tab-count review-badge">{stats.needsReviewCount} to review</span>
                    )}
                  </>
                )}
                {tab === 'Counterparties' && (
                  <span className="tab-count">{new Set(breaks.map(b => b.counterparty)).size}</span>
                )}
              </button>
            ))}
          </nav>

          <main className="main">
            {activeTab === 'Overview' && !selectedBreak && (
              <Charts breaks={breaks} trend={trend} />
            )}

            {activeTab === 'Breaks' && (
              selectedBreak ? (
                <BreakDetail
                  brk={breaks.find(b => b.break_id === selectedBreak.break_id) || selectedBreak}
                  fsm={fsm}
                  capital={capital}
                  actor={actor}
                  actorRole={actorRole(actor, users)}
                  actorLimit={actorLimit(actor, users)}
                  users={users}
                  onBack={() => setSelectedBreak(null)}
                  onTransition={handleTransition}
                  onReload={reloadBreaks}
                  onCounterpartyClick={handleCounterpartyDrill}
                />
              ) : (
                <BreaksTable
                  breaks={breaks}
                  onSelect={setSelectedBreak}
                  onCounterpartyClick={handleCounterpartyDrill}
                  typeFilter={typeFilter}
                  setTypeFilter={setTypeFilter}
                />
              )
            )}

            {activeTab === 'Counterparties' && (
              <CounterpartyView
                breaks={breaks}
                selected={selectedCounterparty}
                onSelect={setSelectedCounterparty}
                onBreakSelect={(b) => { setSelectedBreak(b); setActiveTab('Breaks'); }}
              />
            )}

            {activeTab === 'Capital Impact' && capital && (
              <CapitalImpact breaks={breaks} capital={capital} />
            )}

            {activeTab === 'Uploads' && <Uploads actor={actor} />}
          </main>

          <footer className="app-footer">
            <div className="app-footer-info">
              <span className="app-footer-title">Demo controls</span>
              <span className="app-footer-sub">
                Reset restores the original breaks and clears all workflow history so the demo can be run again for a new audience.
              </span>
              {resetMsg && <span className="app-footer-msg">{resetMsg}</span>}
            </div>
            <button className="btn btn-secondary reset-demo-btn" onClick={handleResetDemo} disabled={resetting}>
              {resetting ? 'Resetting…' : '↺ Reset demo to starting point'}
            </button>
          </footer>
        </>
      )}
    </div>
  );
}

// Two personas: analyst and lead (Lead Controller). Maps role → chip styling.
export function roleCode(roleLabel) {
  const r = (roleLabel || '').toLowerCase();
  if (r === 'lead' || r.includes('lead') || r.includes('controller')) return 'lead';
  return 'analyst';
}

function RoleBadge({ role }) {
  const code = roleCode(role);
  const label = code === 'lead' ? 'Lead Controller' : 'Analyst';
  return <span className={`role-chip role-${code}`} title={role}>{label}</span>;
}
