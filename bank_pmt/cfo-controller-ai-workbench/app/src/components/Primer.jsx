import React from 'react';
import { formatGBP, BREAK_TYPE_META } from '../data/mockData';

const BREAK_EXAMPLES = [
  {
    type: 'COLLATERAL_GAP',
    title: 'Collateral gap',
    gl: [['Collateral', 'COL-0042  (£110m office)'], ['Security', 'Secured'], ['Risk weight', '35%']],
    risk: [['Collateral', '— (missing)'], ['Security', 'Unsecured'], ['Risk weight', '100%']],
    diff: 'Secured loan treated as unsecured → 100% RW instead of 35%.',
  },
  {
    type: 'FX_MISMATCH',
    title: 'FX mismatch',
    gl: [['FX source', 'ECB daily fixing'], ['FX rate', '0.8573 on 10 Apr'], ['£ exposure', '£128.6m']],
    risk: [['FX source', 'Bloomberg'], ['FX rate', '0.8341 on 7 Apr'], ['£ exposure', '£125.1m']],
    diff: 'Same €150m position, two different £ values → RWA diverges.',
  },
  {
    type: 'MISCLASSIFICATION',
    title: 'Misclassification',
    gl: [['Counterparty', 'HM Treasury'], ['Exposure class', 'Sovereign (AA)'], ['Risk weight', '0%']],
    risk: [['Counterparty', 'HM Treasury'], ['Exposure class', 'Corporate'], ['Risk weight', '100%']],
    diff: 'Sovereign bond booked as a generic corporate → 100% RW instead of 0%.',
  },
  {
    type: 'CRM_INELIGIBLE',
    title: 'CRM ineligibility',
    gl: [['Collateral kind', 'USD-denominated'], ['Haircut applied', '25% (CRR Art 224)'], ['Effective collateral', '£82.5m']],
    risk: [['Collateral kind', 'USD-denominated'], ['Haircut applied', '0%'], ['Effective collateral', '£110m']],
    diff: 'Currency-mismatch haircut skipped → collateral credit overstated.',
  },
  {
    type: 'MATURITY_MISMATCH',
    title: 'Maturity mismatch',
    gl: [['Residual maturity', '4.2y'], ['IRB M-factor', '1.68'], ['RWA (IRB-scaled)', '£67m']],
    risk: [['Residual maturity', '2.5y'], ['IRB M-factor', '1.00'], ['RWA (IRB-scaled)', '£40m']],
    diff: 'Different residual maturity → different IRB adjustment → different RWA.',
  },
  {
    type: 'LEI_MAPPING_GAP',
    title: 'LEI mapping gap',
    gl: [['Counterparty', 'BP PLC'], ['LEI', '213800LBQA1Y9L22JB70'], ['Aggregation bucket', 'BP Group']],
    risk: [['Counterparty', 'BP PLC'], ['LEI', '213800LBQA1Y9L22JB73'], ['Aggregation bucket', '(separate)']],
    diff: 'Same legal entity appears under two LEIs → Art 395 single-obligor limit at risk.',
  },
];

function SystemPanel({ title, accent, fields, highlight }) {
  return (
    <div className={`sys-panel sys-${accent}`}>
      <div className="sys-head">{title}</div>
      <table className="sys-table">
        <tbody>
          {fields.map(([k, v], i) => (
            <tr key={i} className={highlight?.includes(k) ? 'sys-row-diff' : ''}>
              <td className="sys-k">{k}</td>
              <td className="sys-v">{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function CompactCompare({ glRows, riskRows }) {
  return (
    <div className="compact-compare">
      <div className="compact-side compact-gl">
        <div className="compact-head">General Ledger</div>
        {glRows.map(([k, v], i) => {
          const mismatch = v !== (riskRows[i]?.[1]);
          return (
            <div key={i} className={`compact-row ${mismatch ? 'mismatch' : ''}`}>
              <span className="compact-k">{k}</span>
              <span className="compact-v">{v}</span>
            </div>
          );
        })}
      </div>
      <div className="compact-side compact-risk">
        <div className="compact-head">Risk System</div>
        {riskRows.map(([k, v], i) => {
          const mismatch = v !== (glRows[i]?.[1]);
          return (
            <div key={i} className={`compact-row ${mismatch ? 'mismatch' : ''}`}>
              <span className="compact-k">{k}</span>
              <span className="compact-v">{v}</span>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function Primer() {
  const glFields = [
    ['Asset ID', 'CL-0042'],
    ['Counterparty', 'ABC Property Ltd'],
    ['Loan amount', '£100m'],
    ['Collateral', 'COL-0042 · £110m office'],
    ['Security status', 'Secured'],
    ['Exposure class', 'Commercial RE (secured)'],
    ['Risk weight', '35%'],
  ];
  const riskFields = [
    ['Asset ID', 'CL-0042'],
    ['Counterparty', 'ABC Property Ltd'],
    ['Loan amount', '£100m'],
    ['Collateral', '— (no record)'],
    ['Security status', 'Unsecured'],
    ['Exposure class', 'Corporate (unsecured)'],
    ['Risk weight', '100%'],
  ];
  const highlight = ['Collateral', 'Security status', 'Exposure class', 'Risk weight'];

  return (
    <div className="primer">
      {/* Hero */}
      <section className="primer-hero">
        <div>
          <h1 className="primer-title">What is a reconciliation break?</h1>
          <p className="primer-lead">
            A break is a <strong>disagreement between two systems about the same position</strong>. The loan is real, the
            counterparty is real, the risk is real — but the General Ledger and the Risk engine have a different copy of
            some attribute, and that disagreement inflates the RWA the bank reports to regulators.
          </p>
          <div className="primer-hero-stats">
            <div><span className="stat-big">2</span><span className="stat-lbl">systems disagree</span></div>
            <div><span className="stat-big">1</span><span className="stat-lbl">underlying loan</span></div>
            <div><span className="stat-big">£2.16bn</span><span className="stat-lbl">phantom RWA today</span></div>
          </div>
        </div>
      </section>

      {/* Walk-through */}
      <section className="primer-section">
        <h2 className="primer-h2">A walk-through: the missing collateral</h2>
        <p className="primer-body">
          Acme Bank lends <strong>£100m</strong> to a property developer, secured against an office building worth{' '}
          <strong>£110m</strong>. The loan is booked once — but the General Ledger (finance record) and the Risk system
          (the one that feeds regulatory reporting) each keep their own copy.
        </p>

        {/* Two-system diagram */}
        <div className="system-compare">
          <SystemPanel title="General Ledger" accent="gl" fields={glFields} highlight={highlight} />
          <div className="recon-arrow">
            <svg width="40" height="120" viewBox="0 0 40 120" fill="none">
              <path d="M10 20 Q30 40 10 60 Q30 80 10 100" stroke="#2563eb" strokeWidth="2" strokeDasharray="4,4" fill="none" />
              <polygon points="5,95 15,95 10,105" fill="#2563eb" />
              <polygon points="15,20 5,20 10,10" fill="#2563eb" />
            </svg>
            <div className="recon-label">overnight<br/>recon</div>
          </div>
          <SystemPanel title="Risk System" accent="risk" fields={riskFields} highlight={highlight} />
        </div>

        <p className="primer-body">
          Both systems agree on the counterparty and amount, but <strong>disagree on the collateral</strong>. The risk
          system&rsquo;s copy is missing the `COL-0042` link — maybe the collateral batch feed failed last night, or the
          loan was restructured and the collateral wasn&rsquo;t re-pointed. With no collateral in its world, the risk
          engine treats the loan as <strong>unsecured</strong>.
        </p>

        {/* RWA math */}
        <div className="rwa-math">
          <div className="math-side good-side">
            <div className="math-head">What the RWA should be</div>
            <div className="math-formula">£100m × <span className="math-rw">35%</span></div>
            <div className="math-eq">=</div>
            <div className="math-big good">£35m</div>
            <div className="math-sub">secured commercial real estate</div>
          </div>
          <div className="math-op">vs</div>
          <div className="math-side bad-side">
            <div className="math-head">What risk reports to regulators</div>
            <div className="math-formula">£100m × <span className="math-rw">100%</span></div>
            <div className="math-eq">=</div>
            <div className="math-big bad">£100m</div>
            <div className="math-sub">unsecured corporate</div>
          </div>
          <div className="math-op">=</div>
          <div className="math-side excess-side">
            <div className="math-head">The break</div>
            <div className="math-formula">£100m − £35m</div>
            <div className="math-eq">=</div>
            <div className="math-big excess">£65m</div>
            <div className="math-sub">excess RWA · phantom risk</div>
          </div>
        </div>
      </section>

      {/* Why £65m matters */}
      <section className="primer-section">
        <h2 className="primer-h2">Why that £65m matters</h2>
        <p className="primer-body">
          RWA drives the denominator of the CET1 ratio. Inflated RWA means the bank must hold{' '}
          <strong>more capital</strong> than the actual risk warrants — capital that then sits idle.
        </p>

        <div className="capital-flow">
          <div className="flow-step">
            <div className="flow-num">1</div>
            <div className="flow-body">
              <div className="flow-title">Excess RWA</div>
              <div className="flow-val">£65m</div>
              <div className="flow-sub">phantom risk reported</div>
            </div>
          </div>
          <div className="flow-arrow">→</div>
          <div className="flow-step">
            <div className="flow-num">2</div>
            <div className="flow-body">
              <div className="flow-title">Extra CET1 held</div>
              <div className="flow-val">~£9m</div>
              <div className="flow-sub">at 14% management target</div>
            </div>
          </div>
          <div className="flow-arrow">→</div>
          <div className="flow-step">
            <div className="flow-num">3</div>
            <div className="flow-body">
              <div className="flow-title">Lending forgone</div>
              <div className="flow-val">~£64m</div>
              <div className="flow-sub">capital × ~7× leverage</div>
            </div>
          </div>
          <div className="flow-arrow">→</div>
          <div className="flow-step">
            <div className="flow-num">4</div>
            <div className="flow-body">
              <div className="flow-title">Annual spread lost</div>
              <div className="flow-val">~£1.6m</div>
              <div className="flow-sub">at ~2.5% net margin</div>
            </div>
          </div>
        </div>

        <p className="primer-body">
          Scale this up: across the 92 breaks in this portfolio, about <strong>£2.16bn of phantom RWA</strong> is tying
          up roughly <strong>£300m of CET1 capital</strong>. The underlying loans haven&rsquo;t changed, the risk
          hasn&rsquo;t changed, the borrowers haven&rsquo;t defaulted. It&rsquo;s purely a data-quality drag.
        </p>
      </section>

      {/* Six break types */}
      <section className="primer-section">
        <h2 className="primer-h2">The same pattern, six flavours</h2>
        <p className="primer-body">
          Every break type is structurally the same idea — two systems, one attribute disagrees, wrong answer inflates
          RWA. What differs is <em>which</em> attribute and <em>why</em> it went wrong.
        </p>
        <div className="break-pattern-grid">
          {BREAK_EXAMPLES.map(ex => {
            const meta = BREAK_TYPE_META[ex.type];
            return (
              <div key={ex.type} className="pattern-card">
                <div className="pattern-head">
                  <span className="type-badge" style={{ background: `${meta.color}22`, color: meta.color }}>
                    {meta.label}
                  </span>
                </div>
                <CompactCompare glRows={ex.gl} riskRows={ex.risk} />
                <p className="pattern-diff">{ex.diff}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* Resolution summary */}
      <section className="primer-section">
        <h2 className="primer-h2">How a break gets closed</h2>
        <p className="primer-body">
          The fix is always in the source system, not the reconciliation itself. Once the wrong attribute is corrected
          there, the next overnight batch re-runs and the break disappears. Every step writes a durable record —
          immutable facts into Unity Catalog, workflow state into Lakebase Postgres.
        </p>
        <div className="resolve-mini-flow">
          {[
            { label: 'Detect',  txt: 'Overnight recon compares GL & Risk, inserts a break row.', writes: 'UC.gold.reconciliation_breaks' },
            { label: 'Triage',  txt: 'Controllers assign severity + owner based on RWA impact.', writes: 'Lakebase.break_current_state + break_transitions' },
            { label: 'Propose', txt: 'Analyst identifies root cause and proposes a specific fix.', writes: 'Lakebase.break_current_state + break_transitions' },
            { label: 'Approve', txt: 'A Lead Controller signs off — must differ from the analyst who worked it (maker-checker).', writes: 'Lakebase.break_transitions (reviewer)' },
            { label: 'Apply',   txt: 'Correction lands in the source system of record (GL, Risk, CMS, master data).', writes: 'External ticket ref captured in Lakebase' },
            { label: 'Verify',  txt: 'Next overnight recon confirms the break is gone from the detection output.', writes: 'UC.gold.reconciliation_breaks (break no longer appears)' },
            { label: 'Close',   txt: 'RWA drops, capital is released, full transition trail preserved.', writes: 'Lakebase.break_transitions (terminal state)' },
          ].map((s, i) => (
            <div key={s.label} className="resolve-step">
              <div className="resolve-num">{i + 1}</div>
              <div>
                <div className="resolve-label">{s.label}</div>
                <div className="resolve-txt">{s.txt}</div>
                <div className="resolve-writes">writes → <code>{s.writes}</code></div>
              </div>
            </div>
          ))}
        </div>
      </section>

      {/* Architecture */}
      <section className="primer-section">
        <h2 className="primer-h2">How this app is built</h2>
        <p className="primer-body">
          The dashboard is a normal three-tier app on top of Databricks. What makes it different from a SaaS recon tool:
          the <em>facts</em> (positions, detected breaks) live in <strong>Unity Catalog</strong> so they&rsquo;re governed,
          lineage-tracked and shareable with BI; the <em>workflow</em> (who&rsquo;s on it, audit trail, maker-checker) lives
          in <strong>Lakebase Postgres</strong> so it behaves transactionally. The FastAPI backend joins both worlds on every
          read and writes only to Lakebase on every user action.
        </p>

        <div className="arch-diagram">
          <div className="arch-layer arch-frontend">
            <div className="arch-head">React Frontend</div>
            <div className="arch-sub">Primer · Overview · Breaks · Counterparties · Capital Impact · Workflow</div>
            <div className="arch-tech">Vite · Recharts · served as a static bundle from the app</div>
          </div>

          <div className="arch-flow">
            <svg width="24" height="40" viewBox="0 0 24 40"><path d="M12 2 L12 32 M6 28 L12 34 L18 28" stroke="#2563eb" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>
            <span className="arch-flow-label">HTTPS · <code>/api/*</code></span>
          </div>

          <div className="arch-layer arch-backend">
            <div className="arch-head">FastAPI Backend · <code>api.py</code></div>
            <div className="arch-sub">Python on the Databricks App runtime</div>
            <ul className="arch-list">
              <li><code>GET /api/breaks</code> → joins UC facts with Lakebase overrides + transition log</li>
              <li><code>POST /api/breaks/&lcub;id&rcub;/transition</code> → FSM check, maker-checker enforcement, atomic upsert + audit insert</li>
              <li><code>GET /api/fsm</code> → exposes the state machine to the frontend so action buttons are contextual</li>
            </ul>
          </div>

          <div className="arch-flow arch-split">
            <div className="arch-split-side">
              <svg width="48" height="40" viewBox="0 0 48 40"><path d="M24 2 L6 32 M0 28 L6 34 L12 28" stroke="#059669" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>
              <span className="arch-flow-label">SDK · Statement Execution</span>
            </div>
            <div className="arch-split-side">
              <svg width="48" height="40" viewBox="0 0 48 40"><path d="M24 2 L42 32 M36 28 L42 34 L48 28" stroke="#7c3aed" strokeWidth="2" fill="none" strokeLinecap="round" strokeLinejoin="round"/></svg>
              <span className="arch-flow-label">psycopg · OAuth token</span>
            </div>
          </div>

          <div className="arch-data-row">
            <div className="arch-layer arch-uc">
              <div className="arch-head">Unity Catalog · read-only facts</div>
              <div className="arch-sub mono">acme_rwa_catalog.rwa.*</div>
              <ul className="arch-list">
                <li><code>gl_positions</code> — 260 rows · accounting source of truth</li>
                <li><code>risk_positions</code> — 260 rows · risk engine output</li>
                <li><code>reconciliation_breaks</code> — 77 rows · detected breaks snapshot</li>
                <li><code>reconciliation_break_trend</code> — 6 months of aggregate history</li>
              </ul>
            </div>

            <div className="arch-layer arch-lb">
              <div className="arch-head">Lakebase Postgres · mutable workflow</div>
              <div className="arch-sub mono">rwa-recon-lakebase · schema rwa_recon</div>
              <ul className="arch-list">
                <li><code>break_current_state</code> — one row per break, current FSM phase + metadata</li>
                <li><code>break_transitions</code> — append-only log of every state change</li>
                <li><code>comments</code> — free-form discussion thread per break</li>
              </ul>
            </div>
          </div>
        </div>
      </section>

      {/* Which record lives where */}
      <section className="primer-section">
        <h2 className="primer-h2">Which record lives where</h2>
        <p className="primer-body">
          A deliberate split. Facts go to UC because they&rsquo;re governed, lineage-tracked, and read by BI tooling.
          Workflow state goes to Lakebase because it&rsquo;s high-frequency, transactional, and row-level OLTP-shaped.
        </p>
        <div className="where-table-wrap">
          <table className="where-table">
            <thead>
              <tr>
                <th>What</th>
                <th>Where it lives</th>
                <th>Why there</th>
              </tr>
            </thead>
            <tbody>
              <tr>
                <td>GL position snapshot (accounting record)</td>
                <td className="mono">UC · gold.gl_positions</td>
                <td>Source of truth for finance; lineage + governance needed</td>
              </tr>
              <tr>
                <td>Risk position snapshot (regulatory record)</td>
                <td className="mono">UC · gold.risk_positions</td>
                <td>Feeds regulatory reporting downstream; must be reproducible</td>
              </tr>
              <tr>
                <td>Detected breaks (the output of reconciliation)</td>
                <td className="mono">UC · gold.reconciliation_breaks</td>
                <td>Immutable per run, read by BI and downstream reports</td>
              </tr>
              <tr>
                <td>Six-month trend / aggregates</td>
                <td className="mono">UC · gold.reconciliation_break_trend</td>
                <td>Append-only time-series, shareable via UC</td>
              </tr>
              <tr className="where-sep"><td colSpan={3}></td></tr>
              <tr>
                <td>Who&rsquo;s on this break right now</td>
                <td className="mono">Lakebase · break_current_state.assignee / reviewer / approver</td>
                <td>Frequently updated; needs row-level UPDATE semantics</td>
              </tr>
              <tr>
                <td>Current FSM phase (Open → Investigating → Proposed → …)</td>
                <td className="mono">Lakebase · break_current_state.state</td>
                <td>Transactional, changes many times per break over its lifecycle</td>
              </tr>
              <tr>
                <td>Proposed resolution + root-cause tag</td>
                <td className="mono">Lakebase · break_current_state</td>
                <td>Editable by analyst, part of active workflow</td>
              </tr>
              <tr>
                <td>Every transition (from → to, actor, payload, timestamp)</td>
                <td className="mono">Lakebase · break_transitions</td>
                <td>Append-only audit — drives maker-checker compliance + trail</td>
              </tr>
              <tr>
                <td>Free-form discussion per break</td>
                <td className="mono">Lakebase · comments</td>
                <td>User-generated content, chat-like</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      {/* Worked example */}
      <section className="primer-section">
        <h2 className="primer-h2">What happens when you click &ldquo;Propose resolution&rdquo;</h2>
        <p className="primer-body">
          Concrete example: analyst S. Chen is working break BRK-017 (a collateral gap). They click the button,
          fill the form (&ldquo;Re-link COL-0017 in risk system; feed failed 14 Apr&rdquo;), and hit Submit.
        </p>
        <div className="click-flow">
          <div className="click-step">
            <div className="click-num">1</div>
            <div className="click-body">
              <div className="click-title">Frontend → Backend</div>
              <pre className="click-code">
{`POST /api/breaks/BRK-017/transition
{
  "action": "propose",
  "actor": "S. Chen",
  "root_cause": "DATA_FEED_FAILURE",
  "proposed_action": "Re-link COL-0017 in risk system…",
  "expected_rwa_change_gbp": 65000000
}`}
              </pre>
            </div>
          </div>

          <div className="click-step">
            <div className="click-num">2</div>
            <div className="click-body">
              <div className="click-title">FSM check in <code>api.py</code></div>
              <p>Current state must be <code>Investigating</code>; the action <code>propose</code> is only valid from there.
              If not, returns 400 immediately.</p>
            </div>
          </div>

          <div className="click-step">
            <div className="click-num">3</div>
            <div className="click-body">
              <div className="click-title">Single Postgres transaction on Lakebase</div>
              <pre className="click-code">
{`UPSERT INTO rwa_recon.break_current_state
   (break_id, state, root_cause, proposed_action, …)
  VALUES ('BRK-017', 'Resolution Proposed', …);

INSERT INTO rwa_recon.break_transitions
   (break_id, from_state, to_state, action, actor, payload)
  VALUES ('BRK-017', 'Investigating', 'Resolution Proposed',
          'propose', 'S. Chen', '&lcub;…&rcub;'::jsonb);`}
              </pre>
              <p>No UC write — the <strong>detected break row in UC stays untouched</strong>. UC holds the fact that a
              break exists; Lakebase holds everything that has happened to it since.</p>
            </div>
          </div>

          <div className="click-step">
            <div className="click-num">4</div>
            <div className="click-body">
              <div className="click-title">Frontend refetches breaks</div>
              <p>The next <code>GET /api/breaks</code> hits UC for the 77 break facts then <code>LEFT JOIN</code>s against
              Lakebase. BRK-017 now surfaces with state <code>Resolution Proposed</code> + the proposed action text +
              the new transition in its audit trail.</p>
            </div>
          </div>

          <div className="click-step">
            <div className="click-num">5</div>
            <div className="click-body">
              <div className="click-title">Lead Controller sees it in the &ldquo;Needs review&rdquo; queue</div>
              <p>The Lead Controller on the &ldquo;Breaks&rdquo; tab sees BRK-017 under the <span className="state-badge state-proposed">Resolution Proposed</span>
              filter. When they approve, the FSM rejects it if the approver is the same person who worked it (maker-checker).</p>
            </div>
          </div>
        </div>
      </section>

      {/* Excel ingestion flow */}
      <section className="primer-section">
        <h2 className="primer-h2">When source data isn&rsquo;t in Unity Catalog yet</h2>
        <p className="primer-body">
          In the real world, GL and Risk feeds don&rsquo;t always land cleanly in the lakehouse. Quarterly extracts arrive
          as <strong>Excel files</strong> from finance, treasury, or collateral teams &mdash; sometimes with manual
          annotations, header rows, or totals rows mixed in. The <strong>Uploads</strong> tab is built for this reality.
        </p>

        <div className="primer-flow">
          <div className="primer-click">
            <div className="click-num">1</div>
            <div className="click-body">
              <div className="click-title">Drop the file</div>
              <p>Drag <code>gl_feed_2026Q1.xlsx</code> (or any of the sample files) onto the upload zone. The app reads
              every sheet, picks the largest, and normalises column names (snake-case, lower).</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">2</div>
            <div className="click-body">
              <div className="click-title">Auto-detect feed type</div>
              <p>Columns like <code>notional_gbp</code>, <code>risk_weight_pct</code>, or <code>collateral_id</code>
              fingerprint the file as <span className="feed-badge feed-gl">GL Feed</span>,
              <span className="feed-badge feed-risk"> Risk Feed</span>,
              <span className="feed-badge feed-collateral"> Collateral</span>, or
              <span className="feed-badge feed-lei_master"> LEI Master</span>.</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">3</div>
            <div className="click-body">
              <div className="click-title">Validate &amp; preview</div>
              <p>The app flags issues: missing required columns, duplicate <code>asset_id</code>s, type mismatches.
              You see a 10-row preview before anything touches UC. Files with errors can&rsquo;t be committed.</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">4</div>
            <div className="click-body">
              <div className="click-title">Commit to bronze</div>
              <p>One click writes the rows to <code>acme_rwa_catalog.rwa.bronze_gl_uploads</code> (or
              <code>bronze_risk_uploads</code>/<code>bronze_collateral_uploads</code>) with provenance columns
              <code>batch_id</code>, <code>uploaded_by</code>, <code>uploaded_at</code>. The next reconciliation run
              will pick up the new rows.</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">5</div>
            <div className="click-body">
              <div className="click-title">Full audit trail</div>
              <p>Every upload is recorded in Lakebase (table <code>excel_uploads</code>) with the parsed sample, issue
              list, and status. The &ldquo;Recent uploads&rdquo; table on the Uploads tab is your evidence trail for
              regulators &mdash; nothing gets staged silently.</p>
            </div>
          </div>
        </div>
      </section>

      {/* AI-assisted reconciliation */}
      <section className="primer-section">
        <h2 className="primer-h2">AI-assisted reconciliation &mdash; the AI agent as a co-pilot, not a decision-maker</h2>
        <p className="primer-body">
          Every break has a known anatomy (Sovereign vs Corporate, missing collateral, etc.) and well-understood remediation
          patterns (CRR2 articles, Basel rules, past resolutions). The AI assistant uses{' '}
          the <strong>Databricks Foundation Model API</strong> to draft a fix the same way an experienced
          analyst would &mdash; then a human always validates before any state transition.
        </p>

        <div className="primer-flow">
          <div className="primer-click">
            <div className="click-num">1</div>
            <div className="click-body">
              <div className="click-title">Open a break in &ldquo;Open&rdquo; or &ldquo;Investigating&rdquo; state</div>
              <p>The <strong>AI Reconciliation Assistant</strong> card appears at the top. Click &ldquo;Generate proposal&rdquo;.</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">2</div>
            <div className="click-body">
              <div className="click-title">The AI agent drafts a structured fix</div>
              <p>The system prompt grounds the AI agent as a senior risk analyst. It receives the full break record plus up to
              5 <strong>similar past resolutions</strong> from the FSM history, and returns strict JSON:
              <code>proposed_action</code>, <code>expected_rwa_recovery_gbp</code>, <code>confidence</code> (0&ndash;1),
              <code>reasoning</code>, and a regulatory reference (e.g.{' '}
              <code>CRR2 Article 197(8)</code>).</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">3</div>
            <div className="click-body">
              <div className="click-title">Analyst accepts or rejects</div>
              <p>Accept &rarr; the proposal pre-fills the human &ldquo;Propose resolution&rdquo; form so the analyst still
              owns the action (and can edit). Reject &rarr; discard. The proposal and the decision are logged to
              Lakebase (<code>ai_proposals</code>) with the model name, token counts, and latency.</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">4</div>
            <div className="click-body">
              <div className="click-title">Lead Controller gets a second AI opinion</div>
              <p>Once the break reaches <span className="state-badge state-proposed">Resolution Proposed</span>, an{' '}
              <strong>AI Approval Advisor</strong> auto-runs and recommends{' '}
              <strong className="ai-rec-approve">APPROVE</strong>,{' '}
              <strong className="ai-rec-hold">HOLD</strong>, or{' '}
              <strong className="ai-rec-reject">REJECT</strong> with reasoning + flagged risks. It compares the proposed
              fix against past resolutions of the same break type.</p>
            </div>
          </div>
          <div className="primer-click">
            <div className="click-num">5</div>
            <div className="click-body">
              <div className="click-title">Human decides &mdash; always</div>
              <p>There is <strong>no auto-approve threshold</strong>. The AI advises, the human approver clicks
              Approve or Reject. Every AI advice call is logged (<code>ai_advice_log</code>) for audit alongside the
              human decision in the FSM transition log &mdash; so the full provenance is preserved end-to-end.</p>
            </div>
          </div>
        </div>

        <div className="primer-callout">
          <strong>Why this design.</strong> AI accelerates analysis (every break gets a draft proposal in seconds) and
          gives approvers a second opinion grounded in the bank&rsquo;s own history &mdash; but the bank&rsquo;s
          regulatory accountability never shifts to a model. The AI is always advisory, always logged, never
          autonomous.
        </div>
      </section>
    </div>
  );
}
