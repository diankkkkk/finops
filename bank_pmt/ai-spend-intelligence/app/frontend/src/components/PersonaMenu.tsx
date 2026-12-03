import { useEffect, useRef, useState } from "react"
import { ChevronDown } from "lucide-react"
import type { Persona } from "../lib/types"

export function PersonaMenu({ personas, activeId, onSelect }: {
  personas: Persona[]
  activeId: string
  onSelect: (id: string) => void
}) {
  const [open, setOpen] = useState(false)
  const ref = useRef<HTMLDivElement>(null)
  const active = personas.find((p) => p.id === activeId) || personas[0]

  useEffect(() => {
    const h = (e: MouseEvent) => { if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false) }
    document.addEventListener("click", h)
    return () => document.removeEventListener("click", h)
  }, [])

  if (!active) return null
  return (
    <div className="persona-menu" ref={ref}>
      <button className="persona" onClick={() => setOpen((o) => !o)} aria-haspopup="listbox" aria-expanded={open}>
        <div className="avatar">{active.avatar}</div>
        <div className="who"><b>{active.name}</b><span>{active.role}</span></div>
        <ChevronDown size={14} className="caret" />
      </button>
      {open && (
        <div className="persona-dd" role="listbox">
          {personas.map((p) => (
            <button key={p.id} className={`persona-opt${p.id === activeId ? " on" : ""}`} role="option" aria-selected={p.id === activeId}
              onClick={() => { onSelect(p.id); setOpen(false) }}>
              <div className="avatar sm">{p.avatar}</div>
              <div className="who"><b>{p.name}</b><span>{p.role}</span></div>
            </button>
          ))}
        </div>
      )}
    </div>
  )
}
