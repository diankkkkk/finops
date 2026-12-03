import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { AxeRecommendationsDrawer } from "./AxeRecommendationsDrawer";
import { NetPositionDrawer } from "./NetPositionDrawer";
import { VenueKpiPopover } from "./VenueKpiPopover";
import {
  api,
  AxeSold,
  DealerPnlPoint,
  DealerPnlResponse,
  HitRatioPoint,
  NetPosition,
  Persona,
  ScatterPoint,
  TimeToClosePoint,
} from "../api";

// Matches Badge variants: success (won), loss (lost), warning (pending),
// default (passed). Hex values mirror the theme tokens in tailwind.config.js
// so dots match the row badges in the table exactly.
const STATUS_COLOR: Record<ScatterPoint["status"], string> = {
  won: "#22c55e", // accent-profit
  lost: "#ef4444", // accent-loss
  pending: "#facc15", // accent-warning
  passed: "#6b7280", // gray-500 (de-emphasised, like the default badge)
};

const STATUS_LABEL: Record<ScatterPoint["status"], string> = {
  won: "Won",
  lost: "Lost",
  pending: "Pending",
  passed: "Passed",
};

const TICK_STYLE = {
  fill: "#6b7280",
  fontSize: 10,
  fontFamily: "JetBrains Mono, monospace",
};

export function ChartsRow({ persona }: { persona: Persona }) {
  const [trend, setTrend] = useState<HitRatioPoint[] | null>(null);
  const [ttc, setTtc] = useState<TimeToClosePoint[] | null>(null);
  const [dealers, setDealers] = useState<DealerPnlResponse | null>(null);
  const [axes, setAxes] = useState<AxeSold[] | null>(null);
  const [scatter, setScatter] = useState<ScatterPoint[] | null>(null);
  const [netPos, setNetPos] = useState<NetPosition[] | null>(null);
  const [showRecs, setShowRecs] = useState(false);
  const [showNetPos, setShowNetPos] = useState(false);
  const [venuePop, setVenuePop] = useState<{ venue: string; color: string } | null>(
    null
  );

  const isHead = persona === "head_of_credit";
  const isTrader = persona === "credit_trader";
  const isSales = persona === "credit_sales";
  // Both head-of-credit and credit-trader use the dealer P&L chart on the
  // left. Head sees desk-wide; trader is filtered to their book.
  const showDealers = isHead || isTrader;

  useEffect(() => {
    if (showDealers) {
      // Head of credit sees top traders desk-wide; credit trader sees the
      // dealers they trade with (filtered to their book).
      const by = isHead ? "trader" : "dealer";
      api
        .topDealersPnl(30, 5, persona, by)
        .then(setDealers)
        .catch(() => setDealers({ venues: [], series: [] }));
    }
    if (isHead) {
      // Chart is height-constrained — limit to 6 bars so each row is tall
      // enough to show the full issuer + tenor without overlap. The SHOW ME
      // drawer keeps the longer top-10 list.
      api
        .axesSold(30, 6)
        .then((r) => setAxes(r.axes))
        .catch(() => setAxes([]));
    } else {
      if (!showDealers) {
        if (isSales) {
          api
            .timeToCloseTrend(30, persona)
            .then((r) => setTtc(r.series))
            .catch(() => setTtc([]));
        } else {
          api
            .hitRatioTrend(30, persona)
            .then((r) => setTrend(r.series))
            .catch(() => setTrend([]));
        }
      }
      if (isTrader) {
        api
          .netPosition(30, 8, persona)
          .then((r) => setNetPos(r.positions))
          .catch(() => setNetPos([]));
      } else {
        api
          .spreadExecution(400, persona)
          .then((r) => setScatter(r.points))
          .catch(() => setScatter([]));
      }
    }
  }, [isHead, isTrader, isSales, showDealers, persona]);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
      {isHead ? (
        <ChartPanel
          title="Top Traders — Daily P&L"
          action={
            dealers ? (
              <VenueLegend
                venues={dealers.venues}
                onPick={(venue, color) => setVenuePop({ venue, color })}
              />
            ) : null
          }
        >
          <TopDealersChart data={dealers} />
        </ChartPanel>
      ) : isTrader ? (
        <ChartPanel
          title="Top Dealers — Daily P&L"
          action={
            dealers ? (
              <VenueLegend
                venues={dealers.venues}
                onPick={(venue, color) => setVenuePop({ venue, color })}
              />
            ) : null
          }
        >
          <TopDealersChart data={dealers} />
        </ChartPanel>
      ) : isSales ? (
        <ChartPanel title="Time to Close — Daily Avg">
          <TimeToCloseChart data={ttc} />
        </ChartPanel>
      ) : (
        <ChartPanel title="Hit Ratio Trend">
          <HitRatioChart data={trend} />
        </ChartPanel>
      )}
      {isHead ? (
        <ChartPanel
          title="Top Axes — Inventory Sold"
          action={
            <button
              type="button"
              onClick={() => setShowRecs(true)}
              className="text-[10px] font-semibold uppercase tracking-widest text-accent-cyan border border-accent-cyan/40 hover:border-accent-cyan hover:bg-accent-cyan/10 rounded px-2 py-1 transition-colors"
            >
              Show me
            </button>
          }
        >
          <AxesSoldChart data={axes} />
        </ChartPanel>
      ) : isTrader ? (
        <ChartPanel
          title="Net Position by Axe"
          action={
            <button
              type="button"
              onClick={() => setShowNetPos(true)}
              className="text-[10px] font-semibold uppercase tracking-widest text-accent-cyan border border-accent-cyan/40 hover:border-accent-cyan hover:bg-accent-cyan/10 rounded px-2 py-1 transition-colors"
            >
              Show me
            </button>
          }
        >
          <NetPositionChart data={netPos} />
        </ChartPanel>
      ) : (
        <ChartPanel title="Spread vs Market × Execution Quality">
          <SpreadScatter data={scatter} />
        </ChartPanel>
      )}
      <AxeRecommendationsDrawer
        open={showRecs}
        onClose={() => setShowRecs(false)}
      />
      <NetPositionDrawer
        open={showNetPos}
        persona={persona}
        onClose={() => setShowNetPos(false)}
      />
      <VenueKpiPopover
        venue={venuePop?.venue ?? null}
        color={venuePop?.color ?? "#38bdf8"}
        persona={persona}
        onClose={() => setVenuePop(null)}
      />
    </div>
  );
}

function ChartPanel({
  title,
  children,
  action,
}: {
  title: string;
  children: React.ReactNode;
  action?: React.ReactNode;
}) {
  return (
    <div className="rounded-lg border border-terminal-border bg-black flex flex-col">
      <div className="px-4 py-3 border-b border-terminal-border flex items-center justify-between gap-2">
        <h3 className="text-[10px] font-semibold uppercase tracking-widest text-gray-400">
          {title}
        </h3>
        {action}
      </div>
      <div className="h-[188px] w-full px-2 py-3">{children}</div>
    </div>
  );
}

// Muted institutional palette per venue (no neon orange/purple).
const VENUE_PALETTE: Record<string, string> = {
  bloomberg: "#a57b0a", // deep gold
  tradeweb: "#0e7490", // cyan-700
  marketaxess: "#64748b", // slate-500
  voice: "#94a3b8", // slate-400
};
const VENUE_FALLBACK = ["#475569", "#cbd5e1", "#0891b2"];

function venueColor(venue: string, idx: number): string {
  return VENUE_PALETTE[venue] ?? VENUE_FALLBACK[idx % VENUE_FALLBACK.length];
}

export function VenueLegend({
  venues,
  onPick,
}: {
  venues: string[];
  onPick?: (venue: string, color: string) => void;
}) {
  if (!venues.length) return null;
  return (
    <div className="flex items-center gap-3 flex-wrap">
      {venues.map((v, i) => {
        const color = venueColor(v, i);
        const content = (
          <>
            <span
              className="inline-block w-2 h-2 rounded-sm"
              style={{ background: color }}
            />
            {v}
          </>
        );
        const cls =
          "flex items-center gap-1.5 text-[10px] uppercase tracking-widest text-gray-300";
        return onPick ? (
          <button
            key={v}
            type="button"
            onClick={() => onPick(v, color)}
            className={`${cls} hover:text-white transition-colors`}
          >
            {content}
          </button>
        ) : (
          <span key={v} className={cls}>
            {content}
          </span>
        );
      })}
    </div>
  );
}

function TopDealersChart({ data }: { data: DealerPnlResponse | null }) {
  if (data === null) return <Loading />;
  if (!data.series.length || !data.venues.length) return <Empty />;

  const colorFor = (venue: string) =>
    venueColor(venue, data.venues.indexOf(venue));

  // Stack venues so each bar is the dealer's total P&L, colored by venue.
  // Negative-P&L venues are clamped to 0 in the visual (kept in tooltip)
  // so totals don't pull below zero.
  const rows = data.series.map((row) => {
    const total = data.venues.reduce(
      (acc, v) => acc + Number((row as any)[v] ?? 0),
      0
    );
    const clamped: Record<string, number> = {};
    for (const v of data.venues) {
      clamped[`${v}__bar`] = Math.max(0, Number((row as any)[v] ?? 0));
    }
    return { ...row, ...clamped, total };
  });

  const renderTooltip = ({
    active,
    payload,
    label,
  }: {
    active?: boolean;
    payload?: any[];
    label?: string;
  }) => {
    if (!active || !payload?.length) return null;
    const row = payload[0].payload;
    return (
      <div className="rounded border border-terminal-border bg-[#0f141c] px-3 py-2 text-[11px] text-gray-100 min-w-[160px]">
        <div className="font-semibold mb-1">{label}</div>
        <div className="text-gray-100 mb-2">
          Total{" "}
          <span className="font-mono">${Number(row.total).toFixed(1)}K</span>
        </div>
        <div className="space-y-0.5">
          {data.venues.map((v) => (
            <div key={v} className="flex items-center justify-between gap-3">
              <span className="flex items-center gap-1.5 text-gray-300">
                <span
                  className="inline-block w-2 h-2 rounded-sm"
                  style={{ background: colorFor(v) }}
                />
                {v}
              </span>
              <span className="font-mono text-gray-200">
                ${Number(row[v] ?? 0).toFixed(1)}K
              </span>
            </div>
          ))}
        </div>
      </div>
    );
  };

  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart
        data={rows}
        layout="vertical"
        margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
      >
        <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" horizontal={false} />
        <XAxis
          type="number"
          tickFormatter={(v: number) => `$${v}K`}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
        />
        <YAxis
          type="category"
          dataKey="dealer"
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          width={120}
          interval={0}
        />
        <Tooltip
          cursor={{ fill: "rgba(56, 189, 248, 0.06)" }}
          content={renderTooltip}
        />
        {data.venues.map((v, i) => (
          <Bar
            key={v}
            dataKey={`${v}__bar`}
            name={v}
            stackId="pnl"
            fill={colorFor(v)}
            isAnimationActive={false}
            radius={
              i === data.venues.length - 1 ? [0, 2, 2, 0] : [0, 0, 0, 0]
            }
          />
        ))}
      </BarChart>
    </ResponsiveContainer>
  );
}

function NetPositionChart({ data }: { data: NetPosition[] | null }) {
  if (data === null) return <Loading />;
  if (data.length === 0) return <Empty />;

  // Sort so longs (positive) appear at the top, shorts (negative) at the bottom.
  const sorted = [...data].sort(
    (a, b) => (b.net_position_mm ?? 0) - (a.net_position_mm ?? 0)
  );
  const maxAbs = Math.max(
    ...sorted.map((d) => Math.abs(d.net_position_mm ?? 0)),
    1
  );
  const xLim = Math.round(maxAbs * 1.15 * 10) / 10;

  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart
        data={sorted}
        layout="vertical"
        margin={{ top: 4, right: 16, bottom: 4, left: 0 }}
      >
        <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" horizontal={false} />
        <XAxis
          type="number"
          domain={[-xLim, xLim]}
          tickFormatter={(v: number) => `$${Number(v).toFixed(1)}M`}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
        />
        <YAxis
          type="category"
          dataKey="axe"
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          width={120}
          interval={0}
        />
        <Tooltip
          cursor={{ fill: "rgba(56, 189, 248, 0.06)" }}
          contentStyle={{
            background: "#0f141c",
            border: "1px solid #1f2937",
            borderRadius: 6,
            fontSize: 11,
            color: "#e5e7eb",
          }}
          labelStyle={{ color: "#f3f4f6" }}
          formatter={(v: number, key: string, ctx: any) => {
            if (key === "net_position_mm") {
              const n = Number(v);
              const tag = n >= 0 ? "long" : "short";
              return [
                `${n >= 0 ? "+" : ""}$${n.toFixed(1)}MM (${tag})`,
                "net position",
              ];
            }
            if (key === "trades")
              return [`${ctx?.payload?.trades ?? v} trades`, "fills"];
            return [v, key];
          }}
        />
        <Bar
          dataKey="net_position_mm"
          radius={[0, 2, 2, 0]}
          isAnimationActive={false}
        >
          {sorted.map((d, i) => (
            <Cell
              key={i}
              fill={(d.net_position_mm ?? 0) >= 0 ? "#22c55e" : "#ef4444"}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function AxesSoldChart({ data }: { data: AxeSold[] | null }) {
  if (data === null) return <Loading />;
  if (data.length === 0) return <Empty />;
  // Reserve room on the right for the % label so bars don't run into it.
  const maxNotional = Math.max(...data.map((d) => d.notional_mm || 0));
  // Round so axis ticks aren't floats like 94.39999.
  const xMax = Math.round(maxNotional * 1.18 * 10) / 10;
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart
        data={data}
        layout="vertical"
        margin={{ top: 4, right: 48, bottom: 4, left: 0 }}
      >
        <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" horizontal={false} />
        <XAxis
          type="number"
          domain={[0, xMax]}
          tickFormatter={(v: number) => `$${Number(v).toFixed(1)}M`}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
        />
        <YAxis
          type="category"
          dataKey="axe"
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          width={120}
        />
        <Tooltip
          cursor={{ fill: "rgba(56, 189, 248, 0.08)" }}
          contentStyle={{
            background: "#0f141c",
            border: "1px solid #1f2937",
            borderRadius: 6,
            fontSize: 11,
            color: "#e5e7eb",
          }}
          labelStyle={{ color: "#f3f4f6" }}
          formatter={(v: number, key: string, ctx: any) => {
            if (key === "notional_mm") {
              const pct = ctx?.payload?.pct_sold;
              return [
                `$${Number(v).toFixed(1)}MM (${pct?.toFixed(1)}%)`,
                "sold",
              ];
            }
            return [v, key];
          }}
        />
        <Bar
          dataKey="notional_mm"
          fill="#0369a1"
          radius={[0, 2, 2, 0]}
          isAnimationActive={false}
        >
          <LabelList
            dataKey="pct_sold"
            position="right"
            formatter={(v: number) => `${v.toFixed(1)}%`}
            fill="#e5e7eb"
            fontSize={10}
            fontFamily="JetBrains Mono, monospace"
          />
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  );
}

function TimeToCloseChart({ data }: { data: TimeToClosePoint[] | null }) {
  // Daily avg time-to-close trend (minutes), per the active persona's filter.
  if (data === null) return <Loading />;
  if (data.length === 0) return <Empty />;
  const fmt = (m: number) => {
    if (m >= 60) {
      const h = m / 60;
      return `${h.toFixed(1)}h`;
    }
    return `${m.toFixed(0)}m`;
  };
  return (
    <ResponsiveContainer width="100%" height="100%">
      <LineChart
        data={data}
        margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
      >
        <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="day"
          tickFormatter={(v: string) => (v ? v.slice(5) : "")}
          minTickGap={28}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
        />
        <YAxis
          tickFormatter={fmt}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          width={40}
        />
        <Tooltip
          cursor={{ stroke: "#38bdf8", strokeOpacity: 0.4 }}
          contentStyle={{
            background: "#0f141c",
            border: "1px solid #1f2937",
            borderRadius: 6,
            fontSize: 11,
            color: "#e5e7eb",
          }}
          labelStyle={{ color: "#f3f4f6" }}
          formatter={(v: number) => [fmt(Number(v)), "avg time to close"]}
        />
        <Line
          type="monotone"
          dataKey="avg_minutes"
          stroke="#38bdf8"
          strokeWidth={2}
          dot={false}
          activeDot={{ r: 3, fill: "#38bdf8" }}
          isAnimationActive={false}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}

function HitRatioChart({ data }: { data: HitRatioPoint[] | null }) {
  if (data === null) return <Loading />;
  if (data.length === 0) return <Empty />;
  return (
    <ResponsiveContainer width="100%" height="100%">
      <BarChart
        data={data}
        margin={{ top: 8, right: 16, bottom: 8, left: 0 }}
      >
        <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" vertical={false} />
        <XAxis
          dataKey="day"
          tickFormatter={(v: string) => (v ? v.slice(5) : "")}
          minTickGap={20}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
        />
        <YAxis
          tickFormatter={(v: number) => `${v}%`}
          domain={[0, 100]}
          ticks={[0, 25, 50, 75, 100]}
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          width={40}
        />
        <Tooltip
          cursor={{ fill: "rgba(56, 189, 248, 0.08)" }}
          contentStyle={{
            background: "#0f141c",
            border: "1px solid #1f2937",
            borderRadius: 6,
            fontSize: 11,
            color: "#e5e7eb",
          }}
          labelStyle={{ color: "#9ca3af" }}
          formatter={(v: number) => [`${v}%`, "hit ratio"]}
        />
        <Bar
          dataKey="hit_ratio"
          fill="#38bdf8"
          radius={[2, 2, 0, 0]}
          isAnimationActive={false}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}

function SpreadScatter({ data }: { data: ScatterPoint[] | null }) {
  if (data === null) return <Loading />;
  if (data.length === 0) return <Empty />;

  // Group by status so each gets its own colored series.
  // "passed" is excluded — it's noise for this view.
  const byStatus: Record<string, ScatterPoint[]> = {};
  for (const p of data) {
    if (p.status === "passed") continue;
    (byStatus[p.status] ||= []).push(p);
  }
  const order: ScatterPoint["status"][] = ["won", "lost", "pending"];

  return (
    <ResponsiveContainer width="100%" height="100%">
      <ScatterChart margin={{ top: 8, right: 16, bottom: 8, left: 0 }}>
        <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" />
        <XAxis
          type="number"
          dataKey="x"
          name="Quoted spread"
          unit=" bps"
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          domain={["auto", "auto"]}
        />
        <YAxis
          type="number"
          dataKey="y"
          name="Vs market"
          unit=" bps"
          tick={TICK_STYLE}
          axisLine={{ stroke: "#1f2937" }}
          tickLine={false}
          width={40}
          domain={["auto", "auto"]}
        />
        <ZAxis type="number" dataKey="notional" range={[20, 200]} />
        <Tooltip
          cursor={{ strokeDasharray: "3 3", stroke: "#374151" }}
          contentStyle={{
            background: "#0f141c",
            border: "1px solid #1f2937",
            borderRadius: 6,
            fontSize: 11,
            color: "#e5e7eb",
          }}
          labelStyle={{ color: "#9ca3af" }}
          formatter={(value: any, key: string) => {
            if (key === "x") return [`${Number(value).toFixed(1)}bps`, "quoted"];
            if (key === "y") return [`${Number(value).toFixed(2)}bps`, "vs market"];
            if (key === "notional")
              return [`$${(Number(value) / 1e6).toFixed(1)}MM`, "notional"];
            return [value, key];
          }}
        />
        {order.map((status) =>
          byStatus[status]?.length ? (
            <Scatter
              key={status}
              name={STATUS_LABEL[status]}
              data={byStatus[status]}
              fill={STATUS_COLOR[status]}
              fillOpacity={0.85}
              stroke={STATUS_COLOR[status]}
              strokeWidth={1}
              isAnimationActive={false}
            />
          ) : null
        )}
      </ScatterChart>
    </ResponsiveContainer>
  );
}

function Loading() {
  return (
    <div className="h-full flex items-center justify-center text-xs text-gray-500 animate-pulse-glow">
      loading…
    </div>
  );
}

function Empty() {
  return (
    <div className="h-full flex items-center justify-center text-xs text-gray-500">
      no data
    </div>
  );
}
