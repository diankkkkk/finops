/**
 * Shared comparison-report document builder.
 *
 * Used by the inline ComparisonReport (generate / download) AND the Reports
 * tab (re-download a saved report). Takes a self-contained ReportPayload so a
 * report renders identically whether it's fresh or replayed from Lakebase.
 */

import type { PeerReport, ReportOps, ReportPayload } from '@/shared/types';
export type { ReportPayload };

const pct = (n: number) => `${n.toFixed(1)}%`;
const usd = (n: number) => `$${n.toFixed(2)}`;
const int = (n: number) => `${Math.round(n)}`;
const esc = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

/** "N queues · KB x% · auto-resolve y%" — only the parts that exist. */
export function opsLine(o: ReportOps | null | undefined): string {
  if (!o) return '';
  const parts: string[] = [];
  if (o.queues != null) parts.push(`${Math.round(o.queues)} queues`);
  if (o.kbPct != null) parts.push(`KB ${o.kbPct.toFixed(1)}%`);
  if (o.autoResolvePct != null) parts.push(`auto-resolve ${o.autoResolvePct.toFixed(1)}%`);
  return parts.join(' · ');
}

export type ReportStep = { eyebrow: string; title: string; body: string };

/**
 * Recommended steps — one per KPI where the focus client TRAILS the benchmark
 * (FCR lower, cost or backlog higher). Bodies state the computed gap; the
 * action/impact come from the client's own top finding when it has one. No
 * diagnosis is asserted that the data doesn't carry.
 */
export function buildSteps(p: ReportPayload): ReportStep[] {
  const f = p.focusKpis;
  const b = p.benchKpis;
  const top = p.findings[0];
  const tail =
    top?.recommendedAction
      ? ` Recommended: ${top.recommendedAction}${top.expectedImpact ? ` (expected ${top.expectedImpact})` : ''}.`
      : '';
  const out: Omit<ReportStep, 'eyebrow'>[] = [];
  if (f.fcr < b.fcr)
    out.push({
      title: `Lift first-contact resolution toward ${pct(b.fcr)}`,
      body: `${p.focusClient} FCR is ${pct(f.fcr)} vs ${pct(b.fcr)} for ${p.benchName} (${(b.fcr - f.fcr).toFixed(1)} pts behind).${tail}`,
    });
  if (f.cost > b.cost)
    out.push({
      title: `Pull cost to serve toward ${usd(b.cost)}`,
      body: `Cost per ticket is ${usd(f.cost)} vs ${usd(b.cost)} for ${p.benchName} (${usd(f.cost - b.cost)} above).${out.length ? '' : tail}`,
    });
  if (f.backlog > b.backlog)
    out.push({
      title: `Work open backlog down toward ${int(b.backlog)}`,
      body: `Open backlog is ${int(f.backlog)} vs ${int(b.backlog)} for ${p.benchName}.${out.length ? '' : tail}`,
    });
  if (!out.length)
    out.push({
      title: 'Hold the line',
      body: `${p.focusClient} is at or ahead of ${p.benchName} on FCR, cost to serve and open backlog.`,
    });
  return out.map((s, i) => ({ ...s, eyebrow: `Step ${i + 1} · Client Manager` }));
}

/** Build a fully self-contained, print-ready HTML document for a report. */
export function buildReportHtml(p: ReportPayload, userEmail: string): string {
  if (p.peer) return buildPeerHtml(p, p.peer, userEmail);
  const kpiRows = [
    { label: 'First-contact resolution', f: pct(p.focusKpis.fcr), a: pct(p.allKpis.fcr), b: pct(p.benchKpis.fcr) },
    { label: 'Cost to serve', f: usd(p.focusKpis.cost), a: usd(p.allKpis.cost), b: usd(p.benchKpis.cost) },
    { label: 'Open backlog', f: int(p.focusKpis.backlog), a: int(p.allKpis.backlog), b: int(p.benchKpis.backlog) },
  ]
    .map(
      (r) =>
        `<tr><td>${esc(r.label)}</td><td class="num">${r.f}</td><td class="num muted">${r.a}</td><td class="num muted">${r.b}</td></tr>`,
    )
    .join('');

  const findingCards = p.findings
    .slice(0, 3)
    .map(
      (f, i) =>
        `<div class="card"><div class="meta">${String(i + 1).padStart(2, '0')} · ${esc(f.domain)} · ${Math.round((f.confidence ?? 0) * 100)}% confidence</div><div class="ct">${esc(f.title)}</div><div class="cs">${esc(f.summary)}</div>${f.recommendedAction ? `<div class="cs"><b>Action:</b> ${esc(f.recommendedAction)}</div>` : ''}</div>`,
    )
    .join('');

  const steps = buildSteps(p)
    .map(
      (st) =>
        `<div class="step"><div class="meta">${esc(st.eyebrow)}</div><div class="ct">${esc(st.title)}</div><div class="cs">${esc(st.body)}</div></div>`,
    )
    .join('');

  const benchSla = p.benchOps?.slaPct;
  const tiles =
    p.focusOps || p.benchOps
      ? `<div class="eyebrow">Operating profile</div>
  <div class="tiles">
    <div class="tile"><div class="meta">${esc(p.focusClient)} today</div><div>${esc(opsLine(p.focusOps))}</div>${
      p.focusOps?.topPath ? `<div class="cs">Top multi-hop routing path: ${esc(p.focusOps.topPath)}</div>` : ''
    }</div>
    <div class="tile"><div class="meta">Compared with ${esc(p.benchName)}</div><div>${esc(opsLine(p.benchOps))}</div><div class="cs">FCR ${pct(p.benchKpis.fcr)}${
      benchSla != null ? ` · SLA ${pct(benchSla)}` : ''
    }</div></div>
  </div>
`
      : '';
  const findingsBlock = findingCards || `<div class="cs">No open findings for ${esc(p.focusClient)}.</div>`;

  const noteBlock = p.note.trim()
    ? `<div class="note"><b>Note:</b> ${esc(p.note.trim())}</div>`
    : '';

  return `<!doctype html><html><head><meta charset="utf-8"><title>Comparison report — ${esc(p.focusClient)}</title>
<style>
  * { box-sizing: border-box; }
  body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color: #1b1b1b; margin: 0; padding: 40px; max-width: 820px; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .eyebrow { font-size: 11px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: #d64527; margin: 22px 0 8px; }
  .sub { color: #666; font-size: 13px; margin: 0 0 8px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 6px; }
  th { background: #d64527; color: #fff; text-align: left; padding: 8px 12px; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; }
  th.num, td.num { text-align: right; }
  td { padding: 8px 12px; border-bottom: 1px solid #eee; }
  td.muted { color: #888; }
  .tiles { display: flex; gap: 12px; }
  .tile { flex: 1; background: #f5f5f4; border-radius: 8px; padding: 14px; }
  .meta { font-size: 10px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: #888; margin-bottom: 4px; }
  .card, .step { border: 1px solid #eee; border-radius: 8px; padding: 12px; margin-bottom: 10px; }
  .step { background: #f5f5f4; border: none; }
  .ct { font-weight: 600; font-size: 14px; }
  .cs { color: #666; font-size: 12px; margin-top: 3px; }
  .disc { color: #888; font-size: 11px; line-height: 1.5; margin-top: 16px; }
  .note { background: #fff7e6; border: 1px solid #ffe0a3; border-radius: 8px; padding: 10px 12px; font-size: 12px; margin-top: 12px; }
  @media print { body { padding: 24px; } }
</style></head><body>
  <div class="eyebrow">Step 1 · Prepare pack · privacy-safe</div>
  <h1>Comparison report — ${esc(p.focusClient)}</h1>
  <p class="sub">${esc(p.focusClient)} vs ${esc(p.benchName)} · FCR, cost to serve, open backlog</p>

${tiles}
  <div class="eyebrow">KPIs</div>
  <table><thead><tr><th>KPI</th><th class="num">${esc(p.focusClient)}</th><th class="num">All clients</th><th class="num">Benchmark</th></tr></thead><tbody>${kpiRows}</tbody></table>

  <div class="eyebrow">What the client manager should change</div>
  ${findingsBlock}

  <div class="eyebrow">Recommended steps</div>
  ${steps}

  <p class="disc">Ticket-level PHI/PII is not in this pack. End-user or employee names, emails, phones · Patient, member, or personal account identifiers (PHI/PII) · Incident / ticket IDs and free-text comments · Generated SQL or row-level gold extracts.</p>
  ${noteBlock}
  <p class="disc">Prepared for ${esc(userEmail)} · Service Delivery Intelligence</p>
</body></html>`;
}

const CSS = `
  * { box-sizing: border-box; }
  body { font-family: -apple-system, Segoe UI, Roboto, Helvetica, Arial, sans-serif; color: #1b1b1b; margin: 0; padding: 40px; max-width: 820px; }
  h1 { font-size: 22px; margin: 0 0 4px; }
  .eyebrow { font-size: 11px; font-weight: 700; letter-spacing: .14em; text-transform: uppercase; color: #d64527; margin: 22px 0 8px; }
  .sub { color: #666; font-size: 13px; margin: 0 0 8px; }
  table { width: 100%; border-collapse: collapse; font-size: 13px; margin-top: 6px; }
  th { background: #f5f5f4; color: #666; text-align: left; padding: 8px 12px; font-size: 11px; letter-spacing: .08em; text-transform: uppercase; }
  th.num, td.num { text-align: right; }
  td { padding: 8px 12px; border-bottom: 1px solid #eee; }
  td.bad { color: #d64527; font-weight: 600; }
  .tile { background: #f5f5f4; border-radius: 8px; padding: 14px; }
  .meta { font-size: 10px; font-weight: 700; letter-spacing: .1em; text-transform: uppercase; color: #888; margin-bottom: 4px; }
  .card { border: 1px solid #eee; border-radius: 8px; padding: 12px; margin-bottom: 10px; }
  .ct { font-weight: 600; font-size: 14px; }
  .cs { color: #666; font-size: 12px; margin-top: 3px; }
  li { font-size: 13px; margin-bottom: 4px; }
  .disc { color: #888; font-size: 11px; line-height: 1.5; margin-top: 16px; }
  .note { background: #fff7e6; border: 1px solid #ffe0a3; border-radius: 8px; padding: 10px 12px; font-size: 12px; margin-top: 12px; }
  @media print { body { padding: 24px; } }
`;

/** Print-ready HTML for the learn-from-a-peer report. */
function buildPeerHtml(p: ReportPayload, r: PeerReport, userEmail: string): string {
  const f = r.focus;
  const peer = r.peer;
  const kpi = peer
    ? `<table><thead><tr><th>KPI</th><th class="num">${esc(f.client)}</th><th class="num">${esc(peer.client)}</th></tr></thead><tbody>
      <tr><td>First-contact resolution</td><td class="num${f.fcr < peer.fcr ? ' bad' : ''}">${pct(f.fcr)}</td><td class="num">${pct(peer.fcr)}</td></tr>
      <tr><td>Handoffs per incident</td><td class="num${f.handoffs > peer.handoffs ? ' bad' : ''}">${f.handoffs.toFixed(2)}</td><td class="num">${peer.handoffs.toFixed(2)}</td></tr>
      <tr><td>Cost per ticket</td><td class="num${f.costPerTicket > peer.costPerTicket ? ' bad' : ''}">${usd(f.costPerTicket)}</td><td class="num">${usd(peer.costPerTicket)}</td></tr>
      <tr><td>Open backlog</td><td class="num${f.backlog > peer.backlog ? ' bad' : ''}">${int(f.backlog)}</td><td class="num">${int(peer.backlog)}</td></tr>
      ${r.diffs.map((d) => `<tr><td>${esc(d.label)}</td><td class="num bad">${esc(d.focus)}</td><td class="num">${esc(d.peer)}</td></tr>`).join('')}
    </tbody></table>`
    : `<div class="tile">${esc(r.matchReason)} (${pct(f.fcr)}).${r.learners.length ? ` Clients that would use ${esc(f.client)} as their peer: ${esc(r.learners.join(', '))}.` : ''}</div>`;
  const causes = r.causes.length
    ? `<div class="eyebrow">Why the gap exists</div><ul>${r.causes.map((c) => `<li>${esc(c.statement)} <span class="cs">(${esc(c.findingId)})</span></li>`).join('')}</ul>`
    : '';
  const prizeParts = [
    r.prize.firstContact ? `${r.prize.firstContact.toLocaleString()} more incidents resolved at first contact` : null,
    r.prize.handoffs ? `${r.prize.handoffs.toLocaleString()} fewer handoffs` : null,
    r.prize.costMonthUsd ? `$${r.prize.costMonthUsd.toLocaleString()} lower cost to serve` : null,
  ].filter(Boolean);
  const prize = peer && prizeParts.length
    ? `<div class="eyebrow">What closing the gap is worth (per month)</div><div class="tile">${esc(prizeParts.join(' · '))} — at ${esc(peer.client)}'s rates and current volume (${f.incidents30d ?? '—'} incidents in 30 days).</div>`
    : '';
  const changes = r.changes.length
    ? `<div class="eyebrow">What to change, in order</div>${r.changes
        .map((c, i) => `<div class="card"><div class="meta">${String(i + 1).padStart(2, '0')} · ${c.source === 'finding' ? `fixes a diagnosed cause (${esc(c.findingId ?? '')})` : 'copies the peer'}</div><div class="ct">${esc(c.title)}</div><div class="cs">${esc(c.why)}${c.impact ? ` Expected ${esc(c.impact)}.` : ''}</div></div>`)
        .join('')}`
    : '';
  const tps = `<div class="eyebrow">What to say to the client (peer not named)</div><ul>${r.talkingPoints.map((t) => `<li>${esc(t)}</li>`).join('')}</ul>`;
  const noteBlock = p.note.trim() ? `<div class="note"><b>Note:</b> ${esc(p.note.trim())}</div>` : '';
  return `<!doctype html><html><head><meta charset="utf-8"><title>Peer report — ${esc(f.client)}</title><style>${CSS}</style></head><body>
  <div class="eyebrow">Client Manager pack · privacy-safe</div>
  <h1>${esc(f.client)}${peer ? ` — learn from ${esc(peer.client)}` : ' — practice leader'}</h1>
  <p class="sub">${esc(peer ? r.matchReason : r.practice ?? '')}</p>
  ${kpi}
  ${causes}
  ${prize}
  ${changes}
  ${tps}
  <p class="disc">Ticket-level PHI/PII is not in this pack. End-user or employee names, emails, phones · Patient, member, or personal account identifiers (PHI/PII) · Incident / ticket IDs and free-text comments · Generated SQL or row-level gold extracts.</p>
  ${noteBlock}
  <p class="disc">Prepared for ${esc(userEmail)} · Service Delivery Intelligence</p>
</body></html>`;
}

/** Open the report in a new tab + auto-print; fall back to .html download. */
export function openOrDownloadReport(html: string, filenameBase: string): void {
  const w = window.open('', '_blank');
  if (w) {
    w.document.open();
    w.document.write(html);
    w.document.close();
    w.focus();
    setTimeout(() => {
      try {
        w.print();
      } catch {
        /* user can print manually */
      }
    }, 350);
    return;
  }
  const blob = new Blob([html], { type: 'text/html' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `${filenameBase.replace(/\s+/g, '-').toLowerCase()}.html`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
