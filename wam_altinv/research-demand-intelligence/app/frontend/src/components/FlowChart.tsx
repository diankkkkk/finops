import {
  Bar,
  BarChart,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { FlowPoint } from '../types'

export function FlowChart({ flow }: { flow: FlowPoint[] }) {
  const data = flow.map((f) => ({
    date: f.date.slice(5),
    net: f.net_client_flow_mm,
    streak: f.session_count,
  }))
  return (
    <ResponsiveContainer width="100%" height={200}>
      <BarChart data={data} margin={{ top: 8, right: 8, left: -16, bottom: 0 }}>
        <XAxis dataKey="date" tick={{ fill: '#677084', fontSize: 10 }} interval={2} axisLine={{ stroke: '#232a37' }} tickLine={false} />
        <YAxis tick={{ fill: '#677084', fontSize: 10 }} axisLine={false} tickLine={false} />
        <ReferenceLine y={0} stroke="#232a37" />
        <Tooltip
          contentStyle={{ background: '#1b212d', border: '1px solid #232a37', borderRadius: 8, fontSize: 12 }}
          labelStyle={{ color: '#98a2b3' }}
          formatter={(v) => [`$${v}mm`, 'Net client flow']}
        />
        <Bar dataKey="net" radius={[2, 2, 0, 0]}>
          {data.map((d, i) => (
            <Cell
              key={i}
              fill={d.net < 0 ? (d.streak >= 3 ? '#e0556b' : '#7d3a45') : '#4a5568'}
            />
          ))}
        </Bar>
      </BarChart>
    </ResponsiveContainer>
  )
}
