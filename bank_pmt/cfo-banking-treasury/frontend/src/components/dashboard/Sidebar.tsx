import { cn } from "../../lib/utils"
import {
  LayoutDashboard,
  Activity,
  Droplets,
  Landmark,
  ClipboardCheck,
  MessageSquare,
  Settings,
  LogOut,
  X,
  Network,
  ExternalLink,
} from "lucide-react"

export type SidebarPage =
  | "command"
  | "alm"
  | "liquidity"
  | "capital"
  | "alco"
  | "architecture"

type NavIcon = typeof LayoutDashboard

type NavItem =
  | { kind: "page"; id: SidebarPage; label: string; icon: NavIcon; alert?: boolean }
  | { kind: "genie"; label: string; icon: NavIcon }

import { GENIE_ONE_URL } from "../../lib/links"

const navSections: { heading?: string; items: NavItem[] }[] = [
  {
    items: [{ kind: "page", id: "command", label: "Command Center", icon: LayoutDashboard, alert: true }],
  },
  {
    heading: "TREASURY FUNCTIONS",
    items: [
      { kind: "page", id: "alm", label: "ALM / Interest-Rate Risk", icon: Activity },
      { kind: "page", id: "liquidity", label: "Liquidity & FedNow", icon: Droplets },
      { kind: "page", id: "capital", label: "Capital", icon: Landmark },
    ],
  },
  {
    heading: "RISK & GOVERNANCE",
    items: [
      { kind: "page", id: "alco", label: "ALCO / Governance", icon: ClipboardCheck },
    ],
  },
  {
    heading: "SMART ASSIST",
    items: [{ kind: "genie", label: "Genie One", icon: MessageSquare }],
  },
  {
    heading: "PLATFORM",
    items: [
      { kind: "page", id: "architecture", label: "Platform & Architecture", icon: Network },
    ],
  },
]

interface SidebarProps {
  activePage: SidebarPage
  onNavigate: (page: SidebarPage) => void
  isOpen?: boolean
  onClose?: () => void
}

export function Sidebar({ activePage, onNavigate, isOpen = false, onClose }: SidebarProps) {
  const handleNavigate = (page: SidebarPage) => {
    onNavigate(page)
    onClose?.()
  }

  return (
    <>
      {isOpen && (
        <div className="fixed inset-0 bg-black/50 z-40 lg:hidden" onClick={onClose} aria-hidden="true" />
      )}

      <aside
        className={cn(
          "fixed lg:static inset-y-0 left-0 z-50 w-[264px] lg:w-[232px] shrink-0 bg-card border-r border-border flex flex-col h-screen",
          "transform transition-transform duration-200 ease-out lg:transform-none",
          isOpen ? "translate-x-0" : "-translate-x-full lg:translate-x-0"
        )}
      >
        <div className="px-5 py-5 flex items-center justify-between">
          <div className="flex items-center gap-3">
            <img src="/static/databank-logo.png" alt="Databank Logo" className="w-10 h-10 object-contain" />
            <div>
              <div className="text-[15px] font-bold text-foreground leading-tight">Databank</div>
              <div className="text-xs text-muted-foreground leading-tight">Treasury Command Center</div>
            </div>
          </div>
          {onClose && (
            <button onClick={onClose} className="lg:hidden p-2 -mr-2 rounded-lg hover:bg-muted transition-colors" aria-label="Close menu">
              <X className="w-5 h-5 text-muted-foreground" />
            </button>
          )}
        </div>

        <nav className="flex-1 px-3 mt-2 overflow-y-auto">
          {navSections.map((section, sIdx) => (
            <div key={sIdx} className={sIdx > 0 ? "mt-5" : ""}>
              {section.heading && (
                <div className="px-3 mb-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
                  {section.heading}
                </div>
              )}
              {section.items.map((item) => {
                const Icon = item.icon
                if (item.kind === "genie") {
                  return (
                    <a
                      key="genie"
                      href={GENIE_ONE_URL}
                      target="_blank"
                      rel="noreferrer"
                      onClick={() => onClose?.()}
                      className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors mb-0.5 border-l-2 border-transparent text-muted-foreground hover:bg-muted hover:text-foreground"
                    >
                      <Icon className="w-[18px] h-[18px]" />
                      <span className="flex-1 text-left">{item.label}</span>
                      <ExternalLink className="w-3.5 h-3.5 text-muted-foreground/70" />
                    </a>
                  )
                }
                const isActive = activePage === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => handleNavigate(item.id)}
                    className={cn(
                      "w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors mb-0.5 border-l-2",
                      isActive ? "bg-primary/10 text-primary border-primary" : "border-transparent text-muted-foreground hover:bg-muted hover:text-foreground"
                    )}
                  >
                    <Icon className="w-[18px] h-[18px]" />
                    <span className="flex-1 text-left">{item.label}</span>
                    {item.alert && <span className="w-1.5 h-1.5 rounded-full bg-status-yellow" />}
                  </button>
                )
              })}
            </div>
          ))}
        </nav>

        <div className="px-3 pb-4 border-t border-border pt-3 mt-auto">
          <button type="button" className="w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium text-muted-foreground hover:bg-muted hover:text-foreground transition-colors">
            <Settings className="w-[18px] h-[18px]" />
            Settings
          </button>
          <div className="flex items-center gap-3 px-3 py-3 mt-1">
            <div className="w-8 h-8 rounded-full bg-muted flex items-center justify-center">
              <span className="text-xs font-semibold text-muted-foreground">SC</span>
            </div>
            <div className="flex-1 min-w-0">
              <div className="text-sm font-medium text-foreground truncate">Sarah Chen</div>
              <div className="text-xs text-muted-foreground">Treasurer / CFO</div>
            </div>
            <button type="button" className="text-muted-foreground hover:text-foreground transition-colors">
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      </aside>
    </>
  )
}
