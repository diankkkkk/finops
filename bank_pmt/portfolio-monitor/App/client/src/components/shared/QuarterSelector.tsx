import { Calendar } from 'lucide-react'

const QUARTERS = ['Q1 2026', 'Q4 2025', 'Q3 2025', 'Q2 2025', 'Q1 2025', 'Q4 2024']

export default function QuarterSelector({
  value,
  onChange,
}: {
  value: string
  onChange: (q: string) => void
}) {
  return (
    <div className="inline-flex items-center gap-2 rounded-lg border border-white/10 bg-white/[0.02] px-2.5 py-1">
      <Calendar className="h-3 w-3 text-slate-500" />
      <select
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="bg-transparent text-xs font-medium text-slate-200 outline-none cursor-pointer"
      >
        {QUARTERS.map((q) => (
          <option key={q} value={q} className="bg-surface-2 text-slate-200">
            {q}
          </option>
        ))}
      </select>
    </div>
  )
}
