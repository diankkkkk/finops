import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { ForecastPoint } from '../types'

interface Props {
  series: ForecastPoint[]
}

/** Actual demand line (solid) + forward ai_forecast line (dashed) with a lo/hi
 *  confidence band. The actual and forecast lines share an x-axis; the seam is
 *  marked with a vertical reference line at the last actual date. */
export function ForecastChart({ series }: Props) {
  const lastActual = [...series].reverse().find((p) => p.kind === 'actual')?.d

  // Bridge: include the last actual point in the forecast line so the two
  // segments visually connect at the seam.
  let bridged = false
  const data = series.map((p) => {
    const isForecast = p.kind === 'forecast'
    const row: Record<string, number | string | null | number[]> = {
      d: p.d.slice(5),
      band: isForecast && p.lo != null && p.hi != null ? [p.lo / 1e6, p.hi / 1e6] : null,
      actual: !isForecast ? p.notional_usd / 1e6 : null,
      forecast: isForecast ? p.notional_usd / 1e6 : null,
    }
    if (!isForecast && p.d === lastActual && !bridged) {
      row.forecast = p.notional_usd / 1e6
      bridged = true
    }
    return row
  })

  return (
    <ResponsiveContainer width="100%" height={260}>
      <ComposedChart data={data} margin={{ top: 10, right: 12, left: -8, bottom: 0 }}>
        <CartesianGrid stroke="#1b2230" vertical={false} />
        <XAxis dataKey="d" tick={{ fill: '#677084', fontSize: 10 }} interval={Math.ceil(data.length / 10)} axisLine={{ stroke: '#232a37' }} tickLine={false} minTickGap={24} />
        <YAxis tick={{ fill: '#677084', fontSize: 10 }} axisLine={false} tickLine={false} width={46} tickFormatter={(v) => `$${Number(v).toFixed(0)}M`} />
        {lastActual && (
          <ReferenceLine x={lastActual.slice(5)} stroke="#8aa0ff" strokeDasharray="3 3" strokeOpacity={0.5} label={{ value: 'forecast →', fill: '#8aa0ff', fontSize: 9, position: 'insideTopRight' }} />
        )}
        <Tooltip
          contentStyle={{ background: '#11151e', border: '1px solid #28303f', borderRadius: 8, fontSize: 12 }}
          labelStyle={{ color: '#99a3b6' }}
          formatter={(v, name) => {
            if (name === 'band') return [null, null] as unknown as [string, string]
            return [`$${Number(v).toFixed(1)}M`, name === 'actual' ? 'Actual' : 'Forecast']
          }}
        />
        <Area dataKey="band" stroke="none" fill="#8aa0ff" fillOpacity={0.12} connectNulls isAnimationActive={false} legendType="none" />
        <Line dataKey="actual" stroke="#c8d2dd" strokeWidth={1.8} dot={false} connectNulls isAnimationActive={false} />
        <Line dataKey="forecast" stroke="#8aa0ff" strokeWidth={1.8} strokeDasharray="5 4" dot={false} connectNulls isAnimationActive={false} />
      </ComposedChart>
    </ResponsiveContainer>
  )
}
