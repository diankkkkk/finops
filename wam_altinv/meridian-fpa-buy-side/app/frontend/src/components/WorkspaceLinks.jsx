import React, { useState, useEffect } from 'react'
import { fetchJson } from '../lib/api.js'

// Deep-links from the app into the Databricks assets that power it (UC schema, Genie space,
// SQL warehouse, SQL editor). Lets an SA click through during a demo to prove the substance
// behind the UI. Fetched from /api/workspace-links, which builds real workspace URLs from the
// injected host + configured ids — so it only shows links that actually resolve.
export default function WorkspaceLinks() {
  const [links, setLinks] = useState(null)
  const [open, setOpen] = useState(false)

  useEffect(() => {
    fetchJson('/api/workspace-links')
      .then((r) => setLinks(r.links || []))
      .catch(() => setLinks([]))
  }, [])

  if (!links || links.length === 0) return null

  return (
    <div className="relative">
      <button onClick={() => setOpen((v) => !v)}
              className="flex items-center gap-1.5 text-[11px] text-brand-700 font-medium hover:text-brand-800 transition-colors"
              aria-haspopup="true" aria-expanded={open}>
        <span aria-hidden>⚙</span> Built on Databricks — inspect the assets
        <span aria-hidden className="text-ink-300">{open ? '▾' : '▸'}</span>
      </button>
      {open && (
        <div role="menu"
             className="absolute bottom-6 right-0 z-40 w-80 rounded-ctl border border-hair bg-surface p-2 shadow-lg">
          <div className="eyebrow px-2 pt-1 pb-1.5 text-ink-400">Open in the workspace</div>
          {links.map((l) => (
            <a key={l.key} href={l.url} target="_blank" rel="noreferrer" role="menuitem"
               className="block rounded-ctl px-2 py-1.5 hover:bg-canvas transition-colors group">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-ink">{l.label}</span>
                <span className="num text-[10px] text-ink-400 truncate max-w-[9rem]">{l.detail}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-[11px] text-ink-500 leading-snug">{l.note}</span>
                <span className="text-[11px] text-brand-600 opacity-0 group-hover:opacity-100 transition-opacity shrink-0">open ↗</span>
              </div>
            </a>
          ))}
        </div>
      )}
    </div>
  )
}
