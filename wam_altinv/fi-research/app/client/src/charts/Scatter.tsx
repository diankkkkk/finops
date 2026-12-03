// Scatter / frontier chart (e.g. Sharpe vs turnover) with an optional constraint
// line and a highlighted point (the recommended config). recharts + ChartContainer.
import {
  ChartContainer,
  ChartTooltip,
  ChartTooltipContent,
  cn,
  type ChartConfig,
} from '@databricks/appkit-ui/react';
import { ScatterChart, Scatter as RScatter, XAxis, YAxis, ZAxis, CartesianGrid, ReferenceLine } from 'recharts';
import { SERIES_COLORS, MARKER_COLOR } from './theme';

export interface ScatterPoint {
  x: number;
  y: number;
  label?: string;
  highlight?: boolean;
}

export function ScatterPlot({
  data,
  xLabel,
  yLabel,
  xFmt = (v: number) => `${v}`,
  yFmt = (v: number) => `${v}`,
  constraint,
  height = 280,
  className,
}: {
  data: ScatterPoint[];
  xLabel: string;
  yLabel: string;
  xFmt?: (v: number) => string;
  yFmt?: (v: number) => string;
  constraint?: { axis: 'x' | 'y'; value: number; label?: string };
  height?: number;
  className?: string;
}) {
  const base = data.filter((d) => !d.highlight);
  const hi = data.filter((d) => d.highlight);
  const config: ChartConfig = {
    base: { label: 'Runs', color: SERIES_COLORS[0] },
    hi: { label: 'Recommended', color: MARKER_COLOR },
  };

  return (
    <ChartContainer config={config} className={cn('aspect-auto w-full', className)} style={{ height }}>
      <ScatterChart margin={{ top: 12, right: 16, bottom: 24, left: 8 }}>
        <CartesianGrid strokeDasharray="3 3" className="stroke-border" />
        <XAxis
          type="number"
          dataKey="x"
          name={xLabel}
          tickFormatter={xFmt}
          tickLine={false}
          axisLine={false}
          tickMargin={8}
          domain={['dataMin', 'dataMax']}
          label={{ value: xLabel, position: 'insideBottom', offset: -12, fontSize: 11 }}
          className="text-[11px]"
        />
        <YAxis
          type="number"
          dataKey="y"
          name={yLabel}
          tickFormatter={yFmt}
          tickLine={false}
          axisLine={false}
          width={44}
          domain={['auto', 'auto']}
          label={{ value: yLabel, angle: -90, position: 'insideLeft', fontSize: 11 }}
          className="text-[11px]"
        />
        <ZAxis range={[60, 60]} />
        <ChartTooltip cursor={{ strokeDasharray: '3 3' }} content={<ChartTooltipContent hideLabel />} />
        {constraint &&
          (constraint.axis === 'x' ? (
            <ReferenceLine
              x={constraint.value}
              stroke={MARKER_COLOR}
              strokeDasharray="4 3"
              label={{ value: constraint.label, position: 'top', fontSize: 10, fill: MARKER_COLOR }}
            />
          ) : (
            <ReferenceLine
              y={constraint.value}
              stroke={MARKER_COLOR}
              strokeDasharray="4 3"
              label={{ value: constraint.label, position: 'right', fontSize: 10, fill: MARKER_COLOR }}
            />
          ))}
        <RScatter name="Runs" data={base} fill={SERIES_COLORS[0]} fillOpacity={0.55} />
        <RScatter name="Recommended" data={hi} fill={MARKER_COLOR} shape="star" />
      </ScatterChart>
    </ChartContainer>
  );
}
