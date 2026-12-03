import {
  LayoutDashboard, TrendingUp, Boxes, Sparkles, ShieldCheck,
  ArrowLeftRight, Target, AlertTriangle, Users, Bot, ExternalLink,
  type LucideIcon,
} from "lucide-react"

export interface NavItem { id: string; label: string; Icon: LucideIcon; external?: boolean }

export const NAV: NavItem[] = [
  { id: "sec-exec", label: "Executive Summary", Icon: LayoutDashboard },
  { id: "sec-opex", label: "AI as % of Opex", Icon: TrendingUp },
  { id: "sec-mix", label: "Model Providers", Icon: Boxes },
  { id: "sec-genie", label: "Genie", Icon: Sparkles, external: true },
  { id: "sec-control", label: "Spend Controls", Icon: ShieldCheck },
  { id: "sec-realloc", label: "Reallocation", Icon: ArrowLeftRight },
  { id: "sec-value", label: "Value Lens", Icon: Target },
  { id: "sec-workforce", label: "Workforce Leverage", Icon: Users },
  { id: "sec-risk", label: "Provider Risk", Icon: AlertTriangle },
]

export function Sidebar({ active, onNavigate, onAssistant, genieUrl }: {
  active: string
  onNavigate: (id: string) => void
  onAssistant: () => void
  genieUrl?: string
}) {
  return (
    <aside className="side">
      <div className="navlbl">Navigate</div>
      <nav className="nav">
        {NAV.map(({ id, label, Icon, external }) => {
          // The Genie item opens the Genie agent in the workspace (new tab).
          if (external && id === "sec-genie") {
            const href = genieUrl || undefined
            return (
              <a key={id} className="navitem" href={href} target="_blank" rel="noopener noreferrer"
                aria-disabled={!href} onClick={(e) => { if (!href) e.preventDefault() }}>
                <span className="ic"><Icon size={17} /></span>
                <span className="lbl">{label}</span>
                <ExternalLink size={13} style={{ marginLeft: "auto", opacity: 0.55 }} />
              </a>
            )
          }
          return (
            <button key={id} className={`navitem${active === id ? " active" : ""}`} onClick={() => onNavigate(id)}>
              <span className="ic"><Icon size={17} /></span>
              <span className="lbl">{label}</span>
            </button>
          )
        })}
      </nav>

      <div className="assistant-wrap">
        <button className="assistant-btn" onClick={onAssistant}>
          <Bot size={17} /> AI Assistant
        </button>
      </div>
    </aside>
  )
}
