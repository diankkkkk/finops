"use client";

import type { ReactNode } from "react";
import { Monitor } from "lucide-react";
import { useIsMobile } from "@/hooks/use-mobile";

/**
 * Gate for views that don't translate to a phone (split-pane editors, dense
 * tables). On a narrow viewport it renders a tidy "open on desktop" card
 * instead of the broken layout, and crucially does NOT mount `children` — so
 * their heavy hooks (PanelGroup, editors) never run on mobile. Width-based via
 * useIsMobile, so desktop + device-emulation behave correctly.
 */
export function DesktopOnly({
  title = "Best viewed on desktop",
  message = "This view is built for a larger screen. Open it on a desktop browser to use it.",
  children,
}: {
  title?: string;
  message?: string;
  children: ReactNode;
}) {
  const isMobile = useIsMobile();
  if (!isMobile) return <>{children}</>;
  return (
    <div className="p-6">
      <div className="mx-auto mt-8 max-w-sm text-center rounded-xl border border-slate-200 bg-white p-8">
        <div className="mx-auto mb-4 h-12 w-12 inline-flex items-center justify-center rounded-full bg-blue-50 text-[color:var(--brand-topbar)]">
          <Monitor className="h-6 w-6" />
        </div>
        <h2 className="text-[15px] font-semibold text-slate-900 mb-1.5">{title}</h2>
        <p className="text-[13px] text-slate-600 leading-relaxed">{message}</p>
      </div>
    </div>
  );
}
