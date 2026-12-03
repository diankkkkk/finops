/**
 * Comparison report — "Learn from a peer" pack for the Client Manager.
 *
 * Rendered inline when "Get comparison report" is clicked on the Benchmarking
 * page. Names ONE comparable peer (peerReport.ts: same practice, same ITSM tool
 * where possible, best FCR — or the single client picked in Compare with),
 * then shows: what that peer does differently (operating choices), why the gap
 * exists (diagnosed causes from the client's own findings), what closing it is
 * worth per month, the ordered change list, and client-safe talking points
 * (peer anonymised). Privacy notice + share controls as before. Nothing is
 * sent anywhere until the user acts.
 */
import { useState } from 'react';
import { Link } from 'react-router';
import type { ClientScorecard, Finding, PeerReport, ReportOps, ReportPayload } from '@/shared/types';
import { buildReportHtml, openOrDownloadReport } from './reportDoc';
import { fmtUsd0 } from './peerReport';
import { saveReport } from '@/lib/reports';

/** Redacts emails, phone numbers and incident ids from the free-text note
 *  before it is stored or rendered into the report (the placeholder promises this). */
export function redactNote(s: string): string {
  return s
    .replace(/[\w.+-]+@[\w-]+(\.[\w-]+)+/g, '[email]')
    .replace(/\+?\d[\d\s().-]{7,}\d/g, '[phone]')
    .replace(/\bINC[-_]?\d+\b/gi, '[incident]');
}


export function ComparisonReport({
  focus,
  benchName,
  focusKpis,
  benchKpis,
  allKpis,
  findings,
  focusOps,
  benchOps,
  userEmail,
  report,
}: {
  focus: ClientScorecard;
  benchName: string;
  focusKpis: { fcr: number; cost: number; backlog: number };
  benchKpis: { fcr: number; cost: number; backlog: number };
  allKpis: { fcr: number; cost: number; backlog: number };
  /** The focus client's own findings. */
  findings: Finding[];
  focusOps: ReportOps | null;
  benchOps: ReportOps | null;
  userEmail: string;
  report: PeerReport;
}) {
  const [note, setNote] = useState('');
  const [emailed, setEmailed] = useState(false);

  const [downloaded, setDownloaded] = useState(false);

  const ranked = [...findings]
    .sort((a, b) => (b.confidence ?? 0) - (a.confidence ?? 0))
    .slice(0, 3);

  // Snapshot everything the report needs so it re-renders identically later
  // (from the Reports tab) even after the live scorecard moves on.
  function toPayload(): ReportPayload {
    return {
      focusClient: focus.clientName,
      benchName,
      slaAttainmentPct: focus.slaAttainmentPct,
      focusKpis,
      benchKpis,
      allKpis,
      note: redactNote(note),
      peer: report,
      focusOps,
      benchOps,
      findings: ranked.map((f) => ({
        findingId: f.findingId,
        domain: f.domain,
        confidence: f.confidence ?? 0,
        title: f.title,
        summary: f.summary,
        recommendedAction: f.recommendedAction ?? f.topAction ?? null,
        expectedImpact: f.expectedImpact || null,
      })),
    };
  }

  // Persist the generated report to app.reports as an audit record (the Reports
  // tab is hidden from the demo; best-effort — a failed
  // save must not block the download the user asked for).
  function persist() {
    saveReport({
      title: `${focus.clientName} vs ${report.peer?.client ?? benchName}`,
      focusClient: focus.clientName,
      benchName,
      payload: toPayload(),
    }).catch(() => {});
  }

  function downloadReport() {
    const html = buildReportHtml(toPayload(), userEmail);
    openOrDownloadReport(html, `comparison-report-${focus.clientName}`);
    persist();
    setDownloaded(true);
  }

  return (
    <div className="mt-4 rounded-xl border border-border bg-background overflow-hidden print:border-0">
      <div className="p-4 sm:p-5 space-y-5">
        <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)]">
          Review suggestions first (not shared yet)
        </div>

        <PeerReportBody r={report} />

        {/* privacy notice */}
        <p className="text-[11px] leading-relaxed text-muted-foreground">
          Ticket-level PHI/PII is not in this pack. End-user or employee names,
          emails, phones · Patient, member, or personal account identifiers
          (PHI/PII) · Incident / ticket IDs and free-text comments · Generated
          SQL or row-level gold extracts
        </p>

        {/* share */}
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-1">
            Then share
          </div>
          <p className="text-sm text-muted-foreground">
            If these steps look right, email the PDF to {userEmail}.
          </p>
          <p className="text-sm text-muted-foreground mt-1">
            {emailed ? (
              <span className="text-[var(--success-subtle-foreground)] font-medium">
                Sent to {userEmail} (demo — nothing actually left the app).
              </span>
            ) : (
              'Not emailed yet.'
            )}
          </p>

          <div className="mt-3 flex items-center gap-2 flex-wrap print:hidden">
            <input
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Optional note (emails, phones, and incident IDs are redacted)"
              className="flex-1 min-w-[16rem] rounded-lg border border-border bg-card px-3 py-2 text-sm outline-none placeholder:text-muted-foreground"
            />
            <button
              onClick={() => {
                persist();
                setEmailed(true);
              }}
              className="px-4 py-2 rounded-lg bg-[var(--severity-danger)] text-white text-sm font-semibold hover:opacity-90"
            >
              Email PDF to {userEmail}
            </button>
            <button
              onClick={downloadReport}
              className="px-4 py-2 rounded-lg border border-border text-sm font-medium text-foreground hover:border-foreground/40"
            >
              {downloaded ? 'Report generated ✓' : 'Download PDF'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

const pct = (n: number) => `${n.toFixed(1)}%`;
const eyebrow = 'text-xs font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-2';

function PeerReportBody({ r }: { r: PeerReport }) {
  const f = r.focus;
  const p = r.peer;
  if (!p) {
    return (
      <div className="space-y-3">
        <div className="rounded-lg bg-muted/60 p-4">
          <div className="text-sm font-semibold text-foreground">{f.client} is the peer others should learn from</div>
          <div className="text-xs text-muted-foreground mt-1">
            {r.matchReason} ({pct(f.fcr)}), so there is no better same-practice client to copy.
            {f.intake && <> It runs a {f.intake} intake</>}
            {f.kbPct != null && <>, knowledge articles on {pct(f.kbPct)} of incidents</>}
            {f.autoResolvePct != null && <>, {pct(f.autoResolvePct)} auto-resolved</>}.
          </div>
        </div>
        {r.learners.length > 0 && (
          <div className="text-sm text-foreground">
            <span className="font-semibold">Clients that would use {f.client} as their peer:</span> {r.learners.join(', ')}.
          </div>
        )}
        <Causes r={r} />
      </div>
    );
  }
  const kpis: Array<{ label: string; f: string; p: string; worse: boolean }> = [
    { label: 'First-contact resolution', f: pct(f.fcr), p: pct(p.fcr), worse: f.fcr < p.fcr },
    { label: 'Handoffs per incident', f: f.handoffs.toFixed(2), p: p.handoffs.toFixed(2), worse: f.handoffs > p.handoffs },
    { label: 'Cost per ticket', f: `$${f.costPerTicket.toFixed(0)}`, p: `$${p.costPerTicket.toFixed(0)}`, worse: f.costPerTicket > p.costPerTicket },
    { label: 'Open backlog', f: String(Math.round(f.backlog)), p: String(Math.round(p.backlog)), worse: f.backlog > p.backlog },
  ];
  const prize = [
    r.prize.firstContact ? `${r.prize.firstContact.toLocaleString()} more incidents resolved at first contact` : null,
    r.prize.handoffs ? `${r.prize.handoffs.toLocaleString()} fewer handoffs` : null,
    r.prize.costMonthUsd ? `${fmtUsd0(r.prize.costMonthUsd)} lower cost to serve` : null,
  ].filter(Boolean) as string[];

  return (
    <div className="space-y-5">
      {/* the peer */}
      <div className="rounded-lg bg-muted/60 p-4">
        <div className="text-[10px] font-semibold uppercase tracking-[0.12em] text-muted-foreground mb-1">Learn from</div>
        <div className="text-base font-semibold text-foreground">{p.client}</div>
        <div className="text-xs text-muted-foreground mt-0.5">{r.matchReason}.</div>
        <div className="mt-3 grid grid-cols-2 sm:grid-cols-4 gap-2">
          {kpis.map((k) => (
            <div key={k.label} className="rounded-md bg-background px-3 py-2">
              <div className="text-[10px] text-muted-foreground">{k.label}</div>
              <div className="text-sm tabular-nums">
                <span className={k.worse ? 'font-semibold text-[var(--severity-danger)]' : 'font-semibold text-foreground'}>{k.f}</span>
                <span className="text-muted-foreground"> vs {k.p}</span>
              </div>
            </div>
          ))}
        </div>
      </div>

      {/* what's different */}
      <div>
        <div className={eyebrow}>What {p.client} does differently</div>
        {r.diffs.length === 0 ? (
          <div className="text-sm text-muted-foreground">
            No measurable difference in intake design, knowledge-article use, auto-resolution or routing — the gap sits in the causes below.
          </div>
        ) : (
          <div className="rounded-lg border border-border overflow-hidden">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-muted/60 text-[11px] uppercase tracking-[0.08em] text-muted-foreground">
                  <th className="text-left font-semibold px-4 py-2">Operating choice</th>
                  <th className="text-right font-semibold px-4 py-2">{f.client}</th>
                  <th className="text-right font-semibold px-4 py-2">{p.client}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {r.diffs.map((d) => (
                  <tr key={d.key}>
                    <td className="px-4 py-2 text-foreground">{d.label}</td>
                    <td className="px-4 py-2 text-right tabular-nums font-medium text-[var(--severity-danger)]">{d.focus}</td>
                    <td className="px-4 py-2 text-right tabular-nums text-foreground">{d.peer}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <Causes r={r} />

      {/* the prize */}
      {prize.length > 0 && (
        <div className="rounded-lg border border-border p-4">
          <div className={eyebrow}>What closing the gap is worth</div>
          <div className="text-sm text-foreground">
            At {p.client}'s rates and {f.client}'s current volume ({f.incidents30d} incidents in 30 days), each month: {prize.join(' · ')}.
          </div>
        </div>
      )}

      {/* what to change */}
      <div>
        <div className={eyebrow}>What the Client Manager should change, in order</div>
        {r.changes.length === 0 ? (
          <div className="text-sm text-muted-foreground">Nothing to change beyond monitoring.</div>
        ) : (
          <ol className="space-y-2">
            {r.changes.map((c, i) => (
              <li key={i} className="rounded-lg border border-border p-3 flex gap-3">
                <span className="text-xs font-semibold text-muted-foreground tabular-nums mt-0.5">{String(i + 1).padStart(2, '0')}</span>
                <div className="min-w-0">
                  <div className="text-sm font-semibold text-foreground">{c.title}</div>
                  <div className="text-xs text-muted-foreground mt-0.5">{c.why}</div>
                  <div className="text-[11px] text-muted-foreground mt-1">
                    {c.source === 'finding' ? (
                      <>
                        Fixes a diagnosed cause{c.impact ? <> · expected {c.impact}</> : null} ·{' '}
                        <Link to={`/investigations/${encodeURIComponent(c.findingId ?? "")}`} className="underline hover:text-foreground">
                          open {c.findingId}
                        </Link>
                      </>
                    ) : (
                      <>Copies how {p.client} operates</>
                    )}
                  </div>
                </div>
              </li>
            ))}
          </ol>
        )}
      </div>

      {/* talking points */}
      <div className="rounded-lg bg-muted/60 p-4">
        <div className={eyebrow}>What to say to the client</div>
        <ul className="list-disc pl-5 space-y-1 text-sm text-foreground">
          {r.talkingPoints.map((t) => (
            <li key={t}>{t}</li>
          ))}
        </ul>
        <div className="text-[11px] text-muted-foreground mt-2">The peer is never named in what you share with the client.</div>
      </div>
    </div>
  );
}

function Causes({ r }: { r: PeerReport }) {
  if (!r.causes.length) return null;
  return (
    <div>
      <div className={eyebrow}>Why the gap exists — diagnosed at {r.focus.client}</div>
      <ul className="space-y-1.5">
        {r.causes.map((c, i) => (
          <li key={i} className="text-sm text-foreground">
            {c.statement} <span className="text-[11px] text-muted-foreground">({c.findingId})</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
