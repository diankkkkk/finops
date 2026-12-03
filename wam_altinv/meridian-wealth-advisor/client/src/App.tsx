import { useEffect, useRef, useState, type ReactNode } from 'react';
import { createBrowserRouter, RouterProvider, NavLink, Outlet, Navigate, useLocation, useNavigate } from 'react-router';
import { PanelLeftClose, PanelLeftOpen, Settings, Layers } from 'lucide-react';
import { GovernedAgenticIcon } from './components/AgenticIcon';
import { ClauseIntelligencePage } from './pages/documents/ClauseIntelligencePage';
import { AgentsPage } from './pages/agents/AgentsPage';
import { GeniePage } from './pages/genie/GeniePage';
import { SettingsPage } from './pages/settings/SettingsPage';
import { TechStackPage } from './pages/tech-stack/TechStackPage';
import { OpportunityDetailPage } from './pages/opportunities/OpportunityDetailPage';
import { TalkingPointsPage } from './pages/opportunities/TalkingPointsPage';
import { HomePage } from './pages/home/HomePage';
import { TrustEstatePage } from './pages/trust-estate/TrustEstatePage';
import { ManagedAssetsPage } from './pages/managed-assets/ManagedAssetsPage';
import { LeadershipDashboardPage } from './pages/leadership/LeadershipDashboardPage';
import { LeadershipDetailPage } from './pages/leadership/LeadershipDetailPage';
import { InsightsPage } from './pages/insights/InsightsPage';
import { ActivitiesPage } from './pages/activities/ActivitiesPage';
import { ReportsPage } from './pages/reports/ReportsPage';
import { ReportDetailPage } from './pages/reports/ReportDetailPage';
import { AdvisorProvider, useAdvisor } from './contexts/AdvisorContext';
import { HouseholdProvider } from './contexts/HouseholdContext';
import { PortfolioAssistant } from './components/PortfolioAssistant';
import { TopBar } from './components/TopBar';
import { BrandMark } from './components/BrandLogo';
import { FIRM_NAME_UPPER, APP_NAME, RAI_FRAMEWORK } from './config/branding';
import { navForRole, isPathAllowed } from './roles';

function Sidebar({ pinned, onTogglePinned }: { pinned: boolean; onTogglePinned: () => void }) {
  const { advisor } = useAdvisor();
  const navItems = navForRole(advisor.role);
  // When pinned the rail is locked open at 280px; otherwise it sits at 75px and
  // expands to 280px on hover. Pinning forces the `group-hover` reveal styles on
  // via the `is-pinned` class so labels/wordmark stay visible without a hover.
  return (
    <aside
      className={`group ${
        pinned ? 'is-pinned w-[280px]' : 'w-[75px] hover:w-[280px]'
      } fixed top-0 left-0 z-40 h-screen bg-sidebar text-sidebar-foreground border-r border-sidebar-border flex flex-col overflow-hidden transition-[width] duration-300 ease-in-out`}
    >
      {/* Logo header — summit mark stays fixed in the 75px rail (aligned with the
          nav icons below); the wordmark fades in to its right as the nav expands. */}
      <div className="h-[75px] flex-shrink-0 overflow-hidden border-b border-sidebar-border flex items-center">
        {/* Summit mark — always centered in the 75px rail, never shifts */}
        <div className="w-[75px] flex-shrink-0 flex items-center justify-center">
          <BrandMark className="w-7 h-8 text-[color:var(--logo-brand)]" />
        </div>
        {/* Wordmark — fades in as the nav expands */}
        <div className="whitespace-nowrap leading-none opacity-0 group-hover:opacity-100 group-[.is-pinned]:opacity-100 transition-opacity duration-300 ease-in-out">
          <div className="text-[color:var(--logo-brand)] font-semibold text-[15px] tracking-[0.10em] leading-none">
            {FIRM_NAME_UPPER}
          </div>
          <div className="text-sidebar-foreground/60 text-[10px] tracking-[0.18em] uppercase mt-[5px]">
            {APP_NAME}
          </div>
        </div>
      </div>

      {/* Nav */}
      <nav className="flex-1 pt-5 space-y-1">
        {navItems.map(({ to, end, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              `relative flex items-center h-14 text-sm transition-colors ${
                isActive
                  ? 'text-sidebar-foreground bg-sidebar-accent'
                  : 'text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-accent/60'
              }`
            }
          >
            {({ isActive }) => (
              <>
                {isActive && <span className="absolute left-0 top-0 bottom-0 w-[2px] bg-sidebar-primary" />}
                <span className="w-[75px] flex-shrink-0 flex items-center justify-center">
                  <Icon className="w-6 h-6" strokeWidth={1.5} />
                </span>
                <span className="whitespace-nowrap opacity-0 group-hover:opacity-100 group-[.is-pinned]:opacity-100 transition-opacity duration-300 ease-in-out">
                  {label}
                </span>
              </>
            )}
          </NavLink>
        ))}
      </nav>

      {/* Footer controls — pin-open and theme toggles. Each row uses the same
          75px icon rail as the nav so the icons stay put while the label fades
          in on hover / when pinned. */}
      <div className="flex-shrink-0 border-t border-sidebar-border py-2">
        {/* Responsible-AI governance banner — icon always visible in the 75px rail,
            wrapped text reveals when the rail expands / is pinned. */}
        <div className="mx-2 mb-2 rounded-lg border border-sidebar-border bg-sidebar-accent/40">
          <div className="flex items-start gap-0">
            <span className="w-[59px] flex-shrink-0 flex items-center justify-center py-2.5">
              <GovernedAgenticIcon size={22} className="text-[color:var(--logo-brand)]" />
            </span>
            <span className="py-2.5 pr-2 text-[11px] leading-snug text-sidebar-foreground/70 whitespace-normal opacity-0 group-hover:opacity-100 group-[.is-pinned]:opacity-100 transition-opacity duration-300 ease-in-out">
              Governed by {RAI_FRAMEWORK}
            </span>
          </div>
        </div>
        <SidebarToggle
          icon={pinned ? PanelLeftClose : PanelLeftOpen}
          label={pinned ? 'Unpin menu' : 'Keep menu open'}
          onClick={onTogglePinned}
        />
        <TechStackRow />
        <SettingsRow />
      </div>
    </aside>
  );
}

/** A footer control styled to match the nav rows: fixed 75px icon rail, label
 *  that reveals on hover or when the rail is pinned open. */
function SidebarToggle({
  icon: Icon,
  label,
  onClick,
}: {
  icon: typeof PanelLeftOpen;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      title={label}
      className="w-full relative flex items-center h-12 text-sm text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-accent/60 transition-colors"
    >
      <span className="w-[75px] flex-shrink-0 flex items-center justify-center">
        <Icon className="w-5 h-5" strokeWidth={1.5} />
      </span>
      <span className="whitespace-nowrap opacity-0 group-hover:opacity-100 group-[.is-pinned]:opacity-100 transition-opacity duration-300 ease-in-out">
        {label}
      </span>
    </button>
  );
}

/** Tech Stack ("Behind the demo") entry in the sidebar footer. Opens the in-app
 *  page whose tiles deep-link out to the underlying Databricks assets (Genie
 *  space, Lakeflow jobs, Agent Bricks, MLflow traces, Unity Catalog lineage) so a
 *  viewer can click through to what powers the demo. Styled to match the footer
 *  icon rail, with the active accent when on /tech-stack. */
function TechStackRow() {
  return (
    <NavLink
      to="/tech-stack"
      title="Tech Stack"
      className={({ isActive }) =>
        `w-full relative flex items-center h-12 text-sm transition-colors ${
          isActive
            ? 'text-sidebar-foreground bg-sidebar-accent'
            : 'text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-accent/60'
        }`
      }
    >
      {({ isActive }) => (
        <>
          {isActive && <span className="absolute left-0 top-0 bottom-0 w-[2px] bg-sidebar-primary" />}
          <span className="w-[75px] flex-shrink-0 flex items-center justify-center">
            <Layers className="w-5 h-5" strokeWidth={1.5} />
          </span>
          <span className="whitespace-nowrap opacity-0 group-hover:opacity-100 group-[.is-pinned]:opacity-100 transition-opacity duration-300 ease-in-out">
            Tech Stack
          </span>
        </>
      )}
    </NavLink>
  );
}

/** Settings entry in the sidebar footer (replaces the standalone theme toggle;
 *  the theme control now lives on the Settings page). Styled to match the footer
 *  icon rail, with the active accent when on /settings. */
function SettingsRow() {
  return (
    <NavLink
      to="/settings"
      title="Settings"
      className={({ isActive }) =>
        `w-full relative flex items-center h-12 text-sm transition-colors ${
          isActive
            ? 'text-sidebar-foreground bg-sidebar-accent'
            : 'text-sidebar-foreground/70 hover:text-sidebar-foreground hover:bg-sidebar-accent/60'
        }`
      }
    >
      {({ isActive }) => (
        <>
          {isActive && <span className="absolute left-0 top-0 bottom-0 w-[2px] bg-sidebar-primary" />}
          <span className="w-[75px] flex-shrink-0 flex items-center justify-center">
            <Settings className="w-5 h-5" strokeWidth={1.5} />
          </span>
          <span className="whitespace-nowrap opacity-0 group-hover:opacity-100 group-[.is-pinned]:opacity-100 transition-opacity duration-300 ease-in-out">
            Settings
          </span>
        </>
      )}
    </NavLink>
  );
}

/** Redirect to Home when the selected persona's role may not see the current
 *  route (typed URL or in-app link to a hidden screen). Waits for the advisor
 *  list to load so we don't bounce off a route before the real role is known.
 *
 *  Leader drop-in: the Head of Wealth's default landing is the Leadership
 *  Dashboard, but they may freely browse every screen (incl. Home, to drill a
 *  single family). So instead of an unconditional `/`→`/leadership` bounce
 *  (which would trap them off Home), we redirect to /leadership only on the
 *  transition INTO the leader persona — the moment the profile switches to
 *  ADV004 — after which Home and every other screen stay navigable. */
function RouteGuard({ children }: { children: ReactNode }) {
  const { advisor, loading } = useAdvisor();
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const prevAdvisorId = useRef<string | null>(null);

  // Drop a persona onto its landing screen when the selected advisor changes.
  // Only the leader has a non-Home landing today (the Leadership Dashboard).
  useEffect(() => {
    if (loading) return;
    const changed = prevAdvisorId.current !== null && prevAdvisorId.current !== advisor.advisorId;
    prevAdvisorId.current = advisor.advisorId;
    if (changed && advisor.role === 'leader') {
      navigate('/leadership', { replace: true });
    }
  }, [advisor.advisorId, advisor.role, loading, navigate]);

  if (!loading && !isPathAllowed(advisor.role, pathname)) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

const NAV_PINNED_KEY = 'wa-nav-pinned';

function Layout() {
  const [pinned, setPinned] = useState(() => {
    if (typeof window === 'undefined') return false;
    return window.localStorage.getItem(NAV_PINNED_KEY) === '1';
  });
  useEffect(() => {
    window.localStorage.setItem(NAV_PINNED_KEY, pinned ? '1' : '0');
  }, [pinned]);

  return (
    <div className="min-h-screen bg-background">
      <Sidebar pinned={pinned} onTogglePinned={() => setPinned((p) => !p)} />
      {/* Content margin tracks the pinned rail width so the layout reflows when
          the menu is locked open (hover expansion overlays and does not reflow). */}
      <main
        className={`${pinned ? 'ml-[280px]' : 'ml-[75px]'} h-screen overflow-auto transition-[margin] duration-300 ease-in-out`}
      >
        <TopBar />
        <div className="mx-auto max-w-[1400px] px-10 py-6">
          <RouteGuard>
            <Outlet />
          </RouteGuard>
        </div>
      </main>
      <PortfolioAssistant />
    </div>
  );
}

const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/insights', element: <InsightsPage /> },
      { path: '/opportunities', element: <OpportunityDetailPage /> },
      { path: '/opportunities/talking-points', element: <TalkingPointsPage /> },
      // Relationships was merged into Home — keep the path as a redirect so any
      // stale bookmark or in-app link lands on the merged single pane.
      { path: '/relationships', element: <Navigate to="/" replace /> },
      { path: '/trust-estate', element: <TrustEstatePage /> },
      // Drill-in only (no left-nav item): reached from the Home "Total Managed
      // Assets" KPI and the Trust & Estate "Complex Assets Overview" card.
      { path: '/managed-assets', element: <ManagedAssetsPage /> },
      { path: '/documents', element: <ClauseIntelligencePage /> },
      { path: '/activities', element: <ActivitiesPage /> },
      { path: '/agents', element: <AgentsPage /> },
      { path: '/reports', element: <ReportsPage /> },
      { path: '/reports/:reportId', element: <ReportDetailPage /> },
      { path: '/leadership', element: <LeadershipDashboardPage /> },
      { path: '/leadership/:metric', element: <LeadershipDetailPage /> },
      { path: '/settings', element: <SettingsPage /> },
      { path: '/tech-stack', element: <TechStackPage /> },
      { path: '/genie', element: <GeniePage /> },
    ],
  },
]);

export default function App() {
  return (
    <AdvisorProvider>
      <HouseholdProvider>
        <RouterProvider router={router} />
      </HouseholdProvider>
    </AdvisorProvider>
  );
}
