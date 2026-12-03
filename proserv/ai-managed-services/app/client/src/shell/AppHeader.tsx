/**
 * Top bar — surfaces the Databricks context the app is running in.
 *
 * Template intent: this is where the viewer SEES the Databricks stack at
 * a glance. We show:
 *   - Current user + workspace (from `/api/me`)
 *   - The SQL warehouse the analytics plugin is pointed at
 *     (name + state) — reminds the viewer this is a live warehouse
 *   - Persona toggle, theme toggle, user menu
 *
 * Reset demo, trace links and "how it works" moved to the Admin page
 * (admin/AdminView.tsx, left nav).
 */
import { useNavigate } from 'react-router';
import {
  Avatar,
  AvatarFallback,
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
  Separator,
  SidebarTrigger,
} from '@databricks/appkit-ui/react';
import { AlertTriangle, Moon, Sun } from 'lucide-react';
import { useTheme } from '@/lib/theme';
import { useSession } from '@/lib/api';
import { usePersona } from '@/lib/persona';
import { fmtScan, useAppMode } from '@/lib/live';

export function AppHeader() {
  // me + config come from SessionProvider in App.tsx — fetched ONCE at the
  // root and shared by every consumer (header, sidebar, home, dock, etc.).
  const { me, meError, configError, retry: retryBoot } = useSession();
  const bootError = meError ?? configError;

  const { mode: themeMode, toggle: toggleTheme } = useTheme();
  const navigate = useNavigate();
  const { persona, setPersona } = usePersona();
  const modeInfo = useAppMode();

  function switchPersona(p: 'dm' | 'vp') {
    if (p === persona) return;
    setPersona(p);
    navigate(p === 'vp' ? '/vp' : '/');
  }

  const initials = (me?.userName ?? '?')
    .split(/[@.\s]/)
    .filter(Boolean)
    .slice(0, 2)
    .map((s) => s[0]?.toUpperCase() ?? '')
    .join('');

  return (
    <header className="flex h-14 shrink-0 items-center gap-2 border-b px-4">
      <SidebarTrigger className="-ml-1" />
      <Separator orientation="vertical" className="mr-2 h-4" />

      {/* Persona toggle — Delivery Manager (client grain) vs Delivery VP
          (portfolio grain). Flips the sidebar + landing page. */}
      <div className="inline-flex items-center rounded-full border border-border bg-card p-0.5 text-xs">
        <button
          onClick={() => switchPersona('dm')}
          className={`px-3 py-1 rounded-full leading-tight transition-colors ${
            persona === 'dm'
              ? 'bg-foreground text-background font-semibold'
              : 'text-muted-foreground hover:text-foreground'
          }`}
        >
          <div>Delivery Manager</div>
        </button>
        <button
          onClick={() => switchPersona('vp')}
          className={`px-3 py-1 rounded-full leading-tight transition-colors ${
            persona === 'vp'
              ? 'bg-foreground text-background font-semibold'
              : 'text-muted-foreground hover:text-foreground'
          }`}
        >
          <div>Delivery VP</div>
        </button>
      </div>


      <div className="flex-1" />
      {modeInfo?.mode === 'live' && (
        <span
          className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-700 dark:text-emerald-300 mr-2"
          title="Live mode — data advances one day per scan (Admin → Advance one day)"
        >
          <span className="size-1.5 rounded-full bg-emerald-500 animate-pulse" />
          Live · scan of {fmtScan(modeInfo.scanTs)}
        </span>
      )}
      {bootError && (
        <button
          type="button"
          onClick={retryBoot}
          className="inline-flex items-center gap-1.5 rounded-full border border-destructive/40 bg-destructive/10 px-3 py-1 text-xs text-destructive hover:bg-destructive/15 transition-colors"
          title={`Backend error: ${bootError}\nClick to retry /api/me + /api/config.`}
        >
          <AlertTriangle className="size-3.5" />
          Backend error — click to retry
        </button>
      )}
      <button
        type="button"
        onClick={toggleTheme}
        className="inline-flex items-center gap-1.5 rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground hover:text-foreground hover:border-foreground/30 transition-colors"
        title={themeMode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
        aria-label={themeMode === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'}
      >
        {themeMode === 'dark' ? <Sun className="size-3.5" /> : <Moon className="size-3.5" />}
        <span className="hidden lg:inline">{themeMode === 'dark' ? 'Light' : 'Dark'}</span>
      </button>
      <DropdownMenu>
        <DropdownMenuTrigger asChild>
          <button
            className="flex items-center gap-2 rounded-full hover:bg-muted px-2 py-1 transition-colors"
            aria-label="User menu"
          >
            <Avatar className="h-8 w-8">
              <AvatarFallback>{initials || '?'}</AvatarFallback>
            </Avatar>
            <span className="text-sm font-medium hidden sm:inline">
              {me?.userName ?? '…'}
            </span>
          </button>
        </DropdownMenuTrigger>
        <DropdownMenuContent align="end" className="w-64">
          <DropdownMenuLabel>
            <div className="font-medium">{me?.userName ?? '—'}</div>
            {me?.userEmail && (
              <div className="text-xs text-muted-foreground font-normal">
                {me.userEmail}
              </div>
            )}
          </DropdownMenuLabel>
          <DropdownMenuSeparator />
          <DropdownMenuItem disabled className="text-xs">
            {me?.isUserContext ? 'OBO (user) auth' : 'Service principal auth'}
          </DropdownMenuItem>
          {me?.workspaceUrl && (
            <DropdownMenuItem asChild>
              <a href={me.workspaceUrl} target="_blank" rel="noopener noreferrer">
                Open workspace ↗
              </a>
            </DropdownMenuItem>
          )}
        </DropdownMenuContent>
      </DropdownMenu>
    </header>
  );
}
