import { Line, LineChart, ResponsiveContainer } from "recharts";
import { Tile } from "../api";

export function MetricsTiles({
  tiles,
  loading,
  onTileClick,
}: {
  tiles: Tile[];
  loading: boolean;
  onTileClick?: (tile: Tile) => void;
}) {
  const cols = "grid-cols-2 sm:grid-cols-3 md:grid-cols-6";
  if (loading) {
    return (
      <div className={`grid ${cols} gap-2`}>
        {Array.from({ length: 6 }).map((_, i) => (
          <div
            key={i}
            className="rounded-lg border border-terminal-border bg-terminal-card p-3 h-[96px] animate-pulse-glow"
          />
        ))}
      </div>
    );
  }

  return (
    <div className={`grid ${cols} gap-2`}>
      {tiles.map((t, i) => (
        <KpiTile key={i} tile={t} onClick={onTileClick} />
      ))}
    </div>
  );
}

function KpiTile({
  tile,
  onClick,
}: {
  tile: Tile;
  onClick?: (tile: Tile) => void;
}) {
  const delta =
    typeof tile.change_value === "number"
      ? tile.change_value
      : typeof tile.change_pct === "number"
      ? tile.change_pct
      : undefined;
  const unit: "%" | "bps" = tile.change_unit ?? "%";
  const hasDelta = typeof delta === "number";

  const goodDirection = tile.lower_is_better
    ? (delta ?? 0) < 0
    : (delta ?? 0) >= 0;
  const deltaColor = !hasDelta
    ? "text-gray-500"
    : goodDirection
    ? "text-accent-profit"
    : "text-accent-loss";
  const arrow =
    !hasDelta || delta === 0 ? "→" : (delta as number) > 0 ? "↗" : "↘";
  const sign = (delta ?? 0) > 0 ? "+" : "";

  const clickable = !!onClick && !!tile.key;
  return (
    <button
      type="button"
      onClick={clickable ? () => onClick!(tile) : undefined}
      disabled={!clickable}
      className="text-left rounded-lg border border-terminal-border bg-terminal-card px-3 py-2.5 hover:border-accent-cyan/40 hover:bg-terminal-elevated/10 transition-colors duration-200 flex flex-col gap-1 min-w-0 focus:outline-none focus:border-accent-cyan/50 disabled:cursor-default"
      aria-label={clickable ? `Drill down on ${tile.label}` : undefined}
    >
      <div className="text-[9px] font-semibold uppercase tracking-widest text-gray-500 truncate">
        {tile.label}
      </div>
      <div className="text-base font-extrabold font-mono text-white leading-tight truncate">
        {tile.value}
      </div>
      {hasDelta && (
        <div className={`flex items-center gap-1 text-[10px] ${deltaColor} truncate`}>
          <span className="font-mono shrink-0">{arrow}</span>
          <span className="font-mono shrink-0">
            {sign}
            {(delta as number).toFixed(1)}
            {unit === "bps" ? "bps" : "%"}
          </span>
        </div>
      )}
      {tile.series && tile.series.length > 1 && (
        <Sparkline data={tile.series} good={goodDirection} />
      )}
    </button>
  );
}

function Sparkline({ data, good }: { data: number[]; good: boolean }) {
  const points = data.map((v, i) => ({ i, v }));
  const stroke = good ? "#22c55e" : "#ef4444";
  return (
    <div className="h-5 -mx-1 mt-0.5">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 1, right: 1, bottom: 1, left: 1 }}>
          <Line
            type="monotone"
            dataKey="v"
            stroke={stroke}
            strokeWidth={1.5}
            dot={false}
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
