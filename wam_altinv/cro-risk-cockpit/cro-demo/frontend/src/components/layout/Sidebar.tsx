import { NavLink } from 'react-router-dom'
import {
  LayoutDashboard, BarChart2, TrendingUp, Briefcase, Receipt,
  FlaskConical, AlertTriangle, Newspaper, ShieldCheck,
  LineChart, Sliders, Building2, Droplets, Activity,
  FileText, Bug, Coins, ClipboardCheck,
} from 'lucide-react'
import { cn } from '@/lib/utils'
import AppLogo from '@/components/AppLogo'

const NAV_GROUPS = [
  {
    label: 'Analytics',
    items: [
      { path: '/',              label: 'Risk Overview',   icon: LayoutDashboard },
      { path: '/factor-risk',   label: 'Factor Risk',     icon: BarChart2 },
      { path: '/attribution',   label: 'Attribution',     icon: TrendingUp },
    ],
  },
  {
    label: 'Trading Book',
    items: [
      { path: '/positions',     label: 'Positions',       icon: Briefcase },
      { path: '/trades',        label: 'Trades & Orders', icon: Receipt },
      { path: '/stress-tests',  label: 'Scenarios',       icon: FlaskConical },
      { path: '/whatif',        label: 'What-If',         icon: Sliders },
    ],
  },
  {
    label: 'Banking Book',
    items: [
      { path: '/liquidity',     label: 'Liquidity',       icon: Droplets },
      { path: '/irrbb',         label: 'IRRBB',           icon: Activity },
      { path: '/regulatory',    label: 'Reg Liquidity',   icon: FileText },
    ],
  },
  {
    label: 'Operational',
    items: [
      { path: '/op-risk',       label: 'Op Risk',         icon: Bug },
    ],
  },
  {
    label: 'Capital',
    items: [
      { path: '/capital',       label: 'Capital Adequacy',icon: Coins },
      { path: '/ccar',          label: 'CCAR / ICAAP',    icon: ClipboardCheck },
    ],
  },
  {
    label: 'Compliance',
    items: [
      { path: '/limits',        label: 'Limit Monitor',   icon: ShieldCheck },
      { path: '/backtesting',   label: 'VaR Backtesting', icon: LineChart },
      { path: '/risk-alerts',   label: 'Alerts',          icon: AlertTriangle },
      { path: '/news',          label: 'Market Intel',    icon: Newspaper },
    ],
  },
  {
    label: 'Executive',
    items: [
      { path: '/cro',           label: 'CRO Cockpit',     icon: ShieldCheck },
      { path: '/cio',           label: 'IC Dashboard',    icon: Building2 },
    ],
  },
]

export default function Sidebar() {
  return (
    <aside className="fixed left-0 top-0 bottom-0 w-[220px] bg-sidebar-bg flex flex-col z-50 border-r border-sidebar-border">
      {/* Logo */}
      <NavLink to="/" className="px-4 py-4 border-b border-sidebar-border block hover:opacity-90 transition-opacity">
        <AppLogo size={34} />
      </NavLink>

      {/* Navigation */}
      <nav className="flex-1 py-4 px-3 space-y-5 overflow-y-auto">
        {NAV_GROUPS.map((group) => (
          <div key={group.label}>
            <p className="px-2 mb-1.5 text-[9px] font-bold uppercase tracking-[0.2em] text-sidebar-text/50">
              {group.label}
            </p>
            <div className="space-y-0.5">
              {group.items.map(({ path, label, icon: Icon }) => (
                <NavLink
                  key={path}
                  to={path}
                  end={path === '/'}
                  className={({ isActive }) =>
                    cn(
                      'flex items-center gap-2.5 px-2.5 py-2 rounded text-[12px] font-medium transition-colors relative',
                      isActive
                        ? 'bg-white/[0.06] text-white border-l-2 border-databricks-red pl-[8px]'
                        : 'text-sidebar-text hover:text-white hover:bg-sidebar-hover'
                    )
                  }
                >
                  <Icon className="w-[15px] h-[15px] flex-shrink-0" />
                  {label}
                </NavLink>
              ))}
            </div>
          </div>
        ))}
      </nav>

      {/* Footer */}
      <div className="px-4 py-3 border-t border-sidebar-border flex items-center gap-2">
        <svg width="14" height="14" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg" opacity="0.45">
          <path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5" stroke="#FF3621" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"/>
        </svg>
        <p className="text-[9px] uppercase tracking-widest text-sidebar-text/40">Databricks</p>
      </div>
    </aside>
  )
}
