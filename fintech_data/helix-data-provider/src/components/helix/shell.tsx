"use client";

import { ReactNode } from "react";
import { HelixTopbar } from "@/components/helix/topbar";
import { HelixLeftNav } from "@/components/helix/left-nav";
import { AskHelixDock } from "@/components/helix/ask-helix-dock";
import { ResearchNoteProvider } from "@/components/helix/research-note-modal";
import { PageActionsProvider } from "@/components/helix/page-actions";

/**
 * Helix app shell: royal-blue topbar + two-tier left nav + main content +
 * persistent dock on the right. Wraps every routed page via the root
 * layout so the topbar / nav / AI dock survive client-side navigations.
 *
 * The literal placeholder "Helix" in copy is re-skinned per `<BrandedText>`
 * call sites (page blurbs, ModulePage breadcrumb props, etc.) — applied
 * at the leaf rather than wrapping the whole shell to avoid SSR
 * serialization issues with cloneElement crossing server/client
 * component boundaries.
 */
/** Bottom whitespace on every routed page — no visible footer text. Pages
 *  shouldn't end flush at the viewport edge; this gives ~6rem of
 *  breathing room before the scroll bottoms out. */
function ShellFooter() {
  return <div aria-hidden className="h-24" />;
}

export function HelixShell({ children }: { children: ReactNode }) {
  return (
    <ResearchNoteProvider>
      <PageActionsProvider>
        {/* h-dvh (dynamic viewport) not h-screen — iOS Safari's 100vh ignores
            the dynamic toolbar and cuts off content. dvh == vh on desktop. */}
        <div className="h-dvh w-full flex flex-col bg-white overflow-hidden">
          <HelixTopbar />
          <div className="flex-1 flex min-h-0">
            <HelixLeftNav />
            <main className="flex-1 overflow-auto bg-slate-50 min-w-0">
              {children}
              <ShellFooter />
            </main>
            <AskHelixDock />
          </div>
        </div>
      </PageActionsProvider>
    </ResearchNoteProvider>
  );
}
