import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Button } from "@/components/shell";
import { Suspense, useState } from "react";
import { type UseQueryResult, useSuspenseQueries } from "@tanstack/react-query";

import { AskPanel } from "@/components/fraud/ask";
import { ChatPanel } from "@/components/fraud/chat";
import { LoadBoundary, ScreenHead, SimulatedBadge } from "@/components/fraud/parts";
import { ComparisonSkeleton, Waiting } from "@/components/fraud/skeletons";
import { Source } from "@/components/fraud/reveal";
import type { CasesOut, CohortOut, RoutingOut, RoutingRow, SourceMatrixOut, SourceMatrixRow, T4HeadlineOut } from "@/lib/api";
import { getCohort, getCohortKey, getRouting, getRoutingKey, getSourceMatrix, getSourceMatrixKey } from "@/lib/api";
import { NO_FRAUD_IN_WINDOW, SOURCE_LABEL, cohortLabel, count, matrixCatchText, pct, segmentShort, sentence } from "@/lib/contract";
import { Revealed } from "@/components/fraud/reveal";
import { Region, Skeleton } from "@/components/shell";
import { useHeroPopulation, useT4Headline } from "@/lib/shell-api";

type Metric = "fdr" | "catch";
const METRICS: { key: Metric; label: string }[] = [
  { key: "fdr", label: "False-decline rate" },
  { key: "catch", label: "Fraud catch" },
];
export const ROUTE_BY_SEGMENT = "No single source wins in every segment, so routing is set segment by segment.";

export const Route = createFileRoute("/comparison")({
  validateSearch: (s: Record<string, unknown>): { segment?: string } => (typeof s.segment === "string" ? { segment: s.segment } : {}),
  component: ComparisonScreen,
});

function ComparisonScreen() {
  // The headline's two reads start here, in the same render as the body's three (in Comparison's useSuspenseQueries), so
  // the page's reads are one round trip, not a chain (certify 2). The headline does not suspend: it shows its own skeleton.
  const pop = useHeroPopulation();
  const t4 = useT4Headline().data;
  return (
    <Region id="fraud.comparison" className="ffd-page">
      <ScreenHead
        eyebrow="Comparison"
        title="False declines by source and segment"
        sub={<>On labeled outcomes from the simulator, all from one T4 run.<Revealed><span className="ffd-quiet"> The headline is the three routing segments over the last 15 days; the tiles and the table hold each source alone at 80% fraud catch on validation. Live routing differs by segment; the last column shows each segment's version.</span></Revealed></>}
      />
      {/* The headline sits above the body, so its skeleton shows while the body's reads are still in flight. */}
      <T4Line pop={pop} t4={t4} />
      <LoadBoundary what="comparison">
        <Suspense fallback={<Waiting><ComparisonSkeleton /></Waiting>}>
          <Comparison />
        </Suspense>
      </LoadBoundary>
      <AskPanel />
      <ChatPanel />
    </Region>
  );
}

function Comparison() {
  // The tiles are the matrix's hero rows, pooled by the server from the same T4 run (NFR-7: no rate computed here).
  // The three reads start together: one suspense for all of them, not one after another.
  const [cohortQ, matrixQ, routingQ] = useSuspenseQueries({
    queries: [
      { queryKey: getCohortKey(), queryFn: () => getCohort(), select: (r: { data: CohortOut }) => r.data },
      { queryKey: getSourceMatrixKey(), queryFn: () => getSourceMatrix(), select: (r: { data: SourceMatrixOut }) => r.data },
      { queryKey: getRoutingKey(), queryFn: () => getRouting(), select: (r: { data: RoutingOut }) => r.data },
    ],
  });
  const data = cohortQ.data;
  const matrix = matrixQ.data;
  const routing = routingQ.data;

  return (
    <>
      <Revealed>
        <p className="ffd-quiet" data-testid="comparison-basis">
          {sentence(matrixCatchText(data.matrix_catch))}, segment by segment, then measured on {data.window}. The tiles are
          the hero segments' rows of the table below, summed.
        </p>
      </Revealed>
      <section className="ffd-card ffd-cohort" data-testid="hero-cohort">
        <div className="ffd-cohort-label" data-testid="cohort-basis">
          {sentence(cohortLabel(data.hero_segments))}<Revealed><span className="dc-mono"> · {data.hero_segments.join(", ")}</span></Revealed>
          {/* GAPS 2026-10-24 P1-3: the tiles name their basis in their own label, not only in the lead above them. */}
          <span className="ffd-quiet"> · each source alone at {pct(data.matrix_catch, 0)} fraud catch on validation, measured on {data.window}</span>
        </div>
        <div className="ffd-tiles">
          {data.sources.map((t) => (
            <div className="ffd-tile" key={t.score_source} data-source={t.score_source}>
              <div className="ffd-tile-l">{SOURCE_LABEL[t.score_source]} {t.score_source !== "issuer_inhouse" ? <SimulatedBadge /> : null}</div>
              <div className="ffd-tile-n dc-mono">{pct(t.false_decline_rate)}</div>
              <div className="ffd-tile-sub">false declines, {t.fraud_catch === null || t.fraud_catch === undefined ? NO_FRAUD_IN_WINDOW : <>catching {pct(t.fraud_catch)} of fraud</>}</div>
            </div>
          ))}
        </div>
        <Source source="Unity Catalog" object="fraud_ops.t4_source_matrix" asset={{ kind: "table", name: "fraud_ops.t4_source_matrix" }}
                detail={`The T4 offline evaluation's source matrix, run ${data.t4_run_id}: the hero segments' rows, summed by the app server.${
                  data.source === "mock fixture" ? " Mock fixture in this build, at gate 1 scale." : ""}`} />
      </section>

      <Matrix m={matrix} routing={routing} />
    </>
  );
}

/** The headline: the routing-segment population every screen leads with (Demo PRD Rev 3 §4), from the T4 run's segment
 *  rows. The "fewer" figure is the server's own (NFR-7). The T4 gate cohort shows under it only with Show data sources. */
type T4Headline = T4HeadlineOut | null | undefined;

/** The headline's three states (review finding 5): a skeleton only while the population's first load is pending; nothing
 *  when the population is not connected (null, a 404 or 501); one neutral line when the read errored. */
function T4Line({ pop: popQuery, t4: data }: { pop: UseQueryResult<CasesOut | null>; t4: T4Headline }) {
  if (popQuery.isPending) {
    // Two text lines where the headline will be, so the page keeps its height while the T4 reads land.
    return (
      <Waiting>
        <div className="ffd-t4-skel" data-testid="t4-skeleton">
          <Skeleton lines={2} height={14} />
        </div>
      </Waiting>
    );
  }
  if (popQuery.isError) return <p className="ffd-quiet" data-testid="t4-unavailable">The routing headline is unavailable.</p>;
  const pop = popQuery.data;
  if (!pop) return null;
  return (
    <>
      <p className="ffd-lead" data-testid="t4-headline">
        Three routing segments, {pop.window}: false declines {pct(pop.fdr_baseline)} to {pct(pop.fdr_inhouse)},{" "}
        {pctWhole(pop.relative_reduction)} fewer; fraud catch {pct(pop.catch_baseline)} to {pct(pop.catch_inhouse)}.
        <Source source="Unity Catalog" object="fraud_ops.t4_offline_result" asset={{ kind: "table", name: "fraud_ops.t4_offline_result" }}
                detail={`T4 run ${pop.t4_run_id}: the segment rows for ${pop.segment_codes.join(", ")}, pooled by the app server.`} />
      </p>
      {data ? (
        <Revealed>
          <p className="ffd-quiet" data-testid="t4-gate">
            The gate, T4 run {data.run_id} on its tier-filtered hero cohort: false declines {pct(data.false_decline_baseline)} to{" "}
            {pct(data.false_decline_inhouse)}, {pct(data.relative_reduction)} fewer; fraud catch {pct(data.catch_baseline)} to{" "}
            {pct(data.catch_inhouse)}.
          </p>
        </Revealed>
      ) : null}
    </>
  );
}

function pctWhole(x: number): string {
  return `${Math.round(100 * x)}%`;
}

/** A segment's live routing row: its own, else the fallback row every unlisted segment uses. */
function liveRow(routing: RoutingOut, seg: string): RoutingRow | undefined {
  return routing.rows.find((r) => r.segment_code === seg) ?? routing.rows.find((r) => r.segment_code === "FALLBACK");
}

function Matrix({ m, routing }: { m: SourceMatrixOut; routing: RoutingOut }) {
  const { segment } = Route.useSearch();
  const navigate = useNavigate();
  const [metric, setMetric] = useState<Metric>("fdr");
  const hero = new Set(m.hero_segments);
  const bySeg = new Map<string, Record<string, SourceMatrixRow>>();
  for (const r of m.rows) bySeg.set(r.segment_code, { ...(bySeg.get(r.segment_code) ?? {}), [r.source]: r });
  // The winner is the T4 job's is_lowest_fdr flag, and the line below is shown only when the rows bear it out.
  const winners = new Set(m.rows.filter((r) => r.is_lowest_fdr).map((r) => r.source));

  return (
    <>
      <div className="ffd-matrix-head" data-testid="source-matrix-head">
        {winners.size > 1 ? <span className="ffd-lead" data-testid="route-by-segment">{ROUTE_BY_SEGMENT}</span> : null}
        <span className="ffd-quiet">
          <span data-testid="matrix-catch">{sentence(matrixCatchText(m.matrix_catch))}</span>, segment by segment, then
          measured on {m.window}. The source with the fewest false declines is marked.
          <Revealed> Segments with too little fraud to measure are left out.</Revealed>
          {m.source === "mock fixture" ? <>{" "}<span className="ffd-mode dc-mono" data-testid="matrix-mock">mock numbers</span></> : null}
        </span>
      </div>

      <div className="ffd-toolbar">
        <div className="ffd-metric" role="group" aria-label="Metric">
          {METRICS.map((x) => (
            <Button key={x.key} tone={x.key === metric ? "secondary" : "tertiary"} aria-pressed={x.key === metric} onClick={() => setMetric(x.key)}>
              {x.label}
            </Button>
          ))}
        </div>
        <Button tone="primary" onClick={() => navigate({ to: "/proposals" })} data-testid="comparison-primary">
          Review the proposal
        </Button>
      </div>

      <div className="ffd-card ffd-feed">
        <table className="ffd-table ffd-compare" data-testid="comparison-table" data-run={m.t4_run_id}>
          <thead>
            <tr>
              <th>Segment</th>
              <th className="ffd-num">Good customers</th>
              {m.sources.map((s) => <th key={s} className="ffd-num">{SOURCE_LABEL[s]}</th>)}
              <th>Live routing</th>
            </tr>
          </thead>
          <tbody>
            {[...bySeg.entries()].map(([seg, row]) => (
              <tr key={seg} data-hero={hero.has(seg) || undefined} data-selected={seg === segment || undefined} style={{ height: 36 }}>
                <td title={seg}>{segmentShort(seg)}<Revealed><span className="dc-mono ffd-quiet"> {seg}</span></Revealed></td>
                <td className="ffd-num dc-mono">{count(row[m.sources[0]].n_good)}</td>
                {m.sources.map((s) => {
                  const v = row[s][metric];
                  const text = v !== null ? pct(v) : metric === "catch" ? NO_FRAUD_IN_WINDOW : "n/a";
                  return (
                    <td key={s} className="ffd-num dc-mono" data-source={s} data-winner={row[s].is_lowest_fdr || undefined}>
                      {row[s].is_lowest_fdr ? <span className="ffd-win" title="Fewest false declines in this segment">{text}</span> : text}
                    </td>
                  );
                })}
                <LiveRoutingCell r={liveRow(routing, seg)} />
              </tr>
            ))}
          </tbody>
        </table>
        <Source source="Unity Catalog" object="fraud_ops.t4_source_matrix" asset={{ kind: "table", name: "fraud_ops.t4_source_matrix" }}
                detail={`The T4 offline evaluation's source matrix, run ${m.t4_run_id}, governed in Unity Catalog.`} />
      </div>
    </>
  );
}

function LiveRoutingCell({ r }: { r: RoutingRow | undefined }) {
  if (!r) return <td className="ffd-quiet">not routed</td>;
  return (
    <td data-testid="live-routing" data-version={r.version_number}>
      {SOURCE_LABEL[r.deciding_source]}, <span className="ffd-quiet">v{r.version_number}</span>
    </td>
  );
}
