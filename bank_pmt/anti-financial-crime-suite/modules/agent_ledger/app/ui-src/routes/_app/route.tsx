import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Outlet, Link, useLocation } from "@tanstack/react-router";
import { createFileRoute } from "@tanstack/react-router";
import { useCurrentUserSuspense } from "@/lib/api";
import { Avatar, AvatarFallback } from "@/components/ui/avatar";
import { Skeleton } from "@/components/ui/skeleton";
import { Button } from "@/components/ui/button";
import selector from "@/lib/selector";
import { GeniePanelProvider, useGeniePanel } from "@/lib/genie-panel-context";
import { GenieChatPanel } from "@/components/genie-chat-panel";
import { Sparkles, X, Search, FolderOpen, Settings, ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/_app")({
  component: () => (
    <GeniePanelProvider>
      <AppLayout />
    </GeniePanelProvider>
  ),
});

const NAV_ITEMS = [
  { to: "/genie", label: "Investigate with Genie", icon: Search },
  { to: "/case-types", label: "Cases", icon: FolderOpen },
  { to: "/use-cases", label: "Settings", icon: Settings },
] as const;

function DatabricksMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" className={className} aria-hidden>
      <path
        d="M0 16.36 12 23l12-6.64v-2.83L12 20.27 0 13.5v2.86Zm0-5.05L12 17.95l12-6.64V8.45L12 15.22 0 8.45v2.86Zm0-5.05L12 12.9l12-6.64V3.4L12 10.18 0 3.4v2.86Z"
        fill="#FF3621"
      />
    </svg>
  );
}

function SidebarBrand({ collapsed }: { collapsed: boolean }) {
  return (
    <div className="flex items-center gap-2.5 px-2 py-1">
      <Link to="/case-types" className="flex items-center gap-2.5 no-underline">
        <DatabricksMark className="h-[22px] w-[22px] shrink-0" />
        {!collapsed && (
          <span style={{ fontFamily: "var(--font-serif)" }} className="flex flex-col tracking-tight leading-[1.15]">
            <span className="text-[16px] font-medium text-[var(--fg-emph)]">Databricks</span>
            <span className="text-[14.5px] italic text-foreground">Agent Ledger</span>
          </span>
        )}
      </Link>
    </div>
  );
}

function SidebarFooter({ collapsed }: { collapsed: boolean }) {
  const { data: user } = useCurrentUserSuspense(selector());
  const initials = useMemo(() => {
    const name = user.display_name ?? user.user_name ?? "";
    const parts = name.split(" ");
    const first = parts[0]?.[0] ?? "";
    const last = parts.length > 1 ? parts[parts.length - 1]?.[0] ?? "" : "";
    return `${first}${last}`.toUpperCase() || "U";
  }, [user.display_name, user.user_name]);

  return (
    <div className={cn("mt-auto pt-3 border-t flex items-center gap-2.5", collapsed ? "justify-center px-0" : "px-2")}>
      <Avatar className="h-[26px] w-[26px] rounded-md shrink-0">
        <AvatarFallback className="rounded-md bg-[var(--navy-800)] text-white text-[10.5px] font-medium tracking-wide">
          {initials}
        </AvatarFallback>
      </Avatar>
      {!collapsed && (
        <div className="text-[12px] leading-tight min-w-0">
          <div className="font-medium truncate">{user.display_name}</div>
          <div className="text-[11px] text-muted-foreground truncate">{user.user_name}</div>
        </div>
      )}
    </div>
  );
}

function SidebarFooterSkeleton({ collapsed }: { collapsed: boolean }) {
  return (
    <div className={cn("mt-auto pt-3 border-t flex items-center gap-2.5", collapsed ? "justify-center px-0" : "px-2")}>
      <Skeleton className="h-[26px] w-[26px] rounded-md" />
      {!collapsed && (
        <div className="space-y-1.5 min-w-0">
          <Skeleton className="h-3 w-20" />
          <Skeleton className="h-2.5 w-16" />
        </div>
      )}
    </div>
  );
}

const PANEL_MIN = 320;
const PANEL_MAX = 720;
const PANEL_DEFAULT = 440;

function AppLayout() {
  const { open, setOpen, applicationId, referenceNumber } = useGeniePanel();
  const location = useLocation();
  const isGeniePage = location.pathname === "/genie";

  const [collapsed, setCollapsed] = useState(() => {
    try { return localStorage.getItem("al-sidebar-collapsed") === "1"; } catch { return false; }
  });
  const toggleSidebar = useCallback(() => {
    setCollapsed((c) => {
      const next = !c;
      try { localStorage.setItem("al-sidebar-collapsed", next ? "1" : "0"); } catch { /* ignore */ }
      return next;
    });
  }, []);

  const [panelWidth, setPanelWidth] = useState(PANEL_DEFAULT);
  const dragging = useRef(false);
  const startX = useRef(0);
  const startW = useRef(PANEL_DEFAULT);

  const onPointerDown = useCallback((e: React.PointerEvent) => {
    e.preventDefault();
    dragging.current = true;
    startX.current = e.clientX;
    startW.current = panelWidth;
    (e.target as HTMLElement).setPointerCapture(e.pointerId);
  }, [panelWidth]);

  const onPointerMove = useCallback((e: React.PointerEvent) => {
    if (!dragging.current) return;
    const delta = startX.current - e.clientX;
    setPanelWidth(Math.min(PANEL_MAX, Math.max(PANEL_MIN, startW.current + delta)));
  }, []);

  const onPointerUp = useCallback(() => {
    dragging.current = false;
  }, []);

  useEffect(() => {
    if (!open) return;
    const prevent = (e: Event) => { if (dragging.current) e.preventDefault(); };
    document.addEventListener("selectstart", prevent);
    return () => document.removeEventListener("selectstart", prevent);
  }, [open]);

  return (
    <div className="flex h-screen bg-background">
      {/* ---- Left sidebar ---- */}
      <aside
        className={cn(
          "relative shrink-0 flex flex-col border-r py-5 transition-[width,padding] duration-200",
          collapsed ? "w-[64px] px-2" : "w-[240px] px-3.5",
        )}
      >
        <button
          type="button"
          onClick={toggleSidebar}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="absolute top-1/2 -right-[11px] -translate-y-1/2 z-10 grid h-[22px] w-[22px] place-items-center rounded-full border bg-background text-muted-foreground shadow-sm hover:text-foreground"
        >
          {collapsed ? <ChevronRight className="h-3.5 w-3.5" /> : <ChevronLeft className="h-3.5 w-3.5" />}
        </button>

        <SidebarBrand collapsed={collapsed} />

        <nav className="mt-6 flex flex-col gap-0.5">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <Link
              key={to}
              to={to}
              title={collapsed ? label : undefined}
              className={cn(
                "flex items-center gap-2.5 rounded-md text-[13.5px] no-underline",
                "border-l-2 border-transparent text-muted-foreground transition-colors",
                "hover:bg-[var(--bg-subtle)] hover:text-foreground",
                "[&.active]:bg-[var(--bg-subtle)] [&.active]:text-[var(--fg-emph)]",
                "[&.active]:font-medium [&.active]:border-[var(--lava-600)]",
                "[&.active>svg]:text-[var(--lava-600)]",
                collapsed ? "justify-center p-2" : "px-2.5 py-2",
              )}
            >
              <Icon className="h-[15px] w-[15px] text-muted-foreground shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </Link>
          ))}
        </nav>

        <Suspense fallback={<SidebarFooterSkeleton collapsed={collapsed} />}>
          <SidebarFooter collapsed={collapsed} />
        </Suspense>
      </aside>

      {/* ---- Main + Genie panel ---- */}
      <div className="flex flex-1 min-h-0 min-w-0">
        <main className="flex-1 min-w-0 overflow-auto">
          <div className="flex flex-col gap-4 px-12 py-8 max-w-[1280px] mx-auto min-h-full">
            <Outlet />
          </div>
        </main>

        {open && (
          <aside
            className="relative flex-shrink-0 border-l bg-background flex flex-col min-h-0"
            style={{ width: panelWidth }}
            aria-label="Ask Genie"
          >
            <div
              onPointerDown={onPointerDown}
              onPointerMove={onPointerMove}
              onPointerUp={onPointerUp}
              className="absolute left-0 top-0 h-full w-1.5 cursor-col-resize z-10 group"
            >
              <div className="h-full w-px mx-auto bg-transparent group-hover:bg-primary/30 transition-colors" />
            </div>

            <div className="flex-shrink-0 border-b px-5 py-4 flex items-start justify-between gap-2">
              <div>
                <div className="eyebrow mb-1.5">ASK GENIE</div>
                <h2 className="h-large">
                  Ask the ledger <em>anything.</em>
                </h2>
              </div>
              <Button
                variant="ghost"
                size="icon"
                className="shrink-0 rounded-full"
                onClick={() => setOpen(false)}
                aria-label="Close Genie panel"
              >
                <X className="h-4 w-4" />
              </Button>
            </div>
            <div className="flex-1 min-h-0 overflow-hidden">
              <GenieChatPanel
                applicationId={applicationId ?? undefined}
                referenceNumber={referenceNumber ?? undefined}
                embedded
              />
            </div>
          </aside>
        )}
      </div>

      {/* Floating Ask-Genie launcher */}
      {!open && !isGeniePage && (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className={cn(
            "fixed bottom-6 right-6 z-40 flex items-center gap-2",
            "rounded-md bg-[var(--navy-800)] px-4 py-2.5 text-sm font-medium text-white",
            "shadow-lg ring-1 ring-black/5 transition-colors hover:bg-[var(--navy-900)]",
            "focus:outline-none focus:ring-2 focus:ring-[var(--lava-600)] focus:ring-offset-2",
          )}
          aria-label="Ask Genie"
        >
          <Sparkles className="h-4 w-4 text-[var(--lava-300)]" />
          Ask Genie
        </button>
      )}
    </div>
  );
}
