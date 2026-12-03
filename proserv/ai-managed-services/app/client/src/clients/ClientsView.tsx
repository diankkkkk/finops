/**
 * Clients — the book of business as a table (gold · dim_client).
 * One row per client from the scorecard: FCR, FCR vs cohort median, SLA,
 * dwell (avg MTTR hours), and a risk pill. Each row has Findings (→ the
 * Briefing filtered to that client; greyed out when none) and Benchmark.
 *
 * Read-only over /api/scorecard; refreshes live on dataMutated.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { FileUp, CheckCircle2 } from 'lucide-react';
import { fetchFindings, fetchScorecard } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import type { ClientScorecard, Finding, HealthStatus } from '@/shared/types';

const RISK_STYLE: Record<HealthStatus, string> = {
  at_risk: 'bg-[var(--danger-subtle)] text-[var(--danger-subtle-foreground)]',
  watch: 'bg-[var(--warning-subtle)] text-[var(--warning-subtle-foreground)]',
  healthy: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
  benchmark: 'bg-[var(--success-subtle)] text-[var(--success-subtle-foreground)]',
};
const RISK_LABEL: Record<HealthStatus, string> = {
  at_risk: 'HIGH',
  watch: 'WATCH',
  healthy: 'HEALTHY',
  benchmark: 'HEALTHY',
};

export function ClientsView() {
  const navigate = useNavigate();
  const [rows, setRows] = useState<ClientScorecard[]>([]);
  const [error, setError] = useState<string | null>(null);

  // Dummy "upload a new contract" affordance (demo-only — nothing is stored or
  // parsed; it just acknowledges the file so the manager can see the intended
  // flow: a new MSA would re-baseline that client's targets).
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [contractClient, setContractClient] = useState('');
  const [contractFile, setContractFile] = useState<string | null>(null);
  const [contractDone, setContractDone] = useState(false);

  const [findings, setFindings] = useState<Finding[]>([]);

  const load = useCallback(() => {
    // Findings naming each client — drives the Findings button.
    fetchFindings().then(setFindings).catch(() => {});
    fetchScorecard()
      .then(setRows)
      .catch((e) => setError(String(e?.message ?? e)));
  }, []);
  useEffect(() => load(), [load]);
  useEffect(() => dataMutated.subscribe(load), [load]);

  // Cohort FCR median = median of the non-affected clients, so "vs cohort"
  // on each row reads against the same baseline the briefing uses.
  const cohortFcr = useMemo(() => {
    const xs = rows
      .filter((r) => !r.isAffected)
      .map((r) => r.fcrPct)
      .sort((a, b) => a - b);
    if (!xs.length) return 0;
    const mid = Math.floor(xs.length / 2);
    return xs.length % 2 ? xs[mid] : (xs[mid - 1] + xs[mid]) / 2;
  }, [rows]);

  // Tier then FCR, so tier-1 accounts head the list like the screenshot.
  const sorted = useMemo(
    () => [...rows].sort((a, b) => a.tier - b.tier || a.fcrPct - b.fcrPct),
    [rows],
  );

  // "Findings" opens the Briefing filtered to the client (same as the
  // Client Profile button). Greyed out when no finding names the client.
  const hasFindings = (clientName: string) =>
    findings.some((f) => f.clientsAffected.includes(clientName));

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10">
        <div className="mb-5">
          <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
            Clients
          </h1>
        </div>

        {error && (
          <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive mb-4">
            {error}
          </div>
        )}

        <div className="rounded-xl border border-border bg-card overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-[var(--severity-danger)] text-white text-[11px] uppercase tracking-[0.1em]">
                  <Th className="text-left pl-5">Client</Th>
                  <Th>Tier</Th>
                  <Th>FCR</Th>
                  <Th>vs cohort</Th>
                  <Th>SLA</Th>
                  <Th>Dwell</Th>
                  <Th className="text-left">Risk</Th>
                  <Th className="w-px pl-4 pr-5 border-l border-white/30" />
                </tr>
              </thead>
              <tbody className="divide-y divide-border">
                {sorted.map((c) => {
                  const delta = Number((c.fcrPct - cohortFcr).toFixed(1));
                  const up = delta >= 0;
                  return (
                    <tr key={c.clientName} className="hover:bg-muted/40">
                      <td className="pl-5 py-3.5 font-medium text-foreground whitespace-nowrap">
                        {c.clientName}
                      </td>
                      <td className="py-3.5 text-center text-muted-foreground">
                        {c.tier}
                      </td>
                      <td className="py-3.5 text-center tabular-nums">
                        {c.fcrPct}%
                      </td>
                      <td
                        className={`py-3.5 text-center tabular-nums font-medium ${
                          up
                            ? 'text-[var(--success-subtle-foreground)]'
                            : 'text-[var(--severity-danger)]'
                        }`}
                      >
                        {up ? '+' : ''}
                        {delta} pts
                      </td>
                      <td className="py-3.5 text-center tabular-nums">
                        {c.slaAttainmentPct}%
                      </td>
                      <td className="py-3.5 text-center tabular-nums text-muted-foreground">
                        {c.dwellHours}h
                      </td>
                      <td className="py-3.5">
                        <span
                          className={`inline-block px-2.5 py-0.5 rounded-full text-[10px] font-semibold uppercase tracking-wider ${RISK_STYLE[c.healthStatus]}`}
                        >
                          {RISK_LABEL[c.healthStatus]}
                        </span>
                      </td>
                      <td className="w-px whitespace-nowrap pl-4 pr-5 py-3.5 border-l border-border">
                        <div className="flex items-center gap-2">
                          <button
                            onClick={() =>
                              navigate(
                                `/clients/${encodeURIComponent(c.clientName)}`,
                              )
                            }
                            className="px-3 py-1.5 rounded-lg bg-[var(--severity-danger)] text-white text-xs font-semibold hover:opacity-90 transition-opacity"
                          >
                            Profile
                          </button>
                          <button
                            onClick={() =>
                              navigate(`/?client=${encodeURIComponent(c.clientName)}#findings`)
                            }
                            disabled={!hasFindings(c.clientName)}
                            title={
                              hasFindings(c.clientName)
                                ? `Briefing filtered to ${c.clientName}`
                                : 'No findings name this client'
                            }
                            className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium text-foreground hover:border-foreground/40 transition-colors disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:border-border"
                          >
                            Findings
                          </button>
                          <button
                            onClick={() => navigate('/benchmarking')}
                            className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium text-foreground hover:border-foreground/40 transition-colors"
                          >
                            Benchmark
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>

        {/* Upload a new contract — DEMO-ONLY stub. No file is stored or parsed;
            this shows the intended flow (a new MSA re-baselines the client's
            tracked targets) without wiring a backend. */}
        <div className="mt-4 rounded-xl border border-dashed border-border bg-card p-4 sm:p-5">
          <div className="flex items-start gap-3">
            <span className="size-10 rounded-lg flex items-center justify-center shrink-0 bg-muted text-muted-foreground">
              <FileUp className="size-5" />
            </span>
            <div className="min-w-0 flex-1">
              <div className="text-sm font-semibold text-foreground">
                Upload a New Contract
              </div>
              <p className="text-xs text-muted-foreground mt-0.5 mb-3">
                Attach a signed MSA / SOW to re-baseline the SLA, FCR and
                dwell targets this client is tracked against. New terms take
                effect from the next nightly portfolio scan.
              </p>

              {!contractDone ? (
                <div className="flex items-center gap-2 flex-wrap">
                  <select
                    value={contractClient}
                    onChange={(e) => setContractClient(e.target.value)}
                    className="rounded-lg border border-border bg-background px-3 py-1.5 text-sm outline-none"
                  >
                    <option value="">Select client…</option>
                    {rows.map((r) => (
                      <option key={r.clientName} value={r.clientName}>
                        {r.clientName}
                      </option>
                    ))}
                  </select>

                  <button
                    onClick={() => fileRef.current?.click()}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg border border-border text-sm font-medium text-foreground hover:border-foreground/40 transition-colors"
                  >
                    <FileUp className="size-3.5" />
                    {contractFile ?? 'Choose file (PDF)'}
                  </button>
                  <input
                    ref={fileRef}
                    type="file"
                    accept=".pdf,.doc,.docx"
                    className="hidden"
                    onChange={(e) =>
                      setContractFile(e.target.files?.[0]?.name ?? null)
                    }
                  />

                  <button
                    disabled={!contractClient || !contractFile}
                    onClick={() => setContractDone(true)}
                    className="px-4 py-1.5 rounded-lg bg-[var(--severity-danger)] text-white text-sm font-semibold hover:opacity-90 disabled:opacity-40 disabled:cursor-not-allowed"
                  >
                    Upload contract
                  </button>
                </div>
              ) : (
                <div className="flex items-center gap-2 text-sm">
                  <CheckCircle2 className="size-4 text-[var(--success-subtle-foreground)]" />
                  <span className="text-[var(--success-subtle-foreground)] font-medium">
                    {contractFile} queued for {contractClient}
                  </span>
                  <span className="text-muted-foreground">
                    — targets re-baseline on the next scan (demo — not stored).
                  </span>
                  <button
                    onClick={() => {
                      setContractDone(false);
                      setContractFile(null);
                      setContractClient('');
                    }}
                    className="ml-2 text-xs text-muted-foreground hover:text-foreground underline"
                  >
                    Upload another
                  </button>
                </div>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function Th({
  children,
  className = '',
}: {
  children?: React.ReactNode;
  className?: string;
}) {
  return (
    <th className={`py-2.5 px-2 font-semibold text-center ${className}`}>
      {children}
    </th>
  );
}
