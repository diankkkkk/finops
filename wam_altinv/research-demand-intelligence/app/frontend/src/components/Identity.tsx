import { useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { InfoButton } from './InfoButton'

const USER = {
  name: 'Alex Morgan',
  email: 'alex.morgan@example.com',
  initials: 'AM',
}

export function Identity() {
  const [open, setOpen] = useState(false)
  const [workspace, setWorkspace] = useState('')
  const ref = useRef<HTMLDivElement>(null)

  useEffect(() => {
    api.config().then((c) => setWorkspace(c.workspace_name)).catch(console.error)
  }, [])

  useEffect(() => {
    if (!open) return
    function onDoc(e: MouseEvent) {
      if (!ref.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('mousedown', onDoc)
    return () => document.removeEventListener('mousedown', onDoc)
  }, [open])

  return (
    <div className="identity" ref={ref}>
      <InfoButton feature="unity-catalog" />
      <button className={`identity-chip ${open ? 'active' : ''}`} onClick={() => setOpen((o) => !o)}>
        <span className="avatar">
          {USER.initials}
          <span className="presence" />
        </span>
        <span className="identity-meta">
          <span className="identity-name">{USER.name}</span>
          <span className="identity-status">
            <span className="status-dot" /> Signed in · Databricks SSO
          </span>
        </span>
        <svg className="chev" viewBox="0 0 12 12" width="11" height="11" aria-hidden="true">
          <path d="M2.5 4.5 6 8l3.5-3.5" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>

      {open && (
        <div className="identity-menu" role="menu">
          <div className="identity-menu-head">
            <span className="avatar lg">
              {USER.initials}
              <span className="presence" />
            </span>
            <div>
              <div className="identity-name">{USER.name}</div>
              <div className="identity-email">{USER.email}</div>
            </div>
          </div>
          <div className="identity-menu-row">
            <span className="imk">Workspace</span>
            <span className="imv">{workspace}</span>
          </div>
          <div className="identity-menu-row">
            <span className="imk">Authentication</span>
            <span className="imv ok">
              <span className="status-dot" /> Single sign-on active
            </span>
          </div>
          <div className="identity-menu-note">
            Your session and every query you run are governed by Unity Catalog. Access and lineage
            are audited centrally.
          </div>
        </div>
      )}
    </div>
  )
}
