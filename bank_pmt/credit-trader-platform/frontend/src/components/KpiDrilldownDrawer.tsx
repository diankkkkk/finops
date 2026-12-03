import { useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  LabelList,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { api, DrilldownResponse, Persona, Tile } from "../api";
import { Button } from "./ui/Button";

const TICK_STYLE = {
  fill: "#e5e7eb",
  fontSize: 10,
  fontFamily: "JetBrains Mono, monospace",
};

const TOOLTIP_STYLE = {
  background: "#0f141c",
  border: "1px solid #1f2937",
  borderRadius: 6,
  fontSize: 11,
  color: "#e5e7eb",
};

export function KpiDrilldownDrawer({
  tile,
  persona,
  onClose,
}: {
  tile: Tile | null;
  persona: Persona;
  onClose: () => void;
}) {
  const [data, setData] = useState<DrilldownResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!tile?.key) return;
    setData(null);
    setError(null);
    api
      .drilldown(tile.key, persona)
      .then(setData)
      .catch((e) => setError(String(e)));
  }, [tile?.key, persona]);

  useEffect(() => {
    if (!tile) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [tile, onClose]);

  if (!tile) return null;

  return (
    <>
      <div
        className="fixed inset-0 bg-black/60 z-40"
        onClick={onClose}
        aria-hidden
      />
      <aside
        className="fixed right-0 top-0 bottom-0 w-[560px] max-w-full z-50 bg-terminal-card border-l border-terminal-border flex flex-col animate-slide-in-right"
        role="dialog"
        aria-modal="true"
      >
        <div className="sticky top-0 px-5 py-4 border-b border-terminal-border bg-terminal-card flex items-start justify-between gap-4">
          <div>
            <div className="text-[11px] uppercase tracking-widest text-gray-100 font-semibold">
              {tile.label}
            </div>
            <div className="font-display text-2xl font-extrabold text-white leading-tight mt-1">
              {tile.value}
            </div>
            {(typeof tile.change_pct === "number" ||
              typeof tile.change_value === "number") && (
              <DeltaLine tile={tile} />
            )}
          </div>
          <button
            onClick={onClose}
            aria-label="Close"
            className="text-gray-400 hover:text-gray-100 text-2xl leading-none px-2 -mr-2"
          >
            ×
          </button>
        </div>

        <div className="flex-1 overflow-y-auto p-5 space-y-6">
          {error && (
            <div className="text-xs text-accent-loss">⚠ {error}</div>
          )}
          {!data && !error && <Skeleton />}
          {data && (
            <>
              <Section title="30-day trend" color={trendColor(data.series)}>
                <SeriesChart unit={data.unit} data={data.series} />
              </Section>
              <Section title="By sector" color="#38bdf8">
                <BreakdownBars unit={data.unit} data={data.by_sector} color="#38bdf8" />
              </Section>
              <Section title="By venue" color="#a855f7">
                <BreakdownBars unit={data.unit} data={data.by_venue} color="#a855f7" />
              </Section>
              <Section title="By rating" color="#9ca3af">
                <BreakdownBars unit={data.unit} data={data.by_rating} color="#9ca3af" />
              </Section>
            </>
          )}
        </div>

        <div className="sticky bottom-0 px-5 py-3 border-t border-terminal-border bg-terminal-card flex justify-end">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>
      </aside>
    </>
  );
}

function DeltaLine({ tile }: { tile: Tile }) {
  const delta =
    typeof tile.change_value === "number"
      ? tile.change_value
      : (tile.change_pct as number);
  const unit = tile.change_unit ?? "%";
  const goodDirection = tile.lower_is_better ? delta < 0 : delta >= 0;
  const color = goodDirection ? "text-accent-profit" : "text-accent-loss";
  const arrow = delta === 0 ? "→" : delta > 0 ? "↗" : "↘";
  const sign = delta > 0 ? "+" : "";
  return (
    <div className={`flex items-center gap-1 text-xs mt-1 ${color}`}>
      <span className="font-mono">{arrow}</span>
      <span className="font-mono">
        {sign}
        {delta.toFixed(1)}
        {unit === "bps" ? " bps" : "%"}
      </span>
      <span className="text-gray-500">vs last week</span>
    </div>
  );
}

function Section({
  title,
  children,
  color,
}: {
  title: string;
  children: React.ReactNode;
  color?: string;
}) {
  return (
    <section>
      <div
        className="text-[11px] font-semibold uppercase tracking-widest mb-2"
        style={{ color: color ?? "#ffffff" }}
      >
        {title}
      </div>
      {children}
    </section>
  );
}

function trendColor(series: { value: number | null }[]): string {
  const nonNull = series
    .map((d) => (d.value === null ? undefined : Number(d.value)))
    .filter((v): v is number => typeof v === "number");
  const grew = nonNull.length >= 2 ? nonNull[nonNull.length - 1] >= nonNull[0] : true;
  return grew ? "#22c55e" : "#ef4444";
}

function SeriesChart({
  data,
  unit,
}: {
  data: { day: string; value: number | null }[];
  unit: string;
}) {
  if (!data?.length)
    return <div className="text-xs text-gray-500">no data</div>;

  // Color the line by whether the metric grew or shrank across the 30-day window.
  const nonNull = data
    .map((d) => (d.value === null ? undefined : Number(d.value)))
    .filter((v): v is number => typeof v === "number");
  const grew = nonNull.length >= 2 ? nonNull[nonNull.length - 1] >= nonNull[0] : true;
  const stroke = grew ? "#22c55e" : "#ef4444"; // accent-profit / accent-loss

  return (
    <div className="h-[160px] bg-black rounded border border-terminal-border p-2">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={data} margin={{ top: 8, right: 12, bottom: 8, left: 0 }}>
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
            tickFormatter={(v: number) => `${v}${unit.trim()}`}
            tick={TICK_STYLE}
            axisLine={{ stroke: "#1f2937" }}
            tickLine={false}
            width={50}
          />
          <Tooltip
            cursor={{ stroke, strokeOpacity: 0.4 }}
            contentStyle={TOOLTIP_STYLE}
            labelStyle={{ color: "#f3f4f6" }}
            formatter={(v: number) => [`${v}${unit.trim()}`, "value"]}
          />
          <Line
            type="monotone"
            dataKey="value"
            stroke={stroke}
            strokeWidth={2}
            dot={false}
            isAnimationActive={false}
            connectNulls
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}

function BreakdownBars({
  data,
  unit,
  color,
}: {
  data: { bucket: string; value: number | null }[];
  unit: string;
  color: string;
}) {
  const filtered = data.filter((d) => d.value !== null);
  if (!filtered.length)
    return <div className="text-xs text-gray-500">no data</div>;

  // Percent KPIs render as whole-number percentages (e.g. `55%`).
  // Other units keep their suffix (bps, $M, $K).
  const isPct = unit.trim() === "%";
  const fmt = (v: number) =>
    isPct ? `${Math.round(v)}%` : `${v}${unit.trim()}`;

  // Reserve space on the right of the plot so end-of-bar labels don't clip.
  const maxAbs = Math.max(
    ...filtered.map((d) => Math.abs(Number(d.value ?? 0))),
    0.0001
  );
  const xMax = Math.round(maxAbs * 1.2 * 10) / 10;

  return (
    <div className="h-[180px] bg-black rounded border border-terminal-border p-2">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={filtered}
          layout="vertical"
          margin={{ top: 4, right: 36, bottom: 4, left: 0 }}
        >
          <CartesianGrid stroke="#1f2937" strokeDasharray="3 3" horizontal={false} />
          <XAxis
            type="number"
            domain={[0, xMax]}
            tick={TICK_STYLE}
            tickFormatter={fmt}
            axisLine={{ stroke: "#1f2937" }}
            tickLine={false}
            allowDecimals={!isPct}
          />
          <YAxis
            type="category"
            dataKey="bucket"
            tick={TICK_STYLE}
            axisLine={{ stroke: "#1f2937" }}
            tickLine={false}
            width={80}
          />
          <Tooltip
            cursor={{ fill: "rgba(56, 189, 248, 0.08)" }}
            contentStyle={TOOLTIP_STYLE}
            labelStyle={{ color: "#f3f4f6" }}
            formatter={(v: number) => [fmt(Number(v)), "value"]}
          />
          <Bar dataKey="value" radius={[0, 2, 2, 0]} isAnimationActive={false}>
            {filtered.map((_, i) => (
              <Cell key={i} fill={color} />
            ))}
            <LabelList
              dataKey="value"
              position="right"
              formatter={(v: number) => fmt(Number(v))}
              fill="#e5e7eb"
              fontSize={10}
              fontFamily="JetBrains Mono, monospace"
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="space-y-4 animate-pulse-glow">
      <div className="h-[160px] rounded bg-terminal-elevated/20" />
      <div className="h-[180px] rounded bg-terminal-elevated/20" />
      <div className="h-[180px] rounded bg-terminal-elevated/20" />
    </div>
  );
}
