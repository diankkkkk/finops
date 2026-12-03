"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { ChevronDown, Menu, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { MODULES, activeModuleFor } from "@/lib/nav-config";

/**
 * Mobile navigation — a hamburger button + slide-over drawer that replaces the
 * desktop two-level rail below the `md` breakpoint. Everything here is
 * `md:hidden`, so the desktop layout is completely unaffected.
 *
 * The desktop nav is two levels (icon rail of modules + a drawer of the active
 * module's sections). On mobile that becomes an **accordion**: the drawer lists
 * every module; the active one is expanded to reveal its sections/items, and
 * tapping another module expands it. Items mirror the desktop drawer — section
 * headers, indents, disabled placeholders (no href), and current-page highlight.
 */
export function MobileNav() {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const activeId = activeModuleFor(pathname ?? "/");
  const [expandedId, setExpandedId] = useState<string>(activeId);

  // Close on navigation.
  useEffect(() => {
    setOpen(false);
  }, [pathname]);

  // Each time the drawer opens, expand the module you're currently in.
  useEffect(() => {
    if (open) setExpandedId(activeId);
  }, [open, activeId]);

  // Lock body scroll + close on Escape while the drawer is open.
  useEffect(() => {
    if (!open) return;
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prev;
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  const normalizedPath = (pathname ?? "/").replace(/\/+$/, "");

  return (
    <>
      <button
        type="button"
        onClick={() => setOpen(true)}
        aria-label="Open menu"
        className="md:hidden h-9 w-9 -ml-1 inline-flex items-center justify-center rounded-full hover:bg-white/10"
      >
        <Menu className="h-5 w-5" />
      </button>

      {open && (
        <div className="md:hidden fixed inset-0 z-[9990]">
          <div
            className="absolute inset-0 bg-black/50"
            onClick={() => setOpen(false)}
            aria-hidden
          />
          <nav
            className="absolute inset-y-0 left-0 w-[84%] max-w-[330px] bg-white shadow-2xl flex flex-col"
            style={{ paddingTop: "env(safe-area-inset-top)" }}
          >
            <div className="flex items-center justify-between px-4 h-14 border-b border-slate-200 shrink-0">
              <span className="text-sm font-semibold text-slate-800">Menu</span>
              <button
                type="button"
                onClick={() => setOpen(false)}
                aria-label="Close menu"
                className="h-9 w-9 inline-flex items-center justify-center rounded text-slate-500 hover:bg-slate-100"
              >
                <X className="h-4 w-4" />
              </button>
            </div>

            <div className="flex-1 overflow-y-auto py-1">
              {MODULES.map((m) => {
                const Icon = m.icon;
                const isActive = m.id === activeId;
                const hasDrawer = !!m.drawer?.length;
                const expanded = expandedId === m.id;

                const header = (
                  <div
                    className={cn(
                      "flex items-center gap-3 px-4 py-3 text-[14px]",
                      isActive ? "text-[color:var(--brand-topbar)] font-medium" : "text-slate-800",
                    )}
                  >
                    <Icon
                      className={cn(
                        "h-5 w-5 shrink-0",
                        isActive ? "text-[color:var(--brand-topbar)]" : "text-slate-500",
                      )}
                    />
                    <span className="flex-1">{m.label}</span>
                    {hasDrawer && (
                      <ChevronDown
                        className={cn(
                          "h-4 w-4 text-slate-400 transition-transform",
                          expanded && "rotate-180",
                        )}
                      />
                    )}
                  </div>
                );

                return (
                  <div key={m.id} className="border-b border-slate-100 last:border-0">
                    {/* Level 1 — module. With a drawer the header toggles the
                        accordion (matching desktop, where the rail icon just
                        expands); without one it navigates. */}
                    {hasDrawer ? (
                      <button
                        type="button"
                        onClick={() => setExpandedId(expanded ? "" : m.id)}
                        className="w-full text-left hover:bg-slate-50"
                        aria-expanded={expanded}
                      >
                        {header}
                      </button>
                    ) : (
                      <Link href={m.href} className="block hover:bg-slate-50">
                        {header}
                      </Link>
                    )}

                    {/* Level 2 — the module's sections + items. */}
                    {hasDrawer && expanded && (
                      <div className="pb-2 bg-slate-50/70">
                        {m.drawer!.map((section) => (
                          <div key={section.label} className="pt-1.5">
                            <div className="px-4 pt-1 pb-0.5 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-slate-500">
                              {section.label}
                            </div>
                            {section.items.map((item, i) => {
                              const itemPath = (item.href ?? "").split("?")[0].replace(/\/+$/, "");
                              const isItemActive = !!itemPath && normalizedPath === itemPath;
                              const inner = (
                                <div
                                  className={cn(
                                    "py-2 text-[13px]",
                                    item.indent ? "pl-16 pr-4" : "pl-12 pr-4",
                                    isItemActive
                                      ? "text-[color:var(--brand-topbar)] font-medium bg-white"
                                      : item.href
                                      ? "text-slate-700"
                                      : "text-slate-400",
                                  )}
                                >
                                  {item.label}
                                </div>
                              );
                              return item.href ? (
                                <Link
                                  key={`${section.label}-${i}`}
                                  href={item.href}
                                  className="block active:bg-slate-100 hover:bg-slate-100"
                                >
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
                  </div>
                );
              })}
            </div>
          </nav>
        </div>
      )}
    </>
  );
}
