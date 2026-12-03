import React, { useState } from 'react';

const PHASES = [
  { id: 'detect', label: 'Detect', icon: 'scan' },
  { id: 'triage', label: 'Triage', icon: 'filter' },
  { id: 'investigate', label: 'Investigate', icon: 'search' },
  { id: 'resolve', label: 'Resolve', icon: 'fix' },
  { id: 'confirm', label: 'Confirm & Release', icon: 'check' },
];

const BREAK_TYPES = [
  {
    id: 'collateral',
    label: 'Collateral Gaps',
    color: 'var(--red)',
    bgColor: 'rgba(239, 68, 68, 0.08)',
    borderColor: 'rgba(239, 68, 68, 0.25)',
    detection: {
      title: 'How it\'s detected',
      gl: 'Loan CL-0042, secured, collateral COL-0042 = \u00a385m',
      risk: 'Loan CL-0042, NO collateral record',
      rule: 'GL.collateral_id IS NOT NULL AND Risk.collateral_id IS NULL',
      impact: 'Risk weight jumps from 35% (secured mortgage) to 100% (unsecured). On \u00a385m exposure = \u00a355.3m excess RWA',
    },
    rootCauses: [
      'Collateral setup delayed in risk system',
      'Manual entry errors during loan restructuring',
      'Failed overnight batch feed from Collateral Management System',
      'Collateral pledged in GL but risk system mapping broken',
    ],
    resolution: [
      'Verify collateral exists in Collateral Management System (CMS)',
      'If exists in CMS \u2192 fix data feed to push to risk system',
      'If not in CMS \u2192 escalate to lending team to confirm security',
      'Update risk system \u2192 RWA recalculated in next overnight run',
    ],
  },
  {
    id: 'fx',
    label: 'FX Rate Mismatches',
    color: 'var(--amber)',
    bgColor: 'rgba(245, 158, 11, 0.08)',
    borderColor: 'rgba(245, 158, 11, 0.25)',
    detection: {
      title: 'How it\'s detected',
      gl: 'EUR exposure, FX rate 0.8573 (ECB fixing, 10 Apr)',
      risk: 'EUR exposure, FX rate 0.8341 (Bloomberg, 7 Apr)',
      rule: 'GL.fx_rate \u2260 Risk.fx_rate OR GL.fx_rate_date \u2260 Risk.fx_rate_date',
      impact: 'Exposure differs: \u20ac150m \u00d7 0.8573 = \u00a3128.6m (GL) vs \u20ac150m \u00d7 0.8341 = \u00a3125.1m (Risk). RWA variance follows.',
    },
    rootCauses: [
      'Different rate sources (ECB vs Bloomberg vs internal treasury)',
      'Different snapshot dates (T+0 vs T-1 vs T-2)',
      'Timezone cutoff differences between London and global books',
      'Stale rates caused by bank holiday calendar misalignment',
    ],
    resolution: [
      'Identify the authoritative FX rate source per bank policy (typically ECB daily fixing)',
      'Check if date mismatch is a holiday calendar issue',
      'Standardise: align both systems to same source + same COB cut',
      'Long-term: implement single golden source for FX rates across all systems',
    ],
  },
  {
    id: 'misclass',
    label: 'Misclassifications',
    color: 'var(--purple)',
    bgColor: 'rgba(139, 92, 246, 0.08)',
    borderColor: 'rgba(139, 92, 246, 0.25)',
    detection: {
      title: 'How it\'s detected',
      gl: 'HM Treasury bond \u2192 Sovereign (0% risk weight)',
      risk: 'HM Treasury bond \u2192 Corporate (100% risk weight)',
      rule: 'GL.risk_category \u2260 Risk.risk_category',
      impact: 'On \u00a3200m sovereign bond: 0% vs 100% risk weight = \u00a3200m excess RWA',
    },
    rootCauses: [
      'Counterparty master data not synced between GL and risk',
      'New counterparty defaulted to "Corporate" in risk system',
      'Regulatory reclassification not propagated to all systems',
      'Merger/acquisition changed entity classification but risk system not updated',
    ],
    resolution: [
      'Pull counterparty master data from both systems and compare',
      'Verify correct CRR Article 112 exposure class against entity documentation',
      'Update the incorrect system\'s counterparty classification',
      'Validate risk weight recalculates correctly in next run',
    ],
  },
  {
    id: 'crm',
    label: 'CRM Ineligibility',
    color: '#ec4899',
    bgColor: 'rgba(236, 72, 153, 0.08)',
    borderColor: 'rgba(236, 72, 153, 0.25)',
    detection: {
      title: 'How it\'s detected',
      gl: 'Collateral haircut: 25% (currency mismatch, CRR Art 224)',
      risk: 'Collateral haircut: 0% applied',
      rule: 'CRM eligibility engine flags FX / maturity / concentration / volatility mismatch',
      impact: 'On £120m exposure with collateral: missing 25% haircut leaves £30m of exposure under-weighted, producing incorrect RWA relief.',
    },
    rootCauses: [
      'CRM eligibility engine rules out of sync with CRR amendments',
      'Collateral currency/maturity attributes missing or stale in risk feed',
      'Concentration limits on equity collateral not tracked in risk system',
      'New collateral types (e.g., sustainability-linked bonds) not yet classified',
    ],
    resolution: [
      'Re-run CRM eligibility checks against live collateral master data',
      'Apply correct haircut per CRR Articles 197, 207, and 224',
      'Update eligibility ruleset in risk system and reconcile against Collateral Management System',
      'Document override with 2-tier sign-off where eligibility remains contested',
    ],
  },
  {
    id: 'maturity',
    label: 'Maturity Mismatch',
    color: '#06b6d4',
    bgColor: 'rgba(6, 182, 212, 0.08)',
    borderColor: 'rgba(6, 182, 212, 0.25)',
    detection: {
      title: 'How it\'s detected',
      gl: 'Residual maturity 4.2y → IRB M-factor 1.68',
      risk: 'Residual maturity 2.5y → IRB M-factor 1.00',
      rule: '|GL.maturity_years − Risk.maturity_years| > 0.25y',
      impact: 'Different M-factor changes the IRB risk-weight function output; on £100m corporate exposure at 100% base RW this can move RWA by £30–60m.',
    },
    rootCauses: [
      'Amortising loans with revised schedules not re-fed into risk system',
      'Behavioural prepayment assumptions differ between GL and risk',
      'Rollover / extension booked in GL but not reflected in risk feed',
      'Maturity field uses contractual vs effective basis inconsistently',
    ],
    resolution: [
      'Identify source of truth for residual maturity (typically facility master data)',
      'Rebuild risk-system feed from facility master with consistent amortisation + prepayment logic',
      'Apply CRR Art 162 M-factor capped between 1 and 5 years',
      'Back-test recalculated RWA against GL IRB outputs before release',
    ],
  },
  {
    id: 'lei',
    label: 'LEI / Large-Exposure',
    color: '#14b8a6',
    bgColor: 'rgba(20, 184, 166, 0.08)',
    borderColor: 'rgba(20, 184, 166, 0.25)',
    detection: {
      title: 'How it\'s detected',
      gl: 'BP PLC → LEI 213800LBQA1Y9L22JB70',
      risk: 'BP PLC → LEI 213800LBQA1Y9L22JB73 (alias)',
      rule: 'GL.lei ≠ Risk.lei for same legal entity name / group',
      impact: 'Exposures not aggregated for CRR Art 395 large-exposure reporting. 25% CET1 single-obligor limit (~£10.3bn) at risk of breach, triggering PRA variance filing.',
    },
    rootCauses: [
      'Merger/acquisition created new legal entity; LEI not cascaded to all systems',
      'Onboarding assigned different counterparty IDs per booking entity',
      'Manual LEI entry errors on low-volume counterparties',
      'Parent/subsidiary consolidation rules differ between GL and risk large-exposure engine',
    ],
    resolution: [
      'Pull GLEIF golden-source LEI for the legal entity',
      'Map both counterparty IDs to the authoritative LEI',
      'Rebuild large-exposure aggregation view with corrected group hierarchy',
      'File CRR Art 395 variance note with PRA if limit breach exceeds 10% of CET1',
    ],
  },
];

function PhaseIcon({ type }) {
  const icons = {
    scan: <><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/><line x1="11" y1="8" x2="11" y2="14"/><line x1="8" y1="11" x2="14" y2="11"/></>,
    filter: <><polygon points="22 3 2 3 10 12.46 10 19 14 21 14 12.46 22 3"/></>,
    search: <><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></>,
    fix: <><path d="M14.7 6.3a1 1 0 000 1.4l1.6 1.6a1 1 0 001.4 0l3.77-3.77a6 6 0 01-7.94 7.94l-6.91 6.91a2.12 2.12 0 01-3-3l6.91-6.91a6 6 0 017.94-7.94l-3.76 3.76z"/></>,
    check: <><path d="M22 11.08V12a10 10 0 11-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></>,
  };
  return (
    <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
      {icons[type]}
    </svg>
  );
}

export default function Workflow() {
  const [activePhase, setActivePhase] = useState('detect');
  const [expandedType, setExpandedType] = useState('collateral');

  return (
    <div className="workflow-section">
      {/* Phase Timeline */}
      <div className="wf-card wf-full">
        <h3 className="wf-card-title">Reconciliation Workflow</h3>
        <p className="wf-card-desc">End-to-end process from automated detection to RWA capital release</p>

        <div className="wf-timeline">
          {PHASES.map((phase, i) => (
            <div key={phase.id} className="wf-timeline-item">
              <button
                className={`wf-phase-btn ${activePhase === phase.id ? 'active' : ''}`}
                onClick={() => setActivePhase(phase.id)}
              >
                <div className="wf-phase-icon"><PhaseIcon type={phase.icon} /></div>
                <span className="wf-phase-label">{phase.label}</span>
              </button>
              {i < PHASES.length - 1 && <div className="wf-connector" />}
            </div>
          ))}
        </div>

        {/* Phase Details */}
        <div className="wf-phase-detail">
          {activePhase === 'detect' && (
            <div className="wf-phase-content">
              <div className="wf-phase-header">
                <h4>Phase 1: Automated Detection</h4>
                <span className="wf-phase-timing">Daily, T+1 COB</span>
              </div>
              <div className="wf-flow">
                <div className="wf-flow-node source">GL Extract<span>Overnight batch</span></div>
                <div className="wf-flow-arrow">&darr;</div>
                <div className="wf-flow-node process">
                  Join on asset_id
                  <span>Compare: collateral, FX rates, risk categories, notional (&#177;0.5% tolerance)</span>
                </div>
                <div className="wf-flow-arrow">&darr;</div>
                <div className="wf-flow-node source">Risk Extract<span>Overnight batch</span></div>
                <div className="wf-flow-arrow" style={{gridColumn: '2'}}>&darr;</div>
                <div className="wf-flow-node result" style={{gridColumn: '2'}}>
                  Generate BREAKS
                  <span>Calculate RWA impact per break, assign severity</span>
                </div>
              </div>
              <div className="wf-flow-linear">
                <div className="wf-flow-step">
                  <div className="wf-step-num">1</div>
                  <div className="wf-step-text">
                    <strong>Extract</strong>
                    <p>GL and Risk system overnight batch extracts land in staging tables</p>
                  </div>
                </div>
                <div className="wf-flow-step">
                  <div className="wf-step-num">2</div>
                  <div className="wf-step-text">
                    <strong>Match</strong>
                    <p>Join GL and Risk positions on asset_id to create paired records</p>
                  </div>
                </div>
                <div className="wf-flow-step">
                  <div className="wf-step-num">3</div>
                  <div className="wf-step-text">
                    <strong>Compare</strong>
                    <p>Check collateral linkage, FX rate/date, risk category, and notional within &#177;0.5% tolerance</p>
                  </div>
                </div>
                <div className="wf-flow-step">
                  <div className="wf-step-num">4</div>
                  <div className="wf-step-text">
                    <strong>Quantify</strong>
                    <p>For each break, compute RWA under current (incorrect) state vs correct state. Difference = excess RWA.</p>
                  </div>
                </div>
                <div className="wf-flow-step">
                  <div className="wf-step-num">5</div>
                  <div className="wf-step-text">
                    <strong>Classify</strong>
                    <p>Assign severity: Critical (&gt;&#163;50m), High (&gt;&#163;20m), Medium (&lt;&#163;20m)</p>
                  </div>
                </div>
              </div>
            </div>
          )}

          {activePhase === 'triage' && (
            <div className="wf-phase-content">
              <div className="wf-phase-header">
                <h4>Phase 2: Triage &amp; Prioritise</h4>
                <span className="wf-phase-timing">Morning, Controllers team</span>
              </div>
              <div className="wf-triage-grid">
                <div className="wf-triage-card critical">
                  <div className="wf-triage-severity">Critical</div>
                  <div className="wf-triage-rule">RWA excess &gt; &#163;50m</div>
                  <div className="wf-triage-action">Escalate to Head of Controllers same day</div>
                  <div className="wf-triage-sla">SLA: Same business day</div>
                </div>
                <div className="wf-triage-card high">
                  <div className="wf-triage-severity">High</div>
                  <div className="wf-triage-rule">RWA excess &#163;20m&ndash;&#163;50m</div>
                  <div className="wf-triage-action">Assign to senior analyst for investigation</div>
                  <div className="wf-triage-sla">SLA: 48 hours</div>
                </div>
                <div className="wf-triage-card medium">
                  <div className="wf-triage-severity">Medium</div>
                  <div className="wf-triage-rule">RWA excess &lt; &#163;20m</div>
                  <div className="wf-triage-action">Batch into weekly remediation cycle</div>
                  <div className="wf-triage-sla">SLA: 5 business days</div>
                </div>
              </div>
              <p className="wf-note">Controllers review the dashboard each morning and assign breaks to analysts based on severity and break type expertise.</p>
            </div>
          )}

          {activePhase === 'investigate' && (
            <div className="wf-phase-content">
              <div className="wf-phase-header">
                <h4>Phase 3: Investigate</h4>
                <span className="wf-phase-timing">Analyst-led, per SLA</span>
              </div>
              <p className="wf-intro">Investigation steps vary by break type. Select a break type below to see the specific workflow.</p>
              <div className="wf-type-tabs">
                {BREAK_TYPES.map(bt => (
                  <button
                    key={bt.id}
                    className={`wf-type-tab ${expandedType === bt.id ? 'active' : ''}`}
                    style={expandedType === bt.id ? { borderColor: bt.color, color: bt.color, background: bt.bgColor } : {}}
                    onClick={() => setExpandedType(bt.id)}
                  >
                    {bt.label}
                  </button>
                ))}
              </div>
              {BREAK_TYPES.filter(bt => bt.id === expandedType).map(bt => (
                <div key={bt.id} className="wf-type-detail" style={{ borderColor: bt.borderColor }}>
                  {/* Detection */}
                  <div className="wf-detect-box">
                    <h5 style={{ color: bt.color }}>{bt.detection.title}</h5>
                    <div className="wf-comparison">
                      <div className="wf-comp-side gl">
                        <span className="wf-comp-label">General Ledger</span>
                        <span className="wf-comp-value">{bt.detection.gl}</span>
                      </div>
                      <div className="wf-comp-vs">vs</div>
                      <div className="wf-comp-side risk">
                        <span className="wf-comp-label">Risk System</span>
                        <span className="wf-comp-value">{bt.detection.risk}</span>
                      </div>
                    </div>
                    <div className="wf-rule">
                      <strong>Detection rule:</strong> <code>{bt.detection.rule}</code>
                    </div>
                    <div className="wf-impact-text" style={{ color: bt.color }}>
                      {bt.detection.impact}
                    </div>
                  </div>

                  {/* Root Causes */}
                  <div className="wf-section">
                    <h5>Common Root Causes</h5>
                    <ul className="wf-list">
                      {bt.rootCauses.map((rc, i) => <li key={i}>{rc}</li>)}
                    </ul>
                  </div>

                  {/* Resolution Steps */}
                  <div className="wf-section">
                    <h5>Resolution Steps</h5>
                    <ol className="wf-steps-list">
                      {bt.resolution.map((step, i) => (
                        <li key={i}>
                          <div className="wf-res-step">
                            <span className="wf-res-num" style={{ background: bt.bgColor, color: bt.color, borderColor: bt.borderColor }}>{i + 1}</span>
                            <span>{step}</span>
                          </div>
                        </li>
                      ))}
                    </ol>
                  </div>
                </div>
              ))}
            </div>
          )}

          {activePhase === 'resolve' && (
            <div className="wf-phase-content">
              <div className="wf-phase-header">
                <h4>Phase 4: Resolve in Source System</h4>
                <span className="wf-phase-timing">Analyst + System Owner</span>
              </div>
              <div className="wf-resolve-grid">
                <div className="wf-resolve-step">
                  <div className="wf-resolve-icon" style={{ background: 'var(--red-dim)', color: 'var(--red)' }}>1</div>
                  <h5>Identify Root System</h5>
                  <p>Determine which system holds the incorrect data. Usually the risk system needs updating, but sometimes GL is wrong.</p>
                </div>
                <div className="wf-resolve-step">
                  <div className="wf-resolve-icon" style={{ background: 'var(--amber-dim)', color: 'var(--amber)' }}>2</div>
                  <h5>Apply Correction</h5>
                  <p>Update the source system: link collateral, correct FX source configuration, or reclassify the counterparty/asset.</p>
                </div>
                <div className="wf-resolve-step">
                  <div className="wf-resolve-icon" style={{ background: 'var(--purple-dim)', color: 'var(--purple)' }}>3</div>
                  <h5>Verify Propagation</h5>
                  <p>Confirm the fix propagates through downstream systems. Check that the overnight batch picks up the change.</p>
                </div>
                <div className="wf-resolve-step">
                  <div className="wf-resolve-icon" style={{ background: 'var(--green-dim)', color: 'var(--green)' }}>4</div>
                  <h5>Mark Resolved</h5>
                  <p>Update break status to "Resolved" in the dashboard with audit trail (who, when, what action taken).</p>
                </div>
              </div>
            </div>
          )}

          {activePhase === 'confirm' && (
            <div className="wf-phase-content">
              <div className="wf-phase-header">
                <h4>Phase 5: Confirm &amp; Release Capital</h4>
                <span className="wf-phase-timing">T+2 after resolution</span>
              </div>
              <div className="wf-confirm-flow">
                <div className="wf-confirm-step">
                  <div className="wf-confirm-dot done" />
                  <div>
                    <strong>Break resolved in source system</strong>
                    <p>Correction applied, data feed confirmed</p>
                  </div>
                </div>
                <div className="wf-confirm-line" />
                <div className="wf-confirm-step">
                  <div className="wf-confirm-dot done" />
                  <div>
                    <strong>Overnight batch re-runs (T+1)</strong>
                    <p>GL and Risk extracts refreshed with corrected data</p>
                  </div>
                </div>
                <div className="wf-confirm-line" />
                <div className="wf-confirm-step">
                  <div className="wf-confirm-dot done" />
                  <div>
                    <strong>Reconciliation confirms break cleared</strong>
                    <p>Automated detection no longer flags this asset as a break</p>
                  </div>
                </div>
                <div className="wf-confirm-line" />
                <div className="wf-confirm-step">
                  <div className="wf-confirm-dot highlight" />
                  <div>
                    <strong>RWA reduction flows into capital reporting</strong>
                    <p>Freed-up RWA reflected in CET1 ratio calculation and regulatory returns</p>
                  </div>
                </div>
                <div className="wf-confirm-line" />
                <div className="wf-confirm-step">
                  <div className="wf-confirm-dot done" />
                  <div>
                    <strong>Break archived with full audit trail</strong>
                    <p>Who detected, who investigated, who resolved, what changed, RWA impact released</p>
                  </div>
                </div>
              </div>
              <div className="wf-outcome-card">
                <h5>Outcome</h5>
                <p>Each resolved break directly reduces artificially inflated RWA, improving the bank's capital efficiency without any change to the underlying risk position. This frees up capital that can be redeployed into lending or used to meet regulatory buffers.</p>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
