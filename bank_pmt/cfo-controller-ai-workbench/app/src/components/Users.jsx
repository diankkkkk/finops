import React, { useEffect, useState } from 'react';
import { fetchPermissions } from '../data/api';

const ROLE_ORDER = ['analyst', 'lead'];
const ROLE_LABEL = {
  analyst: 'Analyst',
  lead:    'Lead Controller',
};
const ROLE_TONE = {
  analyst: { bg: '#f1f5f9', fg: '#475569', border: '#cbd5e1' },
  lead:    { bg: '#ede9fe', fg: '#5b21b6', border: '#c4b5fd' },
};

const ACTION_LABEL = {
  triage:         'Triage & assign',
  hold:           'Put on hold',
  unhold:         'Resume from hold',
  propose:        'Propose resolution',
  approve:        'Approve',
  reject:         'Reject',
  apply:          'Mark applied',
  verify:         'Verify',
  close:          'Close out',
  escalate:       'Escalate',
  reassign:       'Reassign',
  false_positive: 'Flag false positive',
};

const ACTION_ORDER = [
  'triage', 'propose', 'apply',
  'approve', 'reject', 'reassign',
  'verify', 'close', 'false_positive',
  'hold', 'unhold', 'escalate',
];

function RoleChip({ role }) {
  const t = ROLE_TONE[role] || ROLE_TONE.analyst;
  return (
    <span style={{
      display: 'inline-block', padding: '3px 10px', borderRadius: 999,
      fontSize: 11, fontWeight: 700, letterSpacing: '0.04em', textTransform: 'uppercase',
      background: t.bg, color: t.fg, border: `1px solid ${t.border}`,
    }}>{ROLE_LABEL[role] || role}</span>
  );
}

export default function Users({ users = [], loading }) {
  const [perms, setPerms] = useState(null);
  const [permsErr, setPermsErr] = useState(null);

  useEffect(() => {
    fetchPermissions().then(setPerms).catch(e => setPermsErr(e.message));
  }, []);

  if (loading) return <div className="loading">Loading users from Lakebase…</div>;

  // Group users by role for the cards
  const byRole = ROLE_ORDER.reduce((acc, r) => {
    acc[r] = users.filter(u => u.role === r);
    return acc;
  }, {});

  return (
    <div className="primer">
      {/* Hero */}
      <section className="primer-hero">
        <div>
          <h1 className="primer-title">Users & roles</h1>
          <div className="primer-hero-stats">
            <div><span className="stat-big">{users.length}</span><span className="stat-lbl">active users</span></div>
            <div><span className="stat-big">{ROLE_ORDER.filter(r => byRole[r]?.length).length}</span><span className="stat-lbl">personas</span></div>
          </div>
        </div>
      </section>

      {/* Role tier cards */}
      <section className="primer-section">
        <h2 className="primer-h2">Role tiers</h2>
        <div className="role-tier-grid">
          {ROLE_ORDER.map(r => {
            const list = byRole[r] || [];
            if (list.length === 0) return null;
            const t = ROLE_TONE[r];
            return (
              <div key={r} className="role-tier-card" style={{ borderTop: `4px solid ${t.border}` }}>
                <div className="role-tier-head">
                  <RoleChip role={r} />
                  <span className="role-tier-count">{list.length} {list.length === 1 ? 'user' : 'users'}</span>
                </div>
                <table className="role-tier-table">
                  <thead>
                    <tr>
                      <th>Name</th>
                      <th>Team</th>
                    </tr>
                  </thead>
                  <tbody>
                    {list.map(u => (
                      <tr key={u.email}>
                        <td>
                          <div className="user-name">{u.display_name}</div>
                          <div className="user-email mono">{u.email}</div>
                        </td>
                        <td>{u.team || '—'}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            );
          })}
        </div>
      </section>

      {/* Permission matrix */}
      <section className="primer-section">
        <h2 className="primer-h2">Action permission matrix</h2>
        {permsErr && <div className="modal-error">Couldn't load permissions: {permsErr}</div>}
        {perms ? (
          <div className="where-table-wrap">
            <table className="where-table">
              <thead>
                <tr>
                  <th>Action</th>
                  {ROLE_ORDER.map(r => byRole[r]?.length ? <th key={r} style={{textAlign:'center'}}>{ROLE_LABEL[r]}</th> : null)}
                </tr>
              </thead>
              <tbody>
                {ACTION_ORDER.map(a => (
                  <tr key={a}>
                    <td><strong>{ACTION_LABEL[a]}</strong> <span className="muted mono">({a})</span></td>
                    {ROLE_ORDER.map(r => {
                      if (!byRole[r]?.length) return null;
                      const allowed = (perms.by_role[r] || []).includes(a);
                      return (
                        <td key={r} style={{ textAlign: 'center', color: allowed ? '#059669' : '#cbd5e1', fontSize: 18 }}>
                          {allowed ? '✓' : '·'}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p className="muted">Loading permissions…</p>
        )}
      </section>

      {/* Maker-checker explainer */}
      <section className="primer-section">
        <h2 className="primer-h2">Maker-checker</h2>
        <div className="doa-scenarios">
          <div className="doa-card good">
            <div className="doa-tag">Analyst (maker)</div>
            <p>Triages, investigates and proposes the fix — AI-assisted. Cannot approve their own work.</p>
          </div>
          <div className="doa-card warn">
            <div className="doa-tag">Lead Controller (checker)</div>
            <p>Reviews and approves the proposed fix, then applies it. Approves any size — no £ tiers.</p>
          </div>
          <div className="doa-card bad">
            <div className="doa-tag">Separation of duties</div>
            <p>The approver must differ from whoever worked the break — a Lead Controller can't sign off their own proposal.</p>
          </div>
        </div>
      </section>
    </div>
  );
}
