import { useState, useRef, useCallback, useEffect } from 'react'
import {
  LayoutDashboard,
  ShieldAlert,
  Brain,
  BarChart3,
  MessageSquare,
  Network,
  Layers,
  FileText,
  Database,
} from 'lucide-react'
import { useAppState } from '@/context/AppStateContext'
import { getViewPath } from '@/lib/routes'
import { cn } from '@/lib/utils'
import type { ViewId } from '@/types'

const MIN_WIDTH = 200
const MAX_WIDTH = 400
const DEFAULT_WIDTH = 256 // w-64

const analyticsItems: { id: ViewId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'dashboard', label: 'Portfolio Companies', icon: LayoutDashboard },
  { id: 'covenants', label: 'Covenant Modeling', icon: ShieldAlert },
  { id: 'credit-risk', label: 'Systematic Credit Risk', icon: Brain },
  { id: 'quant', label: 'Factor Attribution', icon: BarChart3 },
  { id: 'positions', label: 'Pricing Feed', icon: Database },
]

const aiItems: { id: ViewId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'documents', label: 'Document Intelligence', icon: FileText },
  { id: 'agent', label: 'AI Agent Chat', icon: MessageSquare },
  { id: 'supervisor', label: 'Agent Orchestration', icon: Network },
]

const platformItems: { id: ViewId; label: string; icon: typeof LayoutDashboard }[] = [
  { id: 'platform', label: 'Platform & Federation', icon: Layers },
]

export default function LeftSidebar() {
  const { activeView, setActiveView } = useAppState()
  const [width, setWidth] = useState(() => {
    const saved = localStorage.getItem('ironshore_sidebar_width')
    return saved ? Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, Number(saved))) : DEFAULT_WIDTH
  })
  const isDragging = useRef(false)
  const startX = useRef(0)
  const startWidth = useRef(DEFAULT_WIDTH)

  const onMouseDown = useCallback((e: React.MouseEvent) => {
    isDragging.current = true
    startX.current = e.clientX
    startWidth.current = width
    document.body.style.cursor = 'col-resize'
    document.body.style.userSelect = 'none'
  }, [width])

  useEffect(() => {
    const onMouseMove = (e: MouseEvent) => {
      if (!isDragging.current) return
      const newWidth = Math.max(MIN_WIDTH, Math.min(MAX_WIDTH, startWidth.current + (e.clientX - startX.current)))
      setWidth(newWidth)
    }
    const onMouseUp = () => {
      if (!isDragging.current) return
      isDragging.current = false
      document.body.style.cursor = ''
      document.body.style.userSelect = ''
      localStorage.setItem('ironshore_sidebar_width', String(width))
    }
    window.addEventListener('mousemove', onMouseMove)
    window.addEventListener('mouseup', onMouseUp)
    return () => {
      window.removeEventListener('mousemove', onMouseMove)
      window.removeEventListener('mouseup', onMouseUp)
    }
  }, [width])

  return (
    <aside className="relative flex flex-col border-r border-white/5 bg-surface-1" style={{ width }}>
      <div className="flex items-center gap-3 border-b border-white/5 px-5 py-5">
        <img src="/ironshore-mark.svg" alt="Ironshore" className="h-9 w-9 flex-shrink-0" />
        <div className="min-w-0">
          <h1 className="text-base font-bold tracking-tight text-white truncate">ICP</h1>
          <p className="text-[11px] font-medium text-polo-300 truncate">Ironshore</p>
        </div>
      </div>

      <nav className="flex-1 space-y-1 px-3 py-4 overflow-y-auto">
        <p className="mb-2 px-3 text-[10px] font-semibold uppercase tracking-widest text-polo-400">
          Analytics
        </p>
        {analyticsItems.map(({ id, label, icon: Icon }) => (
          <a
            key={id}
            href={getViewPath(id)}
            onClick={(e) => {
              e.preventDefault()
              setActiveView(id)
            }}
            className={cn(
              'nav-item w-full',
              activeView === id
                ? 'bg-ironshore-500/10 text-ironshore-500 border border-ironshore-500/20'
                : 'text-polo-300 hover:bg-white/5 hover:text-white border border-transparent',
            )}
          >
            <Icon className="h-4 w-4 flex-shrink-0" />
            <span className="truncate">{label}</span>
          </a>
        ))}

        <p className="mb-2 mt-4 px-3 text-[10px] font-semibold uppercase tracking-widest text-polo-400">
          AI & Agents
        </p>
        {aiItems.map(({ id, label, icon: Icon }) => (
          <a
            key={id}
            href={getViewPath(id)}
            onClick={(e) => {
              e.preventDefault()
              setActiveView(id)
            }}
            className={cn(
              'nav-item w-full',
              activeView === id
                ? 'bg-ironshore-500/10 text-ironshore-500 border border-ironshore-500/20'
                : 'text-polo-300 hover:bg-white/5 hover:text-white border border-transparent',
            )}
          >
            <Icon className="h-4 w-4 flex-shrink-0" />
            <span className="truncate">{label}</span>
          </a>
        ))}

        <p className="mb-2 mt-4 px-3 text-[10px] font-semibold uppercase tracking-widest text-polo-400">
          Platform
        </p>
        {platformItems.map(({ id, label, icon: Icon }) => (
          <a
            key={id}
            href={getViewPath(id)}
            onClick={(e) => {
              e.preventDefault()
              setActiveView(id)
            }}
            className={cn(
              'nav-item w-full',
              activeView === id
                ? 'bg-ironshore-500/10 text-ironshore-500 border border-ironshore-500/20'
                : 'text-polo-300 hover:bg-white/5 hover:text-white border border-transparent',
            )}
          >
            <Icon className="h-4 w-4 flex-shrink-0" />
            <span className="truncate">{label}</span>
          </a>
        ))}
      </nav>

      <div className="border-t border-white/5 px-5 py-4">
        <p className="text-[10px] text-polo-400">Powered by Databricks</p>
      </div>

      {/* Resize handle */}
      <div
        onMouseDown={onMouseDown}
        className="absolute right-0 top-0 h-full w-1 cursor-col-resize hover:bg-accent-400/30 active:bg-accent-400/50 transition-colors z-10"
      />
    </aside>
  )
}
