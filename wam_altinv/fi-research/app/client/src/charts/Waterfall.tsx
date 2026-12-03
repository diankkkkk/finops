// Attribution waterfall — cumulative contributions (e.g. AltSig bps by feature).
// Implemented as a stacked bar: an invisible "base" offset + the visible value.
import { ChartContainer, ChartTooltip, ChartTooltipContent, cn, type ChartConfig } from '@databricks/appkit-ui/react';
import { BarChart, Bar, Cell, XAxis, YAxis, CartesianGrid, LabelList } from 'recharts';
import { SERIES_COLORS } from './theme';

export interface WaterfallDatum {
  label: string;
  value: number;
}

export function Waterfall({
  data,
  valueFmt = (v: number) => `${v}`,
  height = 240,
  color = SERIES_COLORS[0],
  totalLabel = 'Total',
  className,
}: {
  data: WaterfallDatum[];
  valueFmt?: (v: number) => string;
  height?: number;
  color?: string;
  totalLabel?: string;
  className?: string;
}) {
  // Build cumulative base offsets; append a Total bar from 0.
  let run = 0;
  const rows = data.map((d) => {
    const base = run;
    run += d.value;
    return { label: d.label, base, value: d.value, isTotal: false };
  });
  rows.push({ label: totalLabel, base: 0, value: run, isTotal: true });

  const config: ChartConfig = { value: { label: 'Contribution', color } };
  return (
    <ChartContainer config={config} className={cn('aspect-auto w-full', className)} style={{ height }}>
      <BarChart data={rows} margin={{ top: 16, right: 12, bottom: 4, left: 4 }}>
        <CartesianGrid vertical={false} strokeDasharray="3 3" className="stroke-border" />
        <XAxis dataKey="label" tickLine={false} axisLine={false} interval={0} className="text-[10px]" tickMargin={8} />
        <YAxis tickFormatter={valueFmt} tickLine={false} axisLine={false} width={44} className="text-[11px]" />
        <ChartTooltip content={<ChartTooltipContent hideIndicator />} />
        <Bar dataKey="base" stackId="w" fill="transparent" isAnimationActive={false} />
        <Bar dataKey="value" stackId="w" radius={3} isAnimationActive>
          {rows.map((r, i) => (
            <Cell key={i} fill={color} fillOpacity={r.isTotal ? 1 : 0.6} />
          ))}
          <LabelList dataKey="value" position="top" formatter={(v) => valueFmt(Number(v))} className="fill-foreground text-[10px]" />
        </Bar>
      </BarChart>
    </ChartContainer>
  );
}
