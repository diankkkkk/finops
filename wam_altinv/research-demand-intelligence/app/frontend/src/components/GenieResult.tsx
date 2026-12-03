import { useState } from 'react'
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import { detectChart, shortLabel, toChartData } from './genieChartUtils'

interface Props {
  columns: string[]
  rows: string[][]
  /** 'rail' = light-on-dark research rail; 'term' = terminal modal theme. */
  variant: 'rail' | 'term'
}

const SERIES = ['#8aa0ff', '#b07aff', '#6fae8f']
const TERM_SERIES = ['#e8b04b', '#46c08a', '#8aa0ff']

/** Renders a Genie tabular result. When the result is chartable (one
 *  categorical column + >=1 numeric column, small row count) it shows a compact
 *  bar chart with a Chart/Table toggle, defaulting to the chart. Otherwise it
 *  shows the table only. Everything stays within the bubble width. */
export function GenieResult({ columns, rows, variant }: Props) {
  const shape = detectChart(columns, rows)
  const [mode, setMode] = useState<'chart' | 'table'>(shape ? 'chart' : 'table')

  const tblClass = variant === 'term' ? 'term-restbl' : 'restbl'
  const colors = variant === 'term' ? TERM_SERIES : SERIES
  const axisColor = variant === 'term' ? '#6b7585' : '#677084'
  const gridColor = variant === 'term' ? '#1a2128' : '#1b2230'
  const tipBg = variant === 'term' ? '#060809' : '#11151e'
  const tipBorder = variant === 'term' ? '#1f2730' : '#28303f'

  const table = (
    <div className="genie-result-scroll">
      <table className={tblClass}>
        <thead>
          <tr>{columns.map((c) => <th key={c}>{c}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map((r, ri) => (
            <tr key={ri}>{r.map((c, ci) => <td key={ci}>{c}</td>)}</tr>
          ))}
        </tbody>
      </table>
    </div>
  )

  if (!shape) return table

  const data = toChartData(columns, rows, shape)
  const valueCols = shape.valueIdxs.map((i) => columns[i])
  const multi = valueCols.length > 1

  return (
    <div className="genie-result">
      <div className={`genie-result-toggle ${variant}`}>
        <button
          className={mode === 'chart' ? 'on' : ''}
          onClick={() => setMode('chart')}
          type="button"
        >
          Chart
        </button>
        <button
          className={mode === 'table' ? 'on' : ''}
          onClick={() => setMode('table')}
          type="button"
        >
          Table
        </button>
      </div>
      {mode === 'table' ? (
        table
      ) : (
        <div className="genie-result-chart">
          <ResponsiveContainer width="100%" height={Math.min(60 + data.length * 26, 300)}>
            <BarChart
              data={data}
              layout="vertical"
              margin={{ top: 4, right: 14, left: 4, bottom: 4 }}
            >
              <CartesianGrid stroke={gridColor} horizontal={false} />
              <XAxis
                type="number"
                tick={{ fill: axisColor, fontSize: 10 }}
                axisLine={false}
                tickLine={false}
                tickFormatter={(v) => compact(Number(v))}
              />
              <YAxis
                type="category"
                dataKey="__label"
                tick={{ fill: axisColor, fontSize: 10 }}
                axisLine={false}
                tickLine={false}
                width={92}
                tickFormatter={(v) => shortLabel(String(v))}
              />
              <Tooltip
                contentStyle={{ background: tipBg, border: `1px solid ${tipBorder}`, borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: axisColor }}
                formatter={(v, name) => [compact(Number(v)), String(name)]}
              />
              {multi && <Legend wrapperStyle={{ fontSize: 10, color: axisColor }} />}
              {valueCols.map((col, i) => (
                <Bar key={col} dataKey={col} fill={colors[i % colors.length]} radius={[0, 2, 2, 0]} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </div>
  )
}

/** Compact number formatting for axis ticks / tooltips. */
function compact(n: number): string {
  const abs = Math.abs(n)
  if (abs >= 1e9) return (n / 1e9).toFixed(1).replace(/\.0$/, '') + 'B'
  if (abs >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, '') + 'M'
  if (abs >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'K'
  return String(n)
}
