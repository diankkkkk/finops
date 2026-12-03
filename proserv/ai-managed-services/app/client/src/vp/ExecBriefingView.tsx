/**
 * Delivery VP — Executive briefing (landing). Portfolio-grain morning briefing:
 * 4 exec KPIs + the VP findings that met their detection rule (ordered by evidence) + an ask bar.
 * KPIs: gold_vp_kpis · findings: gold_vp_findings_facts · copy: gold_insights · clock: silver_scan_metadata.
 */
import { useVpBriefing } from './useVpBriefing';
import { useInsights } from '@/lib/useInsights';
import { useScanContext } from '@/lib/useChart';
import { usePageAssistant } from '@/chat/pageContext';
import { VerticalTrends } from './VerticalTrends';
import { ImpactCards } from './ImpactCards';
import { titleCase } from '@/lib/titleCase';
import { AskGenieButton } from '@/chat/AskGenieButton';

export function ExecBriefingView() {
  const { kpis, findings, error } = useVpBriefing();
  const scan = useScanContext();
  // Headline/subline: gold_insights (flags decide "concentrated vs broad"; ai_query words it).
  const ins = useInsights();
  const copy = ins.get('exec_briefing');
  const headline = copy?.headline ?? (ins.error ? 'Portfolio briefing' : 'Loading portfolio briefing…');
  const subline = copy?.subline ?? '';
  usePageAssistant({ label: 'Executive briefing', starters: (findings ?? []).map((f) => f.starter).filter(Boolean) });

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-5 sm:py-6 space-y-5">
        <div>
          <div className="text-[11px] font-semibold uppercase tracking-[0.18em] text-[var(--severity-danger)] mb-1">
            Executive briefing{scan.period && ` · ${scan.period}`}
          </div>
          <div className="flex items-start gap-3">
            <h1 className="display text-2xl sm:text-[28px] leading-tight font-semibold tracking-tight text-foreground max-w-4xl">
              {titleCase(headline)}
            </h1>
            {copy && (
              <AskGenieButton
                className="mt-0.5"
                question={`Explain this portfolio headline: "${headline}"${subline ? ` — ${subline}` : ''}. Roll-ups: ${(kpis ?? []).map((k) => `${k.label} ${k.value} (${k.delta})`).join('; ')}. What's behind these numbers and where should I focus?`}
                context={`persona=delivery_vp; genie_space=portfolio; vp_findings=${(findings ?? []).map((f) => `${f.id} "${f.title}"`).join('; ') || 'none'}. Call get_vp_finding(null) for the findings' facts behind the roll-ups (MODE V); use query_data space=portfolio only for a KPI breakdown the findings don't contain.`}
              />
            )}
          </div>
          {subline && <p className="text-sm text-muted-foreground max-w-3xl mt-1">{subline}</p>}
          {error && <div className="text-xs text-destructive mt-1">Couldn&apos;t load briefing data: {error}</div>}
        </div>

        <div className="grid grid-cols-2 lg:grid-cols-4 gap-2 sm:gap-3">
          {(kpis ?? []).map((k) => (
            <div key={k.label} className="min-w-0 rounded-lg border border-border bg-card px-3.5 py-2.5">
              <div className="text-[11px] font-medium text-muted-foreground truncate">{k.label}</div>
              <div className="display text-2xl font-semibold tracking-tight text-foreground">{k.value}</div>
              {k.delta && (
                <div className="mt-0.5 text-[11px] leading-snug font-medium text-[var(--severity-danger)] break-words">{k.delta}</div>
              )}
            </div>
          ))}
          {!kpis && !error &&
            [0, 1, 2, 3].map((i) => (
              <div key={i} className="rounded-lg border border-border bg-card h-[64px] animate-pulse" />
            ))}
        </div>

        <VerticalTrends />

        <div className="pt-2 flex items-center justify-between gap-3 flex-wrap">
          <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--severity-danger)]">
            Portfolio findings · ordered by evidence strength
          </div>
        </div>

        <ImpactCards items={findings ?? []} />
      </div>
    </div>
  );
}
