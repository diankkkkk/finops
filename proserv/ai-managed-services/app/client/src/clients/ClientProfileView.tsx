/**
 * Client Profile — a dedicated page per client, reached from the Clients tab's
 * "Profile" button. Shows how the account is trending against its CONTRACT
 * targets: KPI tiles (current vs contract, with a trend arrow), weekly trend
 * line charts (FCR, handoffs/incident, open backlog) with the contract target
 * drawn as a reference, and an inline Genie chat (on-page) scoped to this client so a
 * manager can ask about the account in natural language.
 *
 * Data: /api/charts/client_weekly (per-client weekly series, filtered to this
 * client in the browser) + /api/scorecard (current snapshot). Contract targets
 * (SLA/FCR/dwell + handoff ceiling) come LIVE from the client's MSA/SOW on the
 * scorecard (gold_client_scorecard ← silver_contract), not scripted per-tier.
 * A missing target renders '—' (no fallbacks). Handoffs have no contract
 * field, so they're compared to the computed cohort norm (median of
 * unaffected clients). Trend = latest complete week vs `briefing_trend_weeks`
 * earlier; escalate/renewal thresholds come from the rules registry.
 */
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useParams, useNavigate } from 'react-router';
import { ArrowLeft, TrendingUp, TrendingDown, Minus } from 'lucide-react';
import { LineChart } from '@databricks/appkit-ui/react';
import { fetchFindings, fetchScorecard } from '@/lib/findings';
import { BRAND_PALETTE } from '@/lib/brand';
import { HealthBadge, TierBadge } from '@/shared/badges';
import { dockController } from '@/chat/dockController';
import { usePageAssistant } from '@/chat/pageContext';
import { breachPrevention } from '@/findings/recommendations';
import type { ClientScorecard, Finding } from '@/shared/types';
import { useRules } from '@/lib/useInsights';
import { titleCase } from '@/lib/titleCase';

type WeekRow = {
  client_name: string;
  week: string;
  incidents: number;
  fcr_pct: number;
  handoffs_per_incident: number;
  mttr_hours: number;
  sla_attainment_pct: number;
  open_backlog: number;
  credits_usd: number;
};

const median = (xs: number[]): number | null => {
  if (!xs.length) return null;
  const v = [...xs].sort((a, b) => a - b);
  const m = Math.floor(v.length / 2);
  return Number((v.length % 2 ? v[m] : (v[m - 1] + v[m]) / 2).toFixed(2));
};

function useClientWeekly(clientName: string | undefined) {
  const [rows, setRows] = useState<WeekRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    fetch('/api/charts/client_weekly')
      .then(async (r) => {
        const b = await r.json();
        if (!r.ok) throw new Error(b?.error ?? `HTTP ${r.status}`);
        return (b.data ?? []) as WeekRow[];
      })
      .then((d) => alive && setRows(d.filter((x) => x.client_name === clientName)))
      .catch((e) => alive && setError(String(e?.message ?? e)));
    return () => {
      alive = false;
    };
  }, [clientName]);
  return { rows, error };
}

export function ClientProfileView() {
  const { name } = useParams();
  const clientName = name ? decodeURIComponent(name) : undefined;
  const navigate = useNavigate();

  const [scorecard, setScorecard] = useState<ClientScorecard[]>([]);
  const load = useCallback(() => {
    fetchScorecard().then(setScorecard).catch(() => {});
  }, []);
  useEffect(() => load(), [load]);

  const client = useMemo(
    () => scorecard.find((c) => c.clientName === clientName) ?? null,
    [scorecard, clientName],
  );
  const { rows, error } = useClientWeekly(clientName);
  const rules = useRules();
  const [findings, setFindings] = useState<Finding[]>([]);
  useEffect(() => {
    fetchFindings().then(setFindings).catch(() => {});
  }, [clientName]);

  // Cohort = unaffected clients (computed medians); best = the benchmark client.
  const cohort = useMemo(() => {
    const peers = scorecard.filter((c) => !c.isAffected);
    return {
      handoffs: median(peers.map((c) => c.handoffsPerIncident)),
      fcr: median(peers.map((c) => c.fcrPct)),
    };
  }, [scorecard]);
  // The benchmark pattern finding carries the computed intake design + action;
  // best = the client it names, else the lowest-handoff benchmark client.
  const patternFinding = findings.find((f) => f.severity === 'pattern') ?? null;
  const best = useMemo(() => {
    const named = patternFinding?.rootCause?.benchmarkClient;
    return (
      (named && scorecard.find((c) => c.clientName === named)) ||
      [...scorecard]
        .filter((c) => c.healthStatus === 'benchmark')
        .sort((x, y) => x.handoffsPerIncident - y.handoffsPerIncident)[0] ||
      null
    );
  }, [scorecard, patternFinding]);
  const topFinding =
    findings.find(
      (f) =>
        f.severity !== 'pattern' &&
        f.status !== 'concluded' &&
        !!clientName &&
        f.clientsAffected.includes(clientName),
    ) ?? null;

  const hasFindings =
    !!clientName && findings.some((f) => f.clientsAffected.includes(clientName));

  usePageAssistant(
    clientName
      ? {
          label: clientName,
          starters: [
            `How has ${clientName}'s FCR and open backlog trended over the last 8 weeks?`,
            `Which incident categories drive ${clientName}'s SLA breaches?`,
            `How much service credit is ${clientName} exposed to?`,
          ],
        }
      : null,
  );

  if (!clientName) {
    return <div className="p-8 text-sm text-muted-foreground">No client selected.</div>;
  }

  const prevention = client
    ? breachPrevention(client, {
        escalateDays: rules?.breach_escalate_now_days ?? null,
        topAction: topFinding?.recommendedAction ?? topFinding?.topAction ?? null,
      })
    : null;
  const escalateDays = rules?.breach_escalate_now_days ?? null;
  const renewalHorizon = rules?.renewal_risk_horizon_days ?? null;

  // Trend = latest complete week vs N weeks earlier (rule), raw direction.
  const n = rules?.briefing_trend_weeks ?? null;
  const last = rows[rows.length - 1];
  const first = n != null && rows.length > n ? rows[rows.length - 1 - n] : undefined;
  const trend = (key: keyof WeekRow): number =>
    first && last ? Number(last[key]) - Number(first[key]) : 0;
  const trendNote = first && n ? `${n}-wk trend` : '';

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10 space-y-6">
        {/* header */}
        <div>
          <button
            onClick={() => navigate('/clients')}
            className="inline-flex items-center gap-1 text-sm font-semibold text-[var(--severity-danger)] hover:opacity-80 mb-1"
          >
            <ArrowLeft className="size-4" /> Clients
          </button>
          <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)]">
            Client Profile · Trend vs Contract
          </div>
          <div className="flex items-center gap-3 mt-1 flex-wrap">
            <h1 className="display text-4xl font-semibold tracking-tight text-foreground">
              {clientName}
            </h1>
            {client && <TierBadge tier={client.tier} />}
            {client && <HealthBadge status={client.healthStatus} />}
            {client && (
              <span className="text-sm text-muted-foreground">{client.region}</span>
            )}
            {client?.practice && (
              <span className="text-sm text-muted-foreground">· {client.practice}</span>
            )}
            {/* onward links so the profile isn't a dead end */}
            <div className="ml-auto flex items-center gap-2">
              <button
                onClick={() => navigate(`/?client=${encodeURIComponent(clientName)}#findings`)}
                disabled={!hasFindings}
                title={hasFindings ? `Briefing filtered to ${clientName}` : 'No findings name this client'}
                className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium text-foreground hover:border-foreground/40 transition-colors disabled:opacity-40 disabled:cursor-not-allowed disabled:hover:border-border"
              >
                View findings
              </button>
              <button
                onClick={() => navigate('/benchmarking')}
                className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium text-foreground hover:border-foreground/40 transition-colors"
              >
                Benchmark
              </button>
            </div>
          </div>
        </div>

        {error && (
          <div className="rounded-lg border border-destructive/40 bg-destructive/5 px-4 py-3 text-sm text-destructive">
            {error}
          </div>
        )}

        {/* KPI vs contract */}
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 sm:gap-4">
          <KpiVsContract
            label="SLA attainment"
            value={client ? `${client.slaAttainmentPct}%` : '—'}
            target={client?.slaTargetPct != null ? `${client.slaTargetPct}% contract` : null}
            ok={client?.slaTargetPct != null ? client.slaAttainmentPct >= client.slaTargetPct : null}
            trend={trend('sla_attainment_pct')}
            trendNote={trendNote}
          />
          <KpiVsContract
            label="First-contact res."
            value={client ? `${client.fcrPct}%` : '—'}
            target={client?.fcrTargetPct != null ? `${client.fcrTargetPct}% target` : null}
            ok={client?.fcrTargetPct != null ? client.fcrPct >= client.fcrTargetPct : null}
            trend={trend('fcr_pct')}
            trendNote={trendNote}
          />
          <KpiVsContract
            label="Dwell (avg MTTR)"
            value={client ? `${client.dwellHours}h` : '—'}
            target={client?.dwellTargetHours != null ? `${client.dwellTargetHours}h target` : null}
            ok={client?.dwellTargetHours != null ? client.dwellHours <= client.dwellTargetHours : null}
            trend={trend('mttr_hours')}
            trendNote={trendNote}
          />
          <KpiVsContract
            label="Handoffs / incident"
            value={client ? client.handoffsPerIncident.toFixed(2) : '—'}
            target={cohort.handoffs != null ? `${cohort.handoffs} cohort norm` : null}
            ok={client && cohort.handoffs != null ? client.handoffsPerIncident <= cohort.handoffs : null}
            trend={trend('handoffs_per_incident')}
            trendNote={trendNote}
          />
        </div>

        {/* Contract + ownership strip (live MSA/SOW terms) */}
        {client && (
          <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
            <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-3">
              Contract &amp; ownership
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-x-4 gap-y-3 text-sm">
              <Field label="Client manager" value={client.managerName ?? '—'} />
              <Field label="MSA" value={client.msaId ?? '—'} />
              <Field
                label="ARR"
                value={client.arrUsd != null ? `$${(client.arrUsd / 1e6).toFixed(1)}M` : '—'}
              />
              <Field
                label="Renewal in"
                value={client.renewalInDays != null ? `${client.renewalInDays} days` : '—'}
                danger={
                  client.renewalInDays != null &&
                  renewalHorizon != null &&
                  client.renewalInDays <= renewalHorizon
                }
              />
              <Field
                label="Margin target"
                value={client.marginTargetPct != null ? `${client.marginTargetPct}%` : '—'}
              />
              <Field
                label="Named-resource clause"
                value={client.namedResourceClause ? 'Yes' : 'No'}
                danger={client.namedResourceClause === true}
              />
            </div>
            {client.changeWindowRule && (
              <div className="mt-3 text-xs text-muted-foreground">
                <span className="font-semibold text-foreground">Change window:</span>{' '}
                {client.changeWindowRule}
              </div>
            )}
          </div>
        )}

        {/* Breach prevention + benchmark */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-4">
          {prevention && client && (
            <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
              <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-2">
                Breach Prevention
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <Field
                  label="Days to breach"
                  value={prevention.daysToBreach != null ? `${prevention.daysToBreach} days` : '—'}
                  danger={
                    prevention.daysToBreach != null &&
                    escalateDays != null &&
                    prevention.daysToBreach <= escalateDays
                  }
                />
                <Field
                  label="Credits exposed"
                  value={prevention.creditsExposed}
                  danger={client.creditsExposedUsd > 0}
                />
                <Field label="Action deadline" value={prevention.deadline} />
                <Field
                  label="Escalate now?"
                  value={prevention.escalateNow ? 'Yes — this week' : 'Monitor'}
                  danger={prevention.escalateNow}
                />
              </div>
              <div className="mt-3 text-xs text-muted-foreground">
                <span className="font-semibold text-foreground">Recommended intervention:</span>{' '}
                {prevention.intervention}
              </div>
              {prevention.escalateNow && (
                <button
                  onClick={() =>
                    dockController.openAndSend(
                      `Escalate ${client.clientName} now — ${prevention.daysToBreach} days to breach, ${prevention.creditsExposed} exposed. Draft the escalation for my review.`,
                    )
                  }
                  className="mt-3 px-3 py-1.5 rounded-lg bg-[var(--severity-danger)] text-white text-xs font-semibold hover:opacity-90"
                >
                  Escalate now
                </button>
              )}
            </div>
          )}

          {client && (
            <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
              <div className="text-[11px] font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)] mb-2">
                Benchmark-based recommendation
              </div>
              <div className="grid grid-cols-2 gap-x-4 gap-y-2 text-sm">
                <Field
                  label="Your handoffs / incident"
                  value={String(client.handoffsPerIncident)}
                  danger={cohort.handoffs != null && client.handoffsPerIncident > cohort.handoffs}
                />
                <Field label="Cohort norm" value={cohort.handoffs != null ? String(cohort.handoffs) : '—'} />
                <Field
                  label="Best-practice client"
                  value={best ? `${best.clientName} · ${best.handoffsPerIncident}` : '—'}
                />
                <Field
                  label="FCR vs cohort"
                  value={cohort.fcr != null ? `${client.fcrPct}% vs ${cohort.fcr}%` : `${client.fcrPct}%`}
                  danger={cohort.fcr != null && client.fcrPct < cohort.fcr}
                />
              </div>
              {best && best.clientName !== client.clientName && (
                <div className="mt-3 text-xs text-muted-foreground">
                  <span className="font-semibold text-foreground">Portable action:</span>{' '}
                  {patternFinding?.recommendedAction ??
                    (patternFinding?.rootCause?.benchmarkIntakeDesign
                      ? `Adopt ${best.clientName}'s ${patternFinding.rootCause.benchmarkIntakeDesign} intake design.`
                      : `Compare intake design with ${best.clientName}.`)}
                </div>
              )}
            </div>
          )}
        </div>

        {/* trend charts */}
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-3 sm:gap-4">
          <TrendCard
            title="First-contact resolution"
            scope={client?.fcrTargetPct != null ? `Weekly · contract ${client.fcrTargetPct}%` : 'Weekly'}
          >
            <LineChart
              data={withTarget(rows, 'fcr_pct', client?.fcrTargetPct ?? null)}
              xKey="week"
              yKey={client?.fcrTargetPct != null ? ['fcr_pct', 'contract'] : 'fcr_pct'}
              colors={[BRAND_PALETTE[0], BRAND_PALETTE[4]]}
              height={240}
              smooth
            />
          </TrendCard>
          <TrendCard
            title="Handoffs per incident"
            scope={cohort.handoffs != null ? `Weekly · cohort norm ${cohort.handoffs}` : 'Weekly'}
          >
            <LineChart
              data={withTarget(rows, 'handoffs_per_incident', cohort.handoffs)}
              xKey="week"
              yKey={cohort.handoffs != null ? ['handoffs_per_incident', 'contract'] : 'handoffs_per_incident'}
              colors={[BRAND_PALETTE[0], BRAND_PALETTE[4]]}
              height={240}
              smooth
            />
          </TrendCard>
          <TrendCard title="Open backlog" scope="Weekly">
            <LineChart
              data={rows}
              xKey="week"
              yKey="open_backlog"
              colors={[BRAND_PALETTE[0]]}
              height={240}
              smooth
            />
          </TrendCard>
          <TrendCard title="Incident volume" scope="Weekly">
            <LineChart
              data={rows}
              xKey="week"
              yKey="incidents"
              colors={[BRAND_PALETTE[1]]}
              height={240}
              smooth
            />
          </TrendCard>
        </div>
      </div>
    </div>
  );
}

/** Append a flat `contract` column so the LineChart draws a target reference. */
function withTarget(
  rows: WeekRow[],
  key: keyof WeekRow,
  target: number | null,
): Array<Record<string, unknown>> {
  return rows.map((r) =>
    target == null ? { week: r.week, [key]: r[key] } : { week: r.week, [key]: r[key], contract: target },
  );
}

function Field({
  label,
  value,
  danger,
}: {
  label: string;
  value: string;
  danger?: boolean;
}) {
  return (
    <div>
      <div className="text-[9px] font-semibold uppercase tracking-[0.12em] text-muted-foreground">
        {label}
      </div>
      <div className={`font-semibold ${danger ? 'text-[var(--severity-danger)]' : 'text-foreground'}`}>
        {value}
      </div>
    </div>
  );
}

function KpiVsContract({
  label,
  value,
  target,
  ok,
  trend,
  trendNote,
}: {
  label: string;
  value: string;
  target: string | null;
  ok: boolean | null;
  trend: number;
  trendNote: string;
}) {
  const TrendIcon = trend > 0.05 ? TrendingUp : trend < -0.05 ? TrendingDown : Minus;
  return (
    <div className="rounded-xl border border-border bg-card p-4 sm:p-5">
      <div className="text-[11px] sm:text-xs font-medium text-muted-foreground">{label}</div>
      <div className="mt-1 flex items-baseline gap-2">
        <span className="display text-3xl font-semibold tracking-tight text-foreground">
          {value}
        </span>
        <TrendIcon className="size-4 text-muted-foreground" />
      </div>
      {target && ok != null ? (
        <div className={`mt-2 text-xs font-medium ${ok ? 'text-[var(--success-subtle-foreground)]' : 'text-[var(--severity-danger)]'}`}>
          {ok ? 'Meeting' : 'Missing'} · {target}
        </div>
      ) : (
        <div className="mt-2 text-xs text-muted-foreground">No contract target</div>
      )}
      {trendNote && <div className="text-[11px] text-muted-foreground">{trendNote}</div>}
    </div>
  );
}

function TrendCard({
  title,
  scope,
  children,
}: {
  title: string;
  scope: string;
  children: React.ReactNode;
}) {
  return (
    <div className="rounded-xl border border-border bg-card overflow-hidden">
      <div className="px-4 py-2.5 border-b border-border flex items-center justify-between">
        <h3 className="text-sm font-semibold">{titleCase(title)}</h3>
        <span className="text-[10px] font-semibold uppercase tracking-[0.15em] text-muted-foreground">
          {scope}
        </span>
      </div>
      <div className="p-4">{children}</div>
    </div>
  );
}
