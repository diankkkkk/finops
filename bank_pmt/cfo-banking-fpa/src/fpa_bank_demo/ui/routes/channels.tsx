import { createFileRoute, Link } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import {
  channelAccentClass,
  derivePlans,
  formatCompactCount,
  formatSpendUsd,
  funnelTotals,
  ragForCpaVariance,
  ragForVolumeVariance,
  slugFromChannelName,
  variancePct,
  type RagTone,
} from "@/components/fpa/channel-display-model";
import { ChannelGenieDock } from "@/components/fpa/channel-genie-dock";
import { FpaShell } from "@/components/fpa/fpa-shell";
import { AssetPillStrip } from "@/components/fpa/asset-pill";
import { ChannelAiRecCell } from "@/components/fpa/channel-ai-rec-cell";
import { fpaApi } from "@/lib/fpa-api";
import type { ChannelFunnelRow } from "@/lib/fpa-api";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/channels")({
  component: ChannelsPage,
});

function ragClass(tone: RagTone): string {
  switch (tone) {
    case "green":
      return "text-emerald-700 dark:text-emerald-400 font-semibold";
    case "amber":
      return "text-amber-700 dark:text-amber-300 font-semibold";
    case "red":
      return "text-red-700 dark:text-red-400 font-semibold";
    default:
      return "text-muted-foreground";
  }
}

function VarBadge({ pct }: { pct: number }) {
  const tone = ragForVolumeVariance(pct);
  const label =
    Math.abs(pct) < 0.05 ? "0%" : `${pct >= 0 ? "+" : ""}${pct.toFixed(0)}%`;
  const pill =
    tone === "green"
      ? "border-emerald-600/40 bg-emerald-100 dark:bg-emerald-950/40 text-emerald-800 dark:text-emerald-300"
      : tone === "amber"
        ? "border-amber-600/40 bg-amber-100 dark:bg-amber-950/35 text-amber-800 dark:text-amber-300"
        : "border-red-700/50 bg-red-100 dark:bg-red-950/40 text-red-800 dark:text-red-300";
  return (
    <span className={cn("inline-flex rounded px-1.5 py-px text-[10px] font-semibold tabular-nums border", pill)}>
      {label}
    </span>
  );
}

function MiniBar({
  actual,
  plan,
  accentClass,
}: {
  actual: number;
  plan: number;
  accentClass: string;
}) {
  const pct = plan > 0 ? Math.min(100, Math.round((actual / plan) * 100)) : 0;
  return (
    <div className="mt-1 h-1 w-full rounded-full bg-muted/80 overflow-hidden">
      <div
        className={cn("h-full rounded-full opacity-80", accentClass)}
        style={{ width: `${pct}%` }}
      />
    </div>
  );
}

function blendedCpa(rows: ChannelFunnelRow[]): { act: number; plan: number } {
  let wb = 0;
  let sumAct = 0;
  let sumPlan = 0;
  for (const r of rows) {
    wb += r.booked_accounts;
    sumAct += r.cpa_actual_usd * r.booked_accounts;
    sumPlan += r.cpa_plan_usd * r.booked_accounts;
  }
  if (!wb) return { act: 0, plan: 0 };
  return { act: sumAct / wb, plan: sumPlan / wb };
}

function KpiCard({
  label,
  actualFmt,
  planFmt,
  deltaFmt,
  sub,
  deltaTone,
}: {
  label: string;
  actualFmt: string;
  planFmt: string;
  deltaFmt: string;
  sub?: string;
  deltaTone: RagTone;
}) {
  return (
    <div className="rounded-lg border border-border/90 bg-card/55 p-3 shadow-sm ring-1 ring-white/[0.03]">
      <p className="text-[10px] font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p className="mt-1 font-display text-xl font-bold tabular-nums tracking-tight">{actualFmt}</p>
      <p className={cn("mt-1 text-[11px] tabular-nums", ragClass(deltaTone))}>{deltaFmt}</p>
      {sub && <p className="mt-0.5 text-[10px] text-muted-foreground">{sub}</p>}
      <p className="mt-1 text-[10px] text-muted-foreground">Plan {planFmt}</p>
    </div>
  );
}

function FunnelConversionTable({ rows }: { rows: ChannelFunnelRow[] }) {
  return (
    <div className="rounded-xl border border-border/90 bg-card/40 shadow-sm ring-1 ring-white/[0.04] overflow-hidden">
      <div className="flex items-center justify-between border-b border-border/60 px-3 py-2">
        <span className="text-xs font-semibold text-foreground">Funnel conversion</span>
        <span className="rounded-full border border-border/60 bg-muted/40 px-2 py-px text-[10px] text-muted-foreground">
          App → Book → Active
        </span>
      </div>
      <table className="w-full text-xs">
        <thead>
          <tr className="border-b border-border/60 text-left text-[10px] uppercase tracking-wide text-muted-foreground">
            <th className="px-3 py-2 font-medium">Channel</th>
            <th className="px-3 py-2 xl:px-4 text-right font-medium">App→Book</th>
            <th className="px-3 py-2 xl:px-4 text-right font-medium">Book→Active</th>
            <th className="px-3 py-2 text-right font-medium">$/Active</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border/50">
          {rows.map((r) => {
            const slug = slugFromChannelName(r.channel);
            const dot = channelAccentClass(slug);
            const spendPerActive =
              r.active_accounts > 0 ? r.new_account_spend_usd / r.active_accounts : 0;
            return (
              <tr key={r.channel} className="hover:bg-muted/20">
                <td className="px-3 py-2">
                  <div className="flex items-center gap-2">
                    <span className={cn("h-2 w-2 shrink-0 rounded-full", dot)} />
                    <span className="font-medium text-foreground/90">{r.channel}</span>
                  </div>
                </td>
                <td className="px-3 py-2 xl:px-4 text-right tabular-nums text-foreground/90">
                  {r.app_to_book_pct.toFixed(1)}%
                </td>
                <td className="px-3 py-2 xl:px-4 text-right tabular-nums text-foreground/90">
                  {r.book_to_active_pct.toFixed(1)}%
                </td>
                <td className="px-3 py-2 text-right tabular-nums font-medium text-foreground/90">
                  ${Math.round(spendPerActive).toLocaleString()}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function CpaPanel({ rows }: { rows: ChannelFunnelRow[] }) {
  const blended = blendedCpa(rows);
  const blendedTone = ragForCpaVariance(blended.act, blended.plan);

  return (
    <div className="w-full rounded-xl border border-border/90 bg-card/55 shadow-md ring-1 ring-white/[0.04] overflow-hidden flex flex-col">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 px-3 py-2.5">
        <span className="text-xs font-semibold">Cost per booked account</span>
        <span
          className={cn(
            "rounded-full border px-2 py-0.5 text-[10px] font-semibold tabular-nums",
            blendedTone === "green" && "border-emerald-600/35 bg-emerald-100 dark:bg-emerald-950/30 text-emerald-800 dark:text-emerald-300",
            blendedTone === "amber" && "border-amber-600/35 bg-amber-100 dark:bg-amber-950/30 text-amber-800 dark:text-amber-300",
            blendedTone === "red" && "border-red-700/40 bg-red-100 dark:bg-red-950/35 text-red-800 dark:text-red-300",
          )}
        >
          Blended{" "}
          {blended.plan > 0
            ? `${variancePct(blended.act, blended.plan) >= 0 ? "+" : ""}${variancePct(blended.act, blended.plan).toFixed(0)}%`
            : "—"}
        </span>
      </div>
      <div className="flex flex-col gap-3 p-3">
        {rows.map((r) => {
          const slug = slugFromChannelName(r.channel);
          const dot = channelAccentClass(slug);
          const tone = ragForCpaVariance(r.cpa_actual_usd, r.cpa_plan_usd);
          const barW =
            r.cpa_actual_usd > 0 ? Math.min(100, Math.round((r.cpa_plan_usd / r.cpa_actual_usd) * 100)) : 0;
          return (
            <div key={r.channel}>
              <div className="flex items-baseline justify-between gap-2">
                <div className="flex items-center gap-2 min-w-0">
                  <span className={cn("h-2 w-2 shrink-0 rounded-full", dot)} />
                  <span className="truncate text-[11px] text-muted-foreground">{r.channel}</span>
                </div>
                <div className="flex items-baseline gap-2 shrink-0">
                  <span className={cn("font-display text-base font-bold tabular-nums", ragClass(tone))}>
                    ${Math.round(r.cpa_actual_usd)}
                  </span>
                  <span className="text-[10px] text-muted-foreground tabular-nums">
                    plan ${Math.round(r.cpa_plan_usd)}
                  </span>
                  <span
                    className={cn(
                      "text-[10px] font-semibold tabular-nums",
                      r.cpa_actual_usd <= r.cpa_plan_usd
                        ? "text-emerald-700 dark:text-emerald-400"
                        : "text-red-700 dark:text-red-400",
                    )}
                  >
                    {r.cpa_actual_usd <= r.cpa_plan_usd ? "−" : "+"}$
                    {Math.abs(Math.round(r.cpa_actual_usd - r.cpa_plan_usd))}
                  </span>
                </div>
              </div>
              <div className="relative mt-1.5 h-2 rounded-full bg-muted/80">
                <div
                  className={cn("absolute left-0 top-0 h-full rounded-full opacity-70", dot)}
                  style={{ width: `${barW}%` }}
                />
                <div
                  className="absolute top-0 bottom-0 w-0.5 bg-muted-foreground/50 rounded-full"
                  style={{ left: `${Math.min(95, barW)}%` }}
                  title="Plan CPA marker"
                />
              </div>
            </div>
          );
        })}
        <div className="flex items-baseline justify-between border-t border-border/60 pt-3 text-sm">
          <span className="font-semibold text-foreground">Blended CPA</span>
          <div>
            <span className={cn("font-display text-lg font-bold tabular-nums", ragClass(blendedTone))}>
              ${Math.round(blended.act)}
            </span>
            <span className="ml-2 text-[11px] text-muted-foreground tabular-nums">
              plan ${Math.round(blended.plan)}
            </span>
          </div>
        </div>
      </div>
    </div>
  );
}

function ChannelsPage() {
  const funnel = useQuery({
    queryKey: ["fpa", "channel_funnel"],
    queryFn: () => fpaApi.channelFunnel(),
  });
  const alerts = useQuery({
    queryKey: ["fpa", "channel_alerts"],
    queryFn: () => fpaApi.channelAlerts(),
  });
  // Fix #3: Cardholder spend per active = purchase volume / active accounts (card-industry vocab)
  const forecastQ = useQuery({
    queryKey: ["fpa", "forecast_outputs"],
    queryFn: () => fpaApi.forecastOutputs(),
  });

  const rows = funnel.data ?? [];
  const totals = rows.length ? funnelTotals(rows) : null;
  const blended = rows.length ? blendedCpa(rows) : { act: 0, plan: 0 };
  // Cardholder spend KPI from forecast_output_kpis (purchase volume ÷ active accounts).
  const purchVol = forecastQ.data?.find((k) => k.kpi_name === "Purchase volume ($)");
  const activeAccts = forecastQ.data?.find((k) => k.kpi_name === "Active accounts");
  const cardholderSpendActMonthly =
    purchVol && activeAccts && activeAccts.value_usd > 0
      ? purchVol.value_usd / activeAccts.value_usd
      : 0;
  const cardholderSpendPlanMonthly =
    purchVol && activeAccts && activeAccts.plan_usd > 0
      ? purchVol.plan_usd / activeAccts.plan_usd
      : 0;

  const spendPerActiveAct =
    totals && totals.actual.active_accounts > 0
      ? totals.actual.spend_usd / totals.actual.active_accounts
      : 0;
  const spendPerActivePlan =
    totals && totals.plan.active_accounts > 0 ? totals.plan.spend_usd / totals.plan.active_accounts : 0;

  const activationAct =
    totals && totals.actual.booked_accounts > 0
      ? (totals.actual.active_accounts / totals.actual.booked_accounts) * 100
      : 0;
  const activationPlan =
    totals && totals.plan.booked_accounts > 0
      ? (totals.plan.active_accounts / totals.plan.booked_accounts) * 100
      : 0;

  const kpi = totals
    ? [
        {
          label: "Total applications",
          actualFmt: formatCompactCount(totals.actual.applications),
          planFmt: formatCompactCount(totals.plan.applications),
          deltaFmt: `${variancePct(totals.actual.applications, totals.plan.applications) >= 0 ? "+" : ""}${variancePct(totals.actual.applications, totals.plan.applications).toFixed(1)}% vs plan`,
          sub: `Plan ${formatCompactCount(totals.plan.applications)}`,
          deltaTone: ragForVolumeVariance(variancePct(totals.actual.applications, totals.plan.applications)),
        },
        {
          label: "Booked accounts",
          actualFmt: formatCompactCount(totals.actual.booked_accounts),
          planFmt: formatCompactCount(totals.plan.booked_accounts),
          deltaFmt: `${variancePct(totals.actual.booked_accounts, totals.plan.booked_accounts) >= 0 ? "+" : ""}${variancePct(totals.actual.booked_accounts, totals.plan.booked_accounts).toFixed(1)}% vs plan`,
          sub: undefined,
          deltaTone: ragForVolumeVariance(variancePct(totals.actual.booked_accounts, totals.plan.booked_accounts)),
        },
        {
          label: "Active accounts (new)",
          actualFmt: formatCompactCount(totals.actual.active_accounts),
          planFmt: formatCompactCount(totals.plan.active_accounts),
          deltaFmt: `${variancePct(totals.actual.active_accounts, totals.plan.active_accounts) >= 0 ? "+" : ""}${variancePct(totals.actual.active_accounts, totals.plan.active_accounts).toFixed(1)}% vs plan`,
          sub: undefined,
          deltaTone: ragForVolumeVariance(variancePct(totals.actual.active_accounts, totals.plan.active_accounts)),
        },
        {
          label: "New acct spend",
          actualFmt: formatSpendUsd(totals.actual.spend_usd),
          planFmt: formatSpendUsd(totals.plan.spend_usd),
          deltaFmt: `${variancePct(totals.actual.spend_usd, totals.plan.spend_usd) >= 0 ? "+" : ""}${variancePct(totals.actual.spend_usd, totals.plan.spend_usd).toFixed(1)}% vs plan`,
          sub: undefined,
          deltaTone: ragForVolumeVariance(variancePct(totals.actual.spend_usd, totals.plan.spend_usd)),
        },
        {
          label: "Blended CPA",
          actualFmt: `$${Math.round(blended.act)}`,
          planFmt: `$${Math.round(blended.plan)}`,
          deltaFmt:
            blended.plan > 0
              ? `${variancePct(blended.act, blended.plan) >= 0 ? "+" : ""}${variancePct(blended.act, blended.plan).toFixed(1)}% vs plan`
              : "—",
          sub: undefined,
          deltaTone: ragForCpaVariance(blended.act, blended.plan),
        },
        {
          label: "Mktg $ per new active",
          actualFmt: `$${Math.round(spendPerActiveAct)}`,
          planFmt: `$${Math.round(spendPerActivePlan)}`,
          deltaFmt:
            spendPerActivePlan > 0
              ? `${variancePct(spendPerActiveAct, spendPerActivePlan) >= 0 ? "+" : ""}${variancePct(spendPerActiveAct, spendPerActivePlan).toFixed(1)}% vs plan`
              : "—",
          sub: "Acquisition $ ÷ new active accounts (blended)",
          deltaTone: ragForCpaVariance(spendPerActiveAct, spendPerActivePlan),
        },
        {
          // Fix #3: card-industry "spend per active" = cardholder purchase $ per active account
          label: "Cardholder spend per active",
          actualFmt: `$${Math.round(cardholderSpendActMonthly).toLocaleString()}`,
          planFmt: `$${Math.round(cardholderSpendPlanMonthly).toLocaleString()}`,
          deltaFmt:
            cardholderSpendPlanMonthly > 0
              ? `${variancePct(cardholderSpendActMonthly, cardholderSpendPlanMonthly) >= 0 ? "+" : ""}${variancePct(cardholderSpendActMonthly, cardholderSpendPlanMonthly).toFixed(1)}% vs plan`
              : "—",
          sub: "Purchase volume ÷ active accounts (monthly)",
          deltaTone: ragForVolumeVariance(variancePct(cardholderSpendActMonthly, cardholderSpendPlanMonthly)),
        },
        {
          label: "Activation rate",
          actualFmt: `${activationAct.toFixed(1)}%`,
          planFmt: `${activationPlan.toFixed(1)}%`,
          deltaFmt:
            activationPlan > 0
              ? `${variancePct(activationAct, activationPlan) >= 0 ? "+" : ""}${variancePct(activationAct, activationPlan).toFixed(1)}% vs plan`
              : "—",
          sub: "Booked → active (portfolio)",
          deltaTone: ragForVolumeVariance(variancePct(activationAct, activationPlan)),
        },
      ]
    : [];

  return (
    <FpaShell active="channels">
      <div className="space-y-8">
        <header className="flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
          <div className="space-y-2 max-w-3xl">
            <h1 className="font-display text-3xl font-semibold tracking-tight">Channel performance</h1>
            <p className="text-sm text-muted-foreground">
              Acquisition funnel and spend by channel versus plan, CPA, <strong className="text-foreground font-medium">spend per active</strong>,{" "}
              <strong className="text-foreground font-medium">activation rate</strong>, and alerts.
            </p>
          </div>
          <div className="flex flex-wrap gap-2 shrink-0">
            <button
              type="button"
              className="h-9 rounded-md border border-input bg-secondary/60 px-3 text-xs font-medium text-muted-foreground cursor-default"
            >
              May MTD
            </button>
            <button
              type="button"
              className="h-9 rounded-md border border-input bg-secondary/60 px-3 text-xs font-medium text-muted-foreground cursor-default"
            >
              Export
            </button>
          </div>
        </header>

        {/* KPI strip — mock g5 */}
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 2xl:grid-cols-7">
          {funnel.isLoading && (
            <p className="col-span-full text-sm text-muted-foreground py-4">Loading channel KPIs…</p>
          )}
          {!funnel.isLoading &&
            kpi.map((k) => (
              <KpiCard
                key={k.label}
                label={k.label}
                actualFmt={k.actualFmt}
                planFmt={k.planFmt}
                deltaFmt={k.deltaFmt}
                sub={k.sub}
                deltaTone={k.deltaTone}
              />
            ))}
        </div>

        {/* Funnel (full width of main column) + CPA below; alerts/conversions sidebar */}
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(260px,380px)] lg:items-start">
          <div className="flex min-w-0 flex-col gap-6">
          {/* Funnel table — stretches to fill column */}
          <div className="rounded-xl border border-border/90 bg-card/30 shadow-md ring-1 ring-white/[0.04] overflow-hidden w-full min-w-0">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/60 px-3 py-2.5 bg-muted/20">
              <span className="text-xs font-semibold">Channel funnel — actual vs plan</span>
              <div className="flex items-center gap-3 text-[10px] text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-sm bg-indigo-500/80" /> Actual
                </span>
                <span className="inline-flex items-center gap-1">
                  <span className="h-2 w-2 rounded-sm bg-muted-foreground/60" /> Plan
                </span>
              </div>
            </div>
            <div className="overflow-x-auto w-full">
              <table className="w-full min-w-[880px] xl:min-w-full text-xs table-auto">
                <thead>
                  <tr className="border-b border-border/60 bg-gradient-to-r from-violet-500/10 via-sky-500/8 to-teal-500/10">
                    <th rowSpan={2} className="px-3 py-2 text-left align-bottom font-semibold text-muted-foreground min-w-[10rem] xl:min-w-[12rem]">
                      Channel
                    </th>
                    <th colSpan={3} className="px-3 py-2 xl:px-4 text-center text-[10px] font-bold uppercase tracking-wide text-indigo-700 dark:text-indigo-400 border-l border-border/40">
                      Applications
                    </th>
                    <th colSpan={3} className="px-3 py-2 xl:px-4 text-center text-[10px] font-bold uppercase tracking-wide text-emerald-700 dark:text-emerald-400 border-l border-border/40">
                      Booked accts
                    </th>
                    <th colSpan={3} className="px-3 py-2 xl:px-4 text-center text-[10px] font-bold uppercase tracking-wide text-sky-700 dark:text-sky-400 border-l border-border/40">
                      Active accts
                    </th>
                    <th colSpan={3} className="px-3 py-2 xl:px-4 text-center text-[10px] font-bold uppercase tracking-wide text-amber-700 dark:text-amber-400 border-l border-border/40">
                      New acct spend
                    </th>
                  </tr>
                  <tr className="border-b border-border/60 text-[10px] uppercase tracking-wide text-muted-foreground bg-muted/15">
                    <th className="px-3 py-1.5 xl:px-4 text-right border-l border-border/40">Act</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Plan</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Var</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right border-l border-border/40">Act</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Plan</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Var</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right border-l border-border/40">Act</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Plan</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Var</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right border-l border-border/40">Act</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right">Plan</th>
                    <th className="px-3 py-1.5 xl:px-4 text-right pr-3">Var</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border/50">
                  {funnel.isLoading && (
                    <tr>
                      <td colSpan={13} className="px-3 py-8 text-center text-muted-foreground">
                        Loading funnel…
                      </td>
                    </tr>
                  )}
                  {!funnel.isLoading &&
                    rows.map((r) => {
                      const slug = slugFromChannelName(r.channel);
                      const p = derivePlans(r, slug);
                      const accent = channelAccentClass(slug);
                      const va = variancePct(r.applications, p.applications_plan);
                      const vb = variancePct(r.booked_accounts, p.booked_plan);
                      const vc = variancePct(r.active_accounts, p.active_plan);
                      const vs = variancePct(r.new_account_spend_usd, p.spend_plan_usd);
                      return (
                        <tr key={r.channel} className="hover:bg-muted/15">
                          <td className="px-3 py-2 align-top">
                            <div className="flex items-start gap-2">
                              <span className={cn("mt-1 h-2 w-2 shrink-0 rounded-full", accent)} />
                              <div>
                                <div className="font-semibold text-foreground/95 leading-tight">{r.channel}</div>
                              </div>
                            </div>
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top border-l border-border/40">
                            <div className="tabular-nums font-medium text-foreground">{formatCompactCount(r.applications)}</div>
                            <MiniBar actual={r.applications} plan={p.applications_plan} accentClass={accent} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top tabular-nums text-muted-foreground">
                            {formatCompactCount(p.applications_plan)}
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top">
                            <VarBadge pct={va} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top border-l border-border/40">
                            <div className="tabular-nums font-medium">{formatCompactCount(r.booked_accounts)}</div>
                            <MiniBar actual={r.booked_accounts} plan={p.booked_plan} accentClass={accent} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top tabular-nums text-muted-foreground">
                            {formatCompactCount(p.booked_plan)}
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top">
                            <VarBadge pct={vb} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top border-l border-border/40">
                            <div className="tabular-nums font-medium">{formatCompactCount(r.active_accounts)}</div>
                            <MiniBar actual={r.active_accounts} plan={p.active_plan} accentClass={accent} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top tabular-nums text-muted-foreground">
                            {formatCompactCount(p.active_plan)}
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top">
                            <VarBadge pct={vc} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top border-l border-border/40">
                            <div className="tabular-nums font-medium">{formatSpendUsd(r.new_account_spend_usd)}</div>
                            <MiniBar actual={r.new_account_spend_usd} plan={p.spend_plan_usd} accentClass={accent} />
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top tabular-nums text-muted-foreground">
                            {formatSpendUsd(p.spend_plan_usd)}
                          </td>
                          <td className="px-3 py-2 xl:px-4 text-right align-top pr-3">
                            <VarBadge pct={vs} />
                          </td>
                        </tr>
                      );
                    })}
                  {!funnel.isLoading && totals && (
                    <tr className="border-t-2 border-border/70 bg-muted/25 font-semibold">
                      <td className="px-3 py-2.5 text-foreground">Total</td>
                      <td className="px-3 py-2.5 xl:px-4 text-right border-l border-border/40 tabular-nums">
                        {formatCompactCount(totals.actual.applications)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right tabular-nums text-muted-foreground">
                        {formatCompactCount(totals.plan.applications)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right">
                        <VarBadge pct={variancePct(totals.actual.applications, totals.plan.applications)} />
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right border-l border-border/40 tabular-nums">
                        {formatCompactCount(totals.actual.booked_accounts)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right tabular-nums text-muted-foreground">
                        {formatCompactCount(totals.plan.booked_accounts)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right">
                        <VarBadge pct={variancePct(totals.actual.booked_accounts, totals.plan.booked_accounts)} />
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right border-l border-border/40 tabular-nums">
                        {formatCompactCount(totals.actual.active_accounts)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right tabular-nums text-muted-foreground">
                        {formatCompactCount(totals.plan.active_accounts)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right">
                        <VarBadge pct={variancePct(totals.actual.active_accounts, totals.plan.active_accounts)} />
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right border-l border-border/40 tabular-nums">
                        {formatSpendUsd(totals.actual.spend_usd)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right tabular-nums text-muted-foreground">
                        {formatSpendUsd(totals.plan.spend_usd)}
                      </td>
                      <td className="px-3 py-2.5 xl:px-4 text-right pr-3">
                        <VarBadge pct={variancePct(totals.actual.spend_usd, totals.plan.spend_usd)} />
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
            <p className="text-[10px] text-muted-foreground px-3 py-2 border-t border-border/60">
              Week of {rows[0]?.week_start ?? "—"}
            </p>
          </div>

          <CpaPanel rows={rows} />
          </div>

          <div className="flex flex-col gap-5 min-w-0">
            <div>
              <div className="mb-2 flex items-center justify-between gap-2">
                <p className="text-[10px] font-bold uppercase tracking-wider text-muted-foreground">Channel alerts</p>
                <AssetPillStrip section="channels.alerts" />
              </div>
              {alerts.isLoading && <p className="text-xs text-muted-foreground">Loading…</p>}
              <ul className="space-y-3">
                {alerts.data?.map((a) => (
                  <li
                    key={a.sort_order}
                    className={cn(
                      "rounded-lg border-l-[3px] p-3 text-xs shadow-sm",
                      a.severity === "critical" && "border-red-500 bg-red-950/20",
                      a.severity === "warning" && "border-amber-500 bg-amber-950/15",
                      a.severity === "watch" && "border-sky-500/80 bg-sky-950/10",
                    )}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="font-semibold text-foreground leading-snug">{a.title}</p>
                      <span
                        className={cn(
                          "shrink-0 rounded px-1.5 py-px text-[9px] font-bold uppercase",
                          a.severity === "critical" && "bg-red-100 dark:bg-red-950/60 text-red-800 dark:text-red-300 border border-red-800/50",
                          a.severity === "warning" && "bg-amber-100 dark:bg-amber-950/50 text-amber-800 dark:text-amber-200 border border-amber-800/40",
                          a.severity === "watch" && "bg-sky-100 dark:bg-sky-950/40 text-sky-800 dark:text-sky-300 border border-sky-800/40",
                        )}
                      >
                        {a.severity === "critical" ? "Critical" : a.severity === "warning" ? "Warning" : "Watch"}
                      </span>
                    </div>
                    {/* Fix #9 — Rule provenance chip (detection is rule-based, not AI) */}
                    {a.rule_id && (
                      <div className="mt-1 flex flex-wrap items-center gap-1">
                        <span
                          className="inline-flex items-center rounded-md border border-orange-500/30 bg-orange-500/[0.08] px-1.5 py-0.5 text-[9.5px] font-mono text-orange-700 dark:text-orange-300"
                          title={`Detected by Lakeflow rule engine. Rule ID: ${a.rule_id}. Threshold: ${a.rule_threshold || "—"}.`}
                        >
                          Rule: {a.rule_threshold || a.rule_id}
                        </span>
                      </div>
                    )}
                    <p className="mt-1.5 text-muted-foreground leading-relaxed">{a.body}</p>
                    <div className="mt-2 rounded-md bg-background/50 border border-border/50 px-2 py-1.5 text-[11px] leading-relaxed">
                      <ChannelAiRecCell
                        channel={a.channel || ""}
                        severity={a.severity}
                        title={a.title}
                        body={a.body}
                        ruleId={a.rule_id || ""}
                        ruleThreshold={a.rule_threshold || ""}
                        cannedAction={a.recommended_action}
                      />
                    </div>
                  </li>
                ))}
              </ul>
            </div>

            {rows.length > 0 && (
              <div>
                <AssetPillStrip section="channels.funnel" className="mb-2" />
                <FunnelConversionTable rows={rows} />
              </div>
            )}
          </div>
        </div>

        <p className="text-sm">
          <Link to="/assumptions" className="text-brass-mid hover:underline">
            ← Back to assumption workspace
          </Link>
        </p>

        <ChannelGenieDock />
      </div>
    </FpaShell>
  );
}
