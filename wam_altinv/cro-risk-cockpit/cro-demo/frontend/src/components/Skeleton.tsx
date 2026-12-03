import { Loader2 } from 'lucide-react'

/**
 * Reusable loading-state primitives. Solve the "page renders zero-state for
 * a few seconds while API calls resolve, looking like all-clear instead of
 * loading" problem.
 *
 * Pattern: add `const [loading, setLoading] = useState(true)` to a page,
 * set false in `.finally()` after Promise.all, and use these components.
 */

/** Header pill shown while a page is loading its initial data. */
export function LoadingPill({ label = 'Loading risk data…' }: { label?: string }) {
  return (
    <span className="inline-flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-widest text-databricks-red bg-databricks-red/10 border border-databricks-red/40 px-2.5 py-1 rounded">
      <Loader2 className="w-3 h-3 animate-spin" /> {label}
    </span>
  )
}

/** Generic shimmer rectangle for individual numeric/text placeholders.
 *  Pass `className` directly so Tailwind JIT can see literal classes. */
export function SkelLine({ className = 'h-5 w-3/5' }: { className?: string }) {
  return <div className={`${className} rounded bg-slate-700/70 animate-pulse`} />
}

/** Card-shaped skeleton — drop in where a metric card normally lives. */
export function SkelCard({ rows = 3 }: { rows?: number }) {
  return (
    <div className="bg-[#0B1220] border border-[#1E3A5F] rounded p-4 animate-pulse">
      <div className="h-3 w-20 rounded bg-slate-700/60 mb-3" />
      <div className="h-6 w-3/5 rounded bg-slate-700/70 mb-2" />
      {Array.from({ length: Math.max(0, rows - 1) }).map((_, i) => (
        <div key={i} className="h-2.5 w-4/5 rounded bg-slate-800 mt-1.5" />
      ))}
    </div>
  )
}

/** Grid of card skeletons. Use as `<SkelCardGrid cols={3} count={3} />`. */
export function SkelCardGrid({ cols = 3, count = 3 }: { cols?: number; count?: number }) {
  const gridClass = cols === 2 ? 'grid-cols-2'
                  : cols === 4 ? 'grid-cols-4'
                  : cols === 6 ? 'grid-cols-6'
                  : 'grid-cols-3'
  return (
    <div className={`grid ${gridClass} gap-3`}>
      {Array.from({ length: count }).map((_, i) => <SkelCard key={i} />)}
    </div>
  )
}

/** Table skeleton — N ghost rows inside an existing Panel. */
export function SkelTableRows({ rows = 4, cols = 5 }: { rows?: number; cols?: number }) {
  return (
    <div className="space-y-2 animate-pulse">
      {Array.from({ length: rows }).map((_, ri) => (
        <div key={ri} className="flex items-center gap-3 py-1.5">
          {Array.from({ length: cols }).map((_, ci) => (
            <div
              key={ci}
              className="h-3 rounded bg-slate-700/50"
              style={{ width: `${[60, 90, 110, 80, 70, 50, 100, 120][ci % 8]}px` }}
            />
          ))}
        </div>
      ))}
    </div>
  )
}
