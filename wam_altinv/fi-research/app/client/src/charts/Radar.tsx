// Multi-series radar (spider) chart for comparing a few options across normalised
// axes — e.g. rebalance options on VaR reduction / rating / turnover / TE / concentration.
// Built on recharts + AppKit ChartContainer to match the rest of the charts module.
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  cn,
  type ChartConfig,
} from '@databricks/appkit-ui/react';
import { RadarChart, Radar as RRadar, PolarGrid, PolarAngleAxis, Legend } from 'recharts';
import { SERIES_COLORS } from './theme';

export interface RadarSeries {
  key: string;
  label: string;
  color?: string;
}

export function Radar({
  data,
  angleKey,
  series,
  height = 300,
  className,
}: {
  /** one row per axis: { [angleKey]: 'VaR ↓', opt1: 80, opt2: 100, ... } */
  data: Array<Record<string, string | number>>;
  angleKey: string;
  series: RadarSeries[];
  height?: number;
  className?: string;
}) {
  const config: ChartConfig = Object.fromEntries(
    series.map((s, i) => [s.key, { label: s.label, color: s.color ?? SERIES_COLORS[i % SERIES_COLORS.length] }]),
  );
  return (
    <ChartContainer config={config} className={cn('aspect-auto w-full', className)} style={{ height }}>
      <RadarChart data={data} margin={{ top: 12, right: 24, bottom: 12, left: 24 }}>
        <PolarGrid className="stroke-border" />
        <PolarAngleAxis dataKey={angleKey} className="text-[11px]" tick={{ fill: 'currentColor', opacity: 0.7 }} />
        <ChartTooltip content={<ChartTooltipContent />} />
        <Legend />
        {series.map((s, i) => {
          const color = s.color ?? SERIES_COLORS[i % SERIES_COLORS.length];
          return (
            <RRadar
              key={s.key}
              name={s.label}
              dataKey={s.key}
              stroke={color}
              fill={color}
              fillOpacity={0.12}
              strokeWidth={2}
              isAnimationActive
            />
          );
        })}
      </RadarChart>
    </ChartContainer>
  );
}
