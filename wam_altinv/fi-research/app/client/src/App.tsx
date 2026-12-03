import { useEffect, useState } from 'react';
import { createBrowserRouter, RouterProvider, Outlet, useNavigate } from 'react-router';
import { cn } from '@databricks/appkit-ui/react';
import { Sidebar } from './components/Sidebar';
import { TopBar } from './components/TopBar';
import { HomePage } from './pages/home/HomePage';
import { HyperscalePage } from './pages/hyperscale/HyperscalePage';
import { ScreenPlaceholder } from './pages/ScreenPlaceholder';
import { AltSignalEnginePage } from './pages/altsig/AltSignalEnginePage';
import { ResearchAcceleratorPage } from './pages/research/ResearchAcceleratorPage';
import { StrategySentinelPage } from './pages/sentinel/StrategySentinelPage';
import { PortfolioConstructionPage } from './pages/construction/PortfolioConstructionPage';
import { ChartsDemo } from './pages/dev/ChartsDemo';
import { SCREENS } from './data/screens';

// Screens with a real page built (others fall back to ScreenPlaceholder).
const SCREEN_PAGES: Record<string, React.ReactNode> = {
  research: <ResearchAcceleratorPage />,
  sentinel: <StrategySentinelPage />,
  altsig: <AltSignalEnginePage />,
  construction: <PortfolioConstructionPage />,
};

// Easter egg: from anywhere in the main app, the presenter taps the backtick (`)
// key to jump back to the full-screen Hyperscale slide. Ignored while typing in
// an input / textarea / contenteditable so it never fires mid-Genie-prompt.
function useHyperscaleHotkey() {
  const navigate = useNavigate();
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.code !== 'Backquote' || e.metaKey || e.ctrlKey || e.altKey) return;
      const el = document.activeElement as HTMLElement | null;
      const typing =
        !!el &&
        (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.isContentEditable);
      if (typing) return;
      e.preventDefault();
      navigate('/hyperscale');
    }
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [navigate]);
}

function Layout() {
  const [collapsed, setCollapsed] = useState(false);
  useHyperscaleHotkey();
  return (
    <div className="min-h-screen bg-background">
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((c) => !c)} />
      <div
        className={cn(
          'flex min-h-screen flex-col transition-[margin] duration-300',
          collapsed ? 'ml-[68px]' : 'ml-[260px]',
        )}
      >
        <TopBar />
        <main className="flex-1">
          <Outlet />
        </main>
      </div>
    </div>
  );
}

const router = createBrowserRouter([
  // Full-screen presentation slide — no sidebar/topbar chrome.
  { path: '/hyperscale', element: <HyperscalePage /> },
  {
    element: <Layout />,
    children: [
      { path: '/', element: <HomePage /> },
      { path: '/dev/charts', element: <ChartsDemo /> }, // dev-only, not in nav
      ...SCREENS.map((s) => ({
        path: s.route,
        element: SCREEN_PAGES[s.id] ?? <ScreenPlaceholder screen={s} />,
      })),
    ],
  },
]);

export default function App() {
  return <RouterProvider router={router} />;
}
