import { NavLink } from 'react-router';
import { Home, Activity, ChevronLeft, ChevronRight } from 'lucide-react';
import { cn } from '@databricks/appkit-ui/react';
import { SCREENS } from '../data/screens';

export function Sidebar({ collapsed, onToggle }: { collapsed: boolean; onToggle: () => void }) {
  return (
    <aside
      className={cn(
        'fixed inset-y-0 left-0 z-40 flex flex-col border-r border-border bg-card transition-[width] duration-300',
        collapsed ? 'w-[68px]' : 'w-[260px]',
      )}
    >
      {/* Brand block */}
      <div className="flex h-16 flex-shrink-0 items-center gap-3 border-b border-border px-4">
        <div className="flex h-9 w-9 flex-shrink-0 items-center justify-center rounded-lg bg-foreground text-background">
          <Activity className="h-5 w-5" strokeWidth={2.2} />
        </div>
        {!collapsed && (
          <div className="min-w-0 leading-tight">
            <p className="truncate text-sm font-semibold text-foreground">FI Research</p>
            <p className="truncate text-xs text-muted-foreground">Intelligence Platform</p>
          </div>
        )}
      </div>

      {/* Nav */}
      <nav className="flex-1 overflow-y-auto px-3 py-4">
        <NavItem to="/" end icon={<Home className="h-[18px] w-[18px]" />} label="Home" collapsed={collapsed} />

        {!collapsed && (
          <p className="px-3 pb-1 pt-5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
            Use Cases
          </p>
        )}
        {collapsed && <div className="my-4 border-t border-border" />}

        <div className="space-y-0.5">
          {SCREENS.map((s) => {
            const Icon = s.icon;
            return (
              <NavItem
                key={s.id}
                to={s.route}
                icon={<Icon className="h-[18px] w-[18px]" />}
                label={s.nav}
                collapsed={collapsed}
                live={s.status === 'live'}
              />
            );
          })}
        </div>
      </nav>

      {/* Collapse toggle */}
      <div className="border-t border-border p-2">
        <button
          type="button"
          onClick={onToggle}
          aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
          className="flex w-full items-center justify-center gap-2 rounded-md py-2 text-xs text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
        >
          {collapsed ? <ChevronRight className="h-4 w-4" /> : <><ChevronLeft className="h-4 w-4" /> Collapse</>}
        </button>
      </div>
    </aside>
  );
}

function NavItem({
  to,
  end,
  icon,
  label,
  collapsed,
  live,
}: {
  to: string;
  end?: boolean;
  icon: React.ReactNode;
  label: string;
  collapsed: boolean;
  live?: boolean;
}) {
  return (
    <NavLink
      to={to}
      end={end}
      title={collapsed ? label : undefined}
      className={({ isActive }) =>
        cn(
          'group relative flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors',
          isActive
            ? 'bg-primary/10 font-medium text-primary'
            : 'text-muted-foreground hover:bg-muted hover:text-foreground',
          collapsed && 'justify-center px-0',
        )
      }
    >
      <span className="flex-shrink-0">{icon}</span>
      {!collapsed && <span className="flex-1 truncate">{label}</span>}
      {live !== undefined && (
        <span
          className={cn(
            'flex-shrink-0 rounded-full',
            collapsed ? 'absolute right-2 top-2 h-1.5 w-1.5' : 'h-2 w-2',
            live ? 'bg-emerald-500' : 'bg-zinc-300 dark:bg-zinc-600',
          )}
          title={live ? 'Live' : 'Coming soon'}
        />
      )}
    </NavLink>
  );
}
