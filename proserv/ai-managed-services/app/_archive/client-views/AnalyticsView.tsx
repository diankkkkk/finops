/**
 * Analytics — warehouse-backed charts for the Service Delivery cockpit.
 *
 * Live SQL-warehouse queries against the Delta gold tables (not mocks). Each
 * chart fetches `/api/charts/<key>` (see server/routes/charts.ts), which reads
 * config/queries/<key>.sql and runs it with the demo's catalog+schema bound as
 * :catalog / :schema params. Rows feed the chart components' `data` prop.
 *
 * The three charts tell the demo story end-to-end:
 *   1. weekly_handoffs   — the hero divergence: affected clients climb to ~3.1
 *                          handoffs/incident vs the cohort's flat ~1.6.
 *   2. payments_by_queue — WHERE the mis-triage lands (`Tier 1 - General`).
 *   3. credits_by_client — the exposure table (Meridian tops it, 11-day clock).
 */
import { useEffect, useState } from 'react';
import { LineChart, BarChart } from '@databricks/appkit-ui/react';
import { fetchWarehouse, type Warehouse } from '@/lib/api';
import { BRAND_PALETTE } from '@/lib/brand';
import { RtPitch } from '@/architecture/RtPitch';
import { titleCase } from '@/lib/titleCase';

function useChartData<T = Record<string, unknown>>(key: string): {
  data: T[] | null;
  error: string | null;
  isLoading: boolean;
} {
  const [state, setState] = useState<{
    data: T[] | null;
    error: string | null;
    isLoading: boolean;
  }>({ data: null, error: null, isLoading: true });

  useEffect(() => {
    let alive = true;
    setState({ data: null, error: null, isLoading: true });
    fetch(`/api/charts/${key}`)
      .then(async (r) => {
        const body = await r.json();
        if (!r.ok) throw new Error(body?.error ?? `HTTP ${r.status}`);
        return body.data as T[];
      })
      .then((data) => alive && setState({ data, error: null, isLoading: false }))
      .catch(
        (e) =>
          alive &&
          setState({ data: null, error: String(e?.message ?? e), isLoading: false }),
      );
    return () => {
      alive = false;
    };
  }, [key]);

  return state;
}

/**
 * Pivot long rows (one row per x × series) into wide rows (one row per x, one
 * column per series value) — the shape the chart's multi-`yKey` expects.
 * `rows`: raw data; `xKey`: the shared axis field; `seriesField`: the column
 * whose distinct values become series; `valueField`: the numeric measure.
 * Returns `{ data, series }` — series is the ordered list of yKeys.
 */
function pivotSeries(
  rows: Record<string, unknown>[],
  xKey: string,
  seriesField: string,
  valueField: string,
): { data: Record<string, unknown>[]; series: string[] } {
  const series: string[] = [];
  const byX = new Map<string, Record<string, unknown>>();
  for (const r of rows) {
    const x = String(r[xKey]);
    const s = String(r[seriesField]);
    if (!series.includes(s)) series.push(s);
    if (!byX.has(x)) byX.set(x, { [xKey]: r[xKey] });
    byX.get(x)![s] = r[valueField];
  }
  series.sort();
  return { data: Array.from(byX.values()), series };
}

export function AnalyticsView() {
  const [warehouse, setWarehouse] = useState<Warehouse | null>(null);

  useEffect(() => {
    fetchWarehouse().then(setWarehouse).catch(console.error);
  }, []);

  return (
    <div className="h-full overflow-y-auto">
      <div className="w-full px-4 sm:px-5 lg:px-6 py-6 sm:py-10 space-y-6 sm:space-y-10">
        <div>
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-muted-foreground mb-2">
            Portfolio Analytics
          </div>
          <h1 className="display text-4xl font-semibold tracking-tight text-foreground mb-2">
            Why Payments Backlog Is Rising.
          </h1>
          <p className="text-muted-foreground max-w-2xl">
            Live queries against the SQL warehouse — the same numbers the
            assistant reasons about. Volume is flat; what changed is how many
            times each incident is handed off.
          </p>
        </div>

        <RtPitch
          warehouse={
            warehouse?.name
              ? { name: warehouse.name, state: warehouse.state ?? null }
              : null
          }
          latencyMs={null}
        />

        {/* The hero divergence — full width. */}
        <ChartCard
          title="Handoffs per incident — affected clients vs cohort"
          scope="Payments · weekly"
        >
          <ChartData chartKey="weekly_handoffs" height={300}>
            {(rows) => {
              const { data, series } = pivotSeries(
                rows,
                'week',
                'cohort_label',
                'handoffs_per_incident',
              );
              return (
                <LineChart
                  data={data}
                  xKey="week"
                  yKey={series}
                  colors={[BRAND_PALETTE[4], BRAND_PALETTE[1]]}
                  height={300}
                  smooth
                />
              );
            }}
          </ChartData>
        </ChartCard>

        {/* Root cause — where mis-triaged payments incidents land. */}
        <ChartCard
          title="Payments incidents by queue"
          scope="Mis-triaged vs correctly routed"
        >
          <ChartData chartKey="payments_by_queue" height={280}>
            {(rows) => {
              const { data, series } = pivotSeries(
                rows,
                'queue',
                'triage',
                'incident_count',
              );
              return (
                <BarChart
                  data={data}
                  xKey="queue"
                  yKey={series}
                  colors={[BRAND_PALETTE[1], BRAND_PALETTE[4]]}
                  height={280}
                  stacked
                />
              );
            }}
          </ChartData>
        </ChartCard>

        {/* Exposure table — Meridian tops it, 11-day breach clock. */}
        <ChartCard title="SLA credits exposed by client" scope="Trailing 30 days" flush>
          <CreditsByClientTable />
        </ChartCard>
      </div>
    </div>
  );
}

function ChartCard({
  title,
  scope,
  className,
  flush,
  children,
}: {
  title: string;
  scope?: string;
  className?: string;
  flush?: boolean;
  children: React.ReactNode;
}) {
  return (
    <div
      className={`rounded-xl border border-border bg-card overflow-hidden ${className ?? ''}`}
    >
      <div className="px-4 py-2.5 border-b border-border flex items-center justify-between">
        <h3 className="text-sm font-semibold">{titleCase(title)}</h3>
        {scope && (
          <span className="text-[10px] font-semibold uppercase tracking-[0.15em] text-muted-foreground">
            {scope}
          </span>
        )}
      </div>
      <div className={flush ? '' : 'p-4'}>{children}</div>
    </div>
  );
}

function ChartData({
  chartKey,
  height,
  children,
}: {
  chartKey: string;
  height: number;
  children: (rows: Record<string, unknown>[]) => React.ReactNode;
}) {
  const { data, error, isLoading } = useChartData(chartKey);
  const center = `flex items-center justify-center text-sm`;
  if (error) {
    return (
      <div className={`${center} text-destructive`} style={{ height }}>
        Error loading chart: {error}
      </div>
    );
  }
  if (isLoading || !data) {
    return (
      <div className={`${center} text-muted-foreground`} style={{ height }}>
        Loading…
      </div>
    );
  }
  if (data.length === 0) {
    return (
      <div className={`${center} text-muted-foreground`} style={{ height }}>
        No data.
      </div>
    );
  }
  return <>{children(data)}</>;
}

type CreditsRow = {
  client_name: string;
  tier: number | null;
  credits_exposed_usd: number;
  handoffs_per_incident: number;
  fcr_pct: number;
  breach_window_days: number | null;
};

const compactUsd = (n: number) =>
  '$' + Number(n).toLocaleString(undefined, { maximumFractionDigits: 0 });

function CreditsByClientTable() {
  const { data, error, isLoading } = useChartData<CreditsRow>('credits_by_client');
  if (error)
    return (
      <div className="px-4 py-3 text-sm text-destructive">
        Couldn't load clients: {error}
      </div>
    );
  if (isLoading || !data)
    return (
      <div className="px-4 py-6 text-sm text-muted-foreground text-center">
        Loading…
      </div>
    );
  if (data.length === 0)
    return (
      <div className="px-4 py-6 text-sm text-muted-foreground text-center">
        No clients returned data.
      </div>
    );
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm tabular-nums">
        <thead className="text-[11px] uppercase tracking-[0.1em] text-muted-foreground">
          <tr className="border-b border-border">
            <th className="text-left font-medium px-3 py-2">Client</th>
            <th className="text-right font-medium px-3 py-2">Tier</th>
            <th className="text-right font-medium px-3 py-2">Handoffs / incident</th>
            <th className="text-right font-medium px-3 py-2">FCR %</th>
            <th className="text-right font-medium px-3 py-2">Credits exposed</th>
            <th className="text-right font-medium px-3 py-2">Breach in</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {data.map((row) => (
            <tr key={row.client_name} className="hover:bg-muted/40">
              <td className="px-3 py-2 font-medium">{row.client_name}</td>
              <td className="px-3 py-2 text-right text-muted-foreground">
                {row.tier ?? '—'}
              </td>
              <td
                className={`px-3 py-2 text-right font-semibold ${
                  row.handoffs_per_incident >= 1.9
                    ? 'text-[var(--severity-danger)]'
                    : 'text-foreground'
                }`}
              >
                {row.handoffs_per_incident}
              </td>
              <td className="px-3 py-2 text-right">{row.fcr_pct}%</td>
              <td className="px-3 py-2 text-right font-mono">
                {compactUsd(row.credits_exposed_usd)}
              </td>
              <td className="px-3 py-2 text-right">
                {row.breach_window_days != null ? (
                  <span className="text-[var(--severity-danger)] font-semibold">
                    {row.breach_window_days}d
                  </span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
