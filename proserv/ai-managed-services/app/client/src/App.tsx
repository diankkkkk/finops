/**
 * Top-level router + layout.
 *
 * Each route maps to one "section" of the demo — see the folder names:
 *   home/       — the narrative landing page
 *   chat/       — the Assistant (conversations + streaming + thinking panel)
 *   operations/ — OLTP workflow (returns queue, lot cards, decision drawer)
 *   analytics/  — warehouse-backed charts
 *   dashboard/  — embedded AI/BI dashboard iframe
 *   platform/   — Databricks Data + AI pitch page
 *
 * Chrome (sidebar + header) lives in shell/.
 */
import { createBrowserRouter, RouterProvider, Outlet } from 'react-router';
import { SidebarInset, SidebarProvider } from '@databricks/appkit-ui/react';

import { AppSidebar } from '@/shell/AppSidebar';
import { AppHeader } from '@/shell/AppHeader';
import { ChatRedirect } from '@/chat/ChatRedirect';
import { ChatDock } from '@/chat/ChatDock';
import { FindingsView } from '@/findings/FindingsView';
import { ClientsView } from '@/clients/ClientsView';
import { ClientProfileView } from '@/clients/ClientProfileView';
import { BenchmarkingView } from '@/benchmarking/BenchmarkingView';
import { InvestigationsView } from '@/investigations/InvestigationsView';
import { InvestigationDetailView } from '@/investigations/InvestigationDetailView';
import { ExecBriefingView } from '@/vp/ExecBriefingView';
import { PracticesView } from '@/vp/PracticesView';
import { QbrNarrativeView } from '@/vp/QbrNarrativeView';
import { PlatformView } from '@/platform/PlatformView';
import { AdminView } from '@/admin/AdminView';
import { SessionProvider } from '@/lib/api';
import { PersonaProvider } from '@/lib/persona';
import { RouteError } from './RouteError';

function Layout() {
  // SessionProvider wraps everything so /api/me and /api/config are
  // fetched ONCE here and consumed via `useSession()` by AppHeader,
  // AppSidebar, ChatDock, ChatView, OperationsView, etc.
  // (Previously each component fetched independently — 8-10 redundant
  // requests on every page load.)
  return (
    <SessionProvider>
      <PersonaProvider>
      <SidebarProvider>
        <AppSidebar />
        <SidebarInset>
          <AppHeader />
          <div className="flex-1 min-h-0">
            <Outlet />
          </div>
        </SidebarInset>
        <ChatDock />
      </SidebarProvider>
      </PersonaProvider>
    </SessionProvider>
  );
}

// When this app runs inside the Demo Prompt Generator's preview proxy, a
// client-side shim publishes `window.__PREVIEW_BASENAME__` (e.g.
// "/preview/<project-id>"). Passing it as `basename` tells react-router to
// strip that prefix before matching routes. Outside the proxy it's undefined
// and the router behaves normally.
declare global {
  interface Window {
    __PREVIEW_BASENAME__?: string;
  }
}
const PREVIEW_BASENAME =
  typeof window !== 'undefined' ? window.__PREVIEW_BASENAME__ : undefined;

const router = createBrowserRouter(
  [
    {
      element: <Layout />,
      errorElement: <RouteError />,
      children: [
        { path: '/', element: <FindingsView /> },
        { path: '/investigations', element: <InvestigationsView /> },
        { path: '/investigations/:id', element: <InvestigationDetailView /> },
        { path: '/c/:id', element: <ChatRedirect /> },
        { path: '/findings', element: <FindingsView /> },
        { path: '/clients', element: <ClientsView /> },
        { path: '/clients/:name', element: <ClientProfileView /> },
        { path: '/benchmarking', element: <BenchmarkingView /> },
        { path: '/vp', element: <ExecBriefingView /> },
        { path: '/vp/practices', element: <PracticesView /> },
        { path: '/vp/qbr', element: <QbrNarrativeView /> },
        { path: '/platform', element: <PlatformView /> },
        { path: '/admin', element: <AdminView /> },
      ],
    },
  ],
  PREVIEW_BASENAME ? { basename: PREVIEW_BASENAME } : undefined,
);

export default function App() {
  return <RouterProvider router={router} />;
}
