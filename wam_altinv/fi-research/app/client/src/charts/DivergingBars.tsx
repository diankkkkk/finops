// Horizontal diverging bars (signed values), e.g. active weights or stress
// relative returns. Positive vs negative coloured; zero reference line.
import { ChartContainer, ChartTooltip, ChartTooltipContent, cn, type ChartConfig } from '@databricks/appkit-ui/react';
import { BarChart, Bar, Cell, XAxis, YAxis, CartesianGrid, ReferenceLine, LabelList } from 'recharts';

export interface DivergingDatum {
  label: string;
  value: number;
  flagged?: boolean;
}

export function DivergingBars({
  data,
  valueFmt = (v: number) => `${v}`,
  height = 240,
  posColor = '#059669',
  negColor = '#e11d48',
  showValueLabels = true,
  className,
}: {
  data: DivergingDatum[];
  valueFmt?: (v: number) => string;
  height?: number;
  posColor?: string;
  negColor?: string;
  showValueLabels?: boolean;
  className?: string;
}) {
  const config: ChartConfig = { value: { label: 'Value' } };
  // Pad the numeric domain so bars never hit the plot edge — leaves room for the
  // value labels placed just outside each bar end.
  const vals = data.map((d) => d.value);
  const lo = Math.min(0, ...vals);
  const hi = Math.max(0, ...vals);
  const pad = (Math.max(Math.abs(lo), Math.abs(hi)) || 1) * 0.3;
  return (
    <ChartContainer config={config} className={cn('aspect-auto w-full', className)} style={{ height }}>
      <BarChart layout="vertical" data={data} margin={{ top: 4, right: 16, bottom: 4, left: 8 }}>
        <CartesianGrid horizontal={false} strokeDasharray="3 3" className="stroke-border" />
        <XAxis type="number" domain={[lo - pad, hi + pad]} tickFormatter={valueFmt} tickLine={false} axisLine={false} className="text-[11px]" />
        <YAxis
          type="category"
          dataKey="label"
          width={150}
          tickLine={false}
          axisLine={false}
          className="text-[11px]"
        />
        <ChartTooltip content={<ChartTooltipContent hideIndicator />} />
        <ReferenceLine x={0} stroke="currentColor" strokeOpacity={0.4} />
        <Bar dataKey="value" radius={3} isAnimationActive>
          {data.map((d, i) => (
            <Cell
              key={i}
              fill={d.value >= 0 ? posColor : negColor}
              fillOpacity={d.flagged ? 1 : 0.78}
              stroke={d.flagged ? (d.value >= 0 ? posColor : negColor) : undefined}
              strokeWidth={d.flagged ? 2 : 0}
            />
          ))}
          {showValueLabels && (
            <LabelList
              dataKey="value"
              // eslint-disable-next-line @typescript-eslint/no-explicit-any
              content={(props: any) => {
                const x = Number(props.x ?? 0);
                const y = Number(props.y ?? 0);
                const w = Number(props.width ?? 0);
                const h = Number(props.height ?? 0);
                const v = Number(props.value ?? 0);
                // Negative bars extend left of zero, so place their label off the LEFT
                // edge; positive bars off the RIGHT edge — never over the axis/center.
                const tx = v >= 0 ? x + w + 6 : x - 6;
                return (
                  <text
                    x={tx}
                    y={y + h / 2}
                    dy={3}
                    textAnchor={v >= 0 ? 'start' : 'end'}
                    className="fill-foreground text-[10px] tabular-nums"
                  >
                    {valueFmt(v)}
                  </text>
                );
              }}
            />
          )}
        </Bar>
      </BarChart>
    </ChartContainer>
  );
}
