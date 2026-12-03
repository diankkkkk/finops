// Real, formatted compliance export for the escalation audit trail (MP 4.0 · S2).
// Dependency-free: renders a print-styled document inside a HIDDEN iframe and invokes
// the browser print dialog → "Save as PDF". The iframe is off-screen, so no raw HTML
// tab is ever shown on stage; the user only sees the formatted print preview. Tuned to
// fit on a single US-letter page.
export interface CompliancePdfInput {
  title: string;
  strategy: string;
  breachHeadline: string;
  asOf: string;
  severity?: string;
  lineage?: string;
  memo?: { subject: string; to: string; from: string; body: string };
  steps: { who: string; what: string; src: string; ts: string }[];
  approvals: { role: string; approver: string; at: string }[];
  fileName: string;
}

const esc = (s: string) =>
  String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');

export function exportCompliancePdf(input: CompliancePdfInput): void {
  const generated = new Date().toISOString().slice(0, 19).replace('T', ' ');

  const meta: [string, string][] = [
    ['Strategy', input.strategy],
    ['As of', input.asOf],
    ['Severity', input.severity || '—'],
    ['Lineage', input.lineage || '—'],
  ];

  const stepsHtml = input.steps
    .map(
      (s, i) => `
      <div class="step">
        <div class="step-head"><span class="step-who">${i + 1}. ${esc(s.who)}</span><span class="step-ts">${esc(s.ts)}</span></div>
        <div class="step-what">${esc(s.what)} &nbsp;<code>${esc(s.src)}</code></div>
      </div>`,
    )
    .join('');

  const memoHtml = input.memo
    ? `
    <h2>Escalation memo</h2>
    <div class="memo">
      <p class="memo-subject">${esc(input.memo.subject)}</p>
      <p class="memo-meta">From: ${esc(input.memo.from)} &nbsp;·&nbsp; To: ${esc(input.memo.to)}</p>
      ${input.memo.body
        .split('\n')
        .filter((l) => l.trim())
        .map((l) => {
          const clean = esc(l.replace(/\*\*/g, ''));
          const m = clean.match(/^([^:]+:)(.*)$/);
          return m ? `<p><strong>${m[1]}</strong>${m[2]}</p>` : `<p>${clean}</p>`;
        })
        .join('')}
    </div>`
    : '';

  const approvalsHtml = input.approvals.length
    ? `
    <h2>Maker-checker approvals</h2>
    <table class="approvals"><tbody>
      ${input.approvals
        .map(
          (a) =>
            `<tr><td class="ap-role">${esc(a.role)}</td><td>${esc(a.approver)}</td><td class="ap-at">${esc(a.at)}</td></tr>`,
        )
        .join('')}
    </tbody></table>`
    : '';

  const html = `<!doctype html><html><head><meta charset="utf-8"><title>${esc(input.fileName)}</title>
<style>
  @page { size: letter; margin: 0.5in; }
  * { box-sizing: border-box; }
  html, body { margin: 0; }
  body { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; color: #0f172a; font-size: 10px; line-height: 1.4; }
  .bar { background: #0f172a; color: #fff; padding: 14px 18px; border-radius: 6px; margin-bottom: 14px; }
  .bar h1 { margin: 0; font-size: 16px; }
  .bar .sub { color: #cbd5e1; font-size: 9px; margin-top: 3px; }
  .meta { display: grid; grid-template-columns: 80px 1fr 80px 1fr; row-gap: 3px; column-gap: 8px; margin-bottom: 12px; }
  .meta dt { color: #64748b; font-weight: 600; margin: 0; }
  .meta dd { margin: 0; }
  h2 { color: #2563eb; font-size: 10px; text-transform: uppercase; letter-spacing: .04em; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; margin: 14px 0 8px; }
  p { margin: 0 0 6px; }
  .step { margin-bottom: 7px; padding-left: 10px; border-left: 2px solid #c7d2fe; }
  .step-head { display: flex; justify-content: space-between; }
  .step-who { font-weight: 700; }
  .step-ts, .ap-at { color: #64748b; font-family: ui-monospace, Menlo, monospace; font-size: 9px; }
  .step-what { color: #475569; }
  .step-what code, .memo code { color: #64748b; font-family: ui-monospace, Menlo, monospace; font-size: 9px; }
  .memo { border: 1px solid #e2e8f0; border-radius: 6px; padding: 12px 14px; background: #f8fafc; }
  .memo-subject { font-weight: 700; font-size: 11px; margin: 0 0 3px; }
  .memo-meta { color: #64748b; font-size: 9px; margin: 0 0 8px; }
  table.approvals { width: 100%; border-collapse: collapse; }
  table.approvals td { padding: 4px 0; border-bottom: 1px solid #eef2f7; }
  .ap-role { font-weight: 700; width: 130px; }
  .footer { margin-top: 16px; padding-top: 8px; border-top: 1px solid #e2e8f0; color: #64748b; font-size: 8px; }
</style></head>
<body>
  <div class="bar"><h1>${esc(input.title)}</h1><div class="sub">${esc(input.strategy)} &nbsp;·&nbsp; Generated ${esc(generated)}</div></div>
  <dl class="meta">${meta.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join('')}</dl>
  <h2>Breach summary</h2>
  <p>${esc(input.breachHeadline)}</p>
  <h2>Agent audit trail</h2>
  ${stepsHtml}
  ${memoHtml}
  ${approvalsHtml}
  <div class="footer">Generated from governed Unity Catalog data · approvals persisted to Lakebase (app.escalation_approvals). System-generated compliance record.</div>
</body></html>`;
  printDocument(html);
}

// Shared: render an HTML doc off-screen in a hidden iframe and invoke the print
// dialog from it — no visible raw-HTML tab on stage, straight to "Save as PDF".
function printDocument(html: string): void {
  const iframe = document.createElement('iframe');
  iframe.setAttribute('aria-hidden', 'true');
  iframe.style.cssText = 'position:fixed;right:0;bottom:0;width:0;height:0;border:0;visibility:hidden;';
  document.body.appendChild(iframe);

  const cleanup = () => {
    setTimeout(() => iframe.parentNode && iframe.parentNode.removeChild(iframe), 1000);
  };
  iframe.onload = () => {
    const win = iframe.contentWindow;
    if (!win) return;
    win.focus();
    win.print();
    win.onafterprint = cleanup;
    setTimeout(cleanup, 60000);
  };
  const idoc = iframe.contentWindow?.document;
  if (!idoc) return;
  idoc.open();
  idoc.write(html);
  idoc.close();
}

// ── Client one-pager PDF (Portfolio Construction) ─────────────────────────────────
export interface OnePagerPdfInput {
  title: string;
  subtitle: string;
  narrative: string[]; // the full-arc story: breach → why → forward signal → decision
  metrics: { label: string; value: string }[];
  checks: { label: string; detail: string; ok: boolean }[];
  points: string[];
  fileName: string;
}

export function exportOnePagerPdf(input: OnePagerPdfInput): void {
  const generated = new Date().toISOString().slice(0, 10);
  const html = `<!doctype html><html><head><meta charset="utf-8"><title>${esc(input.fileName)}</title>
<style>
  @page { size: letter; margin: 0.6in; }
  * { box-sizing: border-box; }
  html, body { margin: 0; }
  body { font-family: -apple-system, "Helvetica Neue", Arial, sans-serif; color: #0f172a; font-size: 11px; line-height: 1.5; }
  .bar { background: #0f172a; color: #fff; padding: 16px 20px; border-radius: 6px; margin-bottom: 16px; }
  .bar h1 { margin: 0; font-size: 17px; }
  .bar .sub { color: #cbd5e1; font-size: 10px; margin-top: 4px; }
  h2 { color: #2563eb; font-size: 10px; text-transform: uppercase; letter-spacing: .04em; border-bottom: 1px solid #e2e8f0; padding-bottom: 4px; margin: 16px 0 10px; }
  p { margin: 0 0 7px; }
  .metrics { display: grid; grid-template-columns: repeat(4, 1fr); gap: 10px; }
  .metric .l { color: #64748b; font-size: 9px; text-transform: uppercase; letter-spacing: .03em; }
  .metric .v { font-size: 15px; font-weight: 700; }
  .check { display: flex; align-items: center; gap: 8px; padding: 5px 0; border-bottom: 1px solid #eef2f7; }
  .check .ok { color: #059669; font-weight: 700; } .check .no { color: #94a3b8; font-weight: 700; }
  .check .lab { flex: 1; } .check .det { color: #64748b; font-size: 10px; }
  ul.points { margin: 0; padding-left: 16px; } ul.points li { margin-bottom: 5px; font-style: italic; }
  .footer { margin-top: 18px; padding-top: 8px; border-top: 1px solid #e2e8f0; color: #64748b; font-size: 8px; }
</style></head>
<body>
  <div class="bar"><h1>${esc(input.title)}</h1><div class="sub">${esc(input.subtitle)} &nbsp;·&nbsp; ${esc(generated)}</div></div>
  <h2>Summary</h2>
  ${input.narrative.map((p) => `<p>${esc(p)}</p>`).join('')}
  <h2>Post-trade summary</h2>
  <div class="metrics">
    ${input.metrics.map((m) => `<div class="metric"><div class="l">${esc(m.label)}</div><div class="v">${esc(m.value)}</div></div>`).join('')}
  </div>
  <h2>Constraint checks</h2>
  ${input.checks
    .map(
      (c) =>
        `<div class="check"><span class="${c.ok ? 'ok' : 'no'}">${c.ok ? '✓' : '○'}</span><span class="lab">${esc(c.label)}</span><span class="det">${esc(c.detail)}</span></div>`,
    )
    .join('')}
  <h2>Rationale</h2>
  <ul class="points">${input.points.map((p) => `<li>${esc(p)}</li>`).join('')}</ul>
  <div class="footer">Governed, citable output — every input carries Unity Catalog lineage. System-generated client summary.</div>
</body></html>`;
  printDocument(html);
}
