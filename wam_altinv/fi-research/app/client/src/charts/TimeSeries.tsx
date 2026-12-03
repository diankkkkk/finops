// Multi-series time-series with event markers + optional threshold band.
// Built on recharts + AppKit ChartContainer. Data items: { t:number(epoch ms), [key]:number }.
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  cn,
  type ChartConfig,
} from '@databricks/appkit-ui/react';
import {
  LineChart,
  Line,
  Area,
  ComposedChart,
  XAxis,
  YAxis,
  CartesianGrid,
  ReferenceLine,
  ReferenceArea,
  Legend,
} from 'recharts';
import { SERIES_COLORS, MARKER_COLOR, BAND_FILL, fmtMonth } from './theme';

export interface Series {
  key: string;
  label: string;
  color?: string;
  area?: boolean;
  dashed?: boolean;
  yAxis?: 'left' | 'right';
}
export interface Marker {
  t: number;
  label: string;
  color?: string;
}
export interface Band {
  y1: number;
  y2: number;
  label?: string;
}

export function TimeSeries({
  data,
  series,
  markers = [],
  band,
  height = 260,
  yFmt = (v: number) => `${v}`,
  yFmtRight,
  xFmt = fmtMonth,
  yDomain,
  rightDomain,
  className,
}: {
  data: Record<string, number>[];
  series: Series[];
  markers?: Marker[];
  band?: Band;
  height?: number;
  yFmt?: (v: number) => string;
  yFmtRight?: (v: number) => string;
  xFmt?: (ms: number) => string;
  yDomain?: [number | 'auto' | 'dataMin' | 'dataMax', number | 'auto' | 'dataMin' | 'dataMax'];
  rightDomain?: [number | 'auto', number | 'auto'];
  className?: string;
}) {
  const config: ChartConfig = Object.fromEntries(
    series.map((s, i) => [s.key, { label: s.label, color: s.color ?? SERIES_COLORS[i % SERIES_COLORS.length] }]),
  );
  const hasRight = series.some((s) => s.yAxis === 'right');
  const hasArea = series.some((s) => s.area);
  const Chart = hasArea ? ComposedChart : LineChart;

  return (
    <ChartContainer config={config} className={cn('aspect-auto w-full', className)} style={{ height }}>
      <Chart data={data} margin={{ top: series.length > 1 ? 36 : 18, right: hasRight ? 12 : 12, bottom: 4, left: 4 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" className="stroke-border" />
        <XAxis
          dataKey="t"
          type="number"
          scale="time"
          domain={['dataMin', 'dataMax']}
          tickFormatter={xFmt}
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          minTickGap={48}
          className="text-[11px]"
        />
        <YAxis
          yAxisId="left"
          tickFormatter={yFmt}
          tickLine={false}
          axisLine={false}
          width={44}
          domain={yDomain}
          className="text-[11px]"
        />
        {hasRight && (
          <YAxis
            yAxisId="right"
            orientation="right"
            tickFormatter={yFmtRight ?? yFmt}
            tickLine={false}
            axisLine={false}
            width={44}
            domain={rightDomain}
            className="text-[11px]"
          />
        )}
        <ChartTooltip
          content={
            <ChartTooltipContent
              labelFormatter={(_: unknown, p: { payload?: { t?: number } }[]) => {
                const t = p?.[0]?.payload?.t;
                return typeof t === 'number' ? xFmt(t) : '';
              }}
            />
          }
        />

        {band && (
          <ReferenceArea
            yAxisId="left"
            y1={band.y1}
            y2={band.y2}
            fill={BAND_FILL}
            fillOpacity={0.12}
            strokeOpacity={0}
            label={band.label ? { value: band.label, position: 'insideTopLeft', fontSize: 10, fill: 'currentColor', opacity: 0.6 } : undefined}
          />
        )}
        {markers.map((m) => (
          <ReferenceLine
            key={`${m.t}-${m.label}`}
            yAxisId="left"
            x={m.t}
            stroke={m.color ?? MARKER_COLOR}
            strokeDasharray="4 3"
            strokeOpacity={0.7}
            label={{ value: m.label, position: 'top', fontSize: 10, fill: m.color ?? MARKER_COLOR }}
          />
        ))}

        {series.map((s, i) => {
          const color = s.color ?? SERIES_COLORS[i % SERIES_COLORS.length];
          const common = {
            yAxisId: s.yAxis ?? 'left',
            dataKey: s.key,
            name: s.label,
            stroke: color,
            strokeWidth: 2,
            strokeDasharray: s.dashed ? '5 4' : undefined,
            dot: false,
            connectNulls: true,
            isAnimationActive: true,
          } as const;
          return s.area ? (
            <Area key={s.key} type="monotone" {...common} fill={color} fillOpacity={0.12} />
          ) : (
            <Line key={s.key} type="monotone" {...common} />
          );
        })}
        {series.length > 1 && <Legend verticalAlign="top" height={28} iconType="plainline" wrapperStyle={{ fontSize: 11 }} />}
      </Chart>
    </ChartContainer>
  );
}
