"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { cn } from "@/lib/utils";
import { MODULES, activeModuleFor, getModule } from "@/lib/nav-config";

const STORAGE_KEY = "helix.drawer.collapsed";

export function HelixLeftNav() {
  const pathname = usePathname();
  const activeId = activeModuleFor(pathname);
  const activeModule = getModule(activeId);
  const hasDrawer = Boolean(activeModule?.drawer);

  // Drawer collapse state — persisted in localStorage so navigation between
  // modules keeps the user's preference.
  const [collapsed, setCollapsed] = useState(false);
  const [hydrated, setHydrated] = useState(false);

  useEffect(() => {
    try {
      const stored = localStorage.getItem(STORAGE_KEY);
      if (stored === "1") setCollapsed(true);
    } catch {
      /* ignore — localStorage may be unavailable */
    }
    setHydrated(true);
  }, []);

  // Auto-expand the drawer whenever the active module changes — clicking a
  // sample query's "Open in Workbench" or any cross-module link should reveal
  // the new module's drawer rather than respecting the prior collapse state.
  const prevActiveIdRef = useRef<string | null>(null);
  useEffect(() => {
    if (!hydrated) return;
    if (prevActiveIdRef.current !== null && prevActiveIdRef.current !== activeId) {
      if (collapsed) setAndPersist(false);
    }
    prevActiveIdRef.current = activeId;
  }, [activeId, hydrated, collapsed]);

  const setAndPersist = (next: boolean) => {
    setCollapsed(next);
    try {
      localStorage.setItem(STORAGE_KEY, next ? "1" : "0");
    } catch {
      /* ignore */
    }
  };

  // Hide drawer pre-hydration (collapsed default for SSR) to avoid a flash.
  const drawerVisible = hydrated && hasDrawer && !collapsed;

  return (
    // Desktop only — below `md` the MobileNav drawer (in the topbar) takes over.
    <nav className="hidden md:flex shrink-0 h-full">
      {/* Icon rail */}
      <div className="w-[88px] bg-white border-r border-slate-200 flex flex-col">
        {MODULES.map((m) => {
          const isActive = m.id === activeId;
          const Icon = m.icon;
          return (
            <Link
              key={m.id}
              href={m.href}
              onClick={(e) => {
                // When collapsed, clicking the icon rail item should ONLY
                // expand the drawer — not also navigate to that module's
                // landing page (which throws the user off the current page).
                // Once expanded, clicks behave normally and navigate.
                if (collapsed) {
                  e.preventDefault();
                  setAndPersist(false);
                }
              }}
              className={cn(
                "group relative h-[76px] flex flex-col items-center justify-center gap-1.5 transition-colors",
                isActive ? "bg-[color:var(--accent)]" : "hover:bg-slate-50"
              )}
            >
              {isActive && (
                <span
                  className="absolute left-0 top-2 bottom-2 w-[3px] rounded-r"
                  style={{ background: "var(--brand-topbar)" }}
                  aria-hidden
                />
              )}
              <Icon
                className={cn(
                  "h-5 w-5",
                  isActive ? "text-[color:var(--brand-topbar)]" : "text-slate-600"
                )}
              />
              <span
                className={cn(
                  "text-[11px] font-medium",
                  isActive ? "text-[color:var(--brand-topbar)]" : "text-slate-600"
                )}
              >
                {m.label}
              </span>
            </Link>
          );
        })}

        {/* Spacer pushes the expand button to the bottom */}
        <div className="flex-1" />

        {/* Expand button — visible when drawer exists but is collapsed */}
        {hydrated && hasDrawer && collapsed && (
          <button
            type="button"
            onClick={() => setAndPersist(false)}
            aria-label="Expand sidebar"
            className="h-10 mx-3 mb-3 inline-flex items-center justify-center rounded border border-slate-200 text-slate-500 hover:bg-slate-50 hover:text-slate-700"
          >
            <ChevronRight className="h-4 w-4" />
          </button>
        )}
      </div>

      {/* Drawer — renders the active module's sections */}
      {drawerVisible && activeModule?.drawer && (
        <div className="w-[228px] bg-slate-50 border-r border-slate-200 h-full overflow-y-auto">
          <div className="px-3 pt-3 pb-2 flex items-center justify-between">
            <span className="text-sm font-semibold text-slate-800">
              {activeModule.label}
            </span>
            <button
              type="button"
              onClick={() => setAndPersist(true)}
              aria-label="Collapse sidebar"
              className="h-6 w-6 inline-flex items-center justify-center rounded hover:bg-slate-200 text-slate-500"
            >
              <ChevronLeft className="h-4 w-4" />
            </button>
          </div>

          {activeModule.drawer.map((section, sectionIdx) => (
            <div
              key={section.label}
              className={cn("px-2", sectionIdx === 0 ? "mt-1" : "mt-5")}
            >
              <div className="px-3 pb-1 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-slate-500">
                {section.label}
              </div>
              {section.items.map((item, i) => {
                // Normalize trailing slash + query string before matching:
                //   next.config has `trailingSlash: true`, so `pathname` is
                //   always slash-suffixed (e.g. "/markets/fixed-income/").
                //   Menu hrefs have no trailing slash and may carry a query
                //   string ("/companies?view=watchlist") that we want to
                //   match against the bare pathname too.
                const normalizedPath = pathname.replace(/\/+$/, "");
                const itemPath = (item.href ?? "").split("?")[0].replace(/\/+$/, "");
                const isItemActive = !!itemPath && normalizedPath === itemPath;
                const inner = (
                  <div
                    className={cn(
                      "py-1.5 text-[13px] rounded transition-colors",
                      // Items indent under the section header so the parent/
                      // child relationship reads visually.
                      item.indent ? "pl-10 pr-3" : "pl-5 pr-3",
                      isItemActive
                        ? "bg-white text-[color:var(--brand-topbar)] font-medium shadow-sm"
                        : item.href
                        ? "text-slate-700 hover:bg-slate-100 cursor-pointer"
                        : "text-slate-400 cursor-default"
                    )}
                  >
                    {item.label}
                  </div>
                );
                return item.href ? (
                  <Link key={`${section.label}-${i}`} href={item.href} className="block">
                    {inner}
                  </Link>
                ) : (
                  <div key={`${section.label}-${i}`}>{inner}</div>
                );
              })}
            </div>
          ))}
        </div>
      )}
    </nav>
  );
}
