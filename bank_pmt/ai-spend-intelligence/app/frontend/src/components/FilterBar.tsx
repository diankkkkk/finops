import { useEffect, useRef, useState } from "react"
import { ChevronDown, X } from "lucide-react"
import type { Dashboard, FilterState } from "../lib/types"
import { EMPTY_FILTERS, anyActive, lobOptionsFor } from "../lib/filters"

function Dropdown({ label, value, options, onChange }: {
  label: string; value: string; options: string[]; onChange: (v: string) => void
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener("click", h); return () => document.removeEventListener("click", h)
  }, [])
  const shorten = (s: string) => (s.length > 22 ? s.slice(0, 20) + "…" : s)
  return (
    <div className="filt" ref={ref}>
      <label>{label}</label>
      <button className={`sel${value !== "All" ? " active" : ""}`} onClick={() => setOpen((o) => !o)}>
        <span>{shorten(value)}</span><ChevronDown size={13} className="cx" />
      </button>
      {open && (
        <div className="dd">
          {["All", ...options].map((o) => (
            <button key={o} className={`dd-opt${o === value ? " on" : ""}`} onClick={() => { onChange(o); setOpen(false) }}>{o}</button>
          ))}
        </div>
      )}
    </div>
  )
}

export function FilterBar({ base, filters, onChange }: {
  base: Dashboard; filters: FilterState; onChange: (f: FilterState) => void
}) {
  const opt = base.filters.options
  const set = (k: keyof FilterState, v: string) => {
    const next = { ...filters, [k]: v }
    // cascade: changing legal entity resets an LOB no longer valid
    if (k === "legal_entity") {
      const validLobs = lobOptionsFor(base, v)
      if (filters.lob !== "All" && !validLobs.includes(filters.lob)) next.lob = "All"
    }
    onChange(next)
  }
  const active = anyActive(filters)
  const lobOpts = lobOptionsFor(base, filters.legal_entity)
  return (
    <div className="filters">
      <Dropdown label="Region" value={filters.region} options={opt.region} onChange={(v) => set("region", v)} />
      <Dropdown label="Legal Entity" value={filters.legal_entity} options={opt.legal_entity} onChange={(v) => set("legal_entity", v)} />
      <Dropdown label="LOB / Cost Centre" value={filters.lob} options={lobOpts} onChange={(v) => set("lob", v)} />
      <Dropdown label="Workspace" value={filters.workspace} options={opt.workspace} onChange={(v) => set("workspace", v)} />
      <Dropdown label="Model Provider" value={filters.provider} options={opt.provider} onChange={(v) => set("provider", v)} />
      <button className="clear" title="Clear filters" onClick={() => onChange({ ...EMPTY_FILTERS })} disabled={!active}>
        <X size={16} />
      </button>
    </div>
  )
}
