"use client";

/**
 * Helix Genie surface — rebuilt on the Genie Conversation API instead of the
 * first-party iframe embed. Two-pane layout:
 *
 *   ┌────────────── Space internals ──────────────┐ ┌── Single-turn chat ──┐
 *   │ tables · metric views · text instructions  │ │ input + status pill   │
 *   │ certified Q→SQL · joins · snippets · UDFs  │ │ generated SQL block   │
 *   │ benchmarks · sample questions              │ │ result table          │
 *   └────────────────────────────────────────────┘ └───────────────────────┘
 *
 * Why this shape: the demo's whole differentiation is that "the publisher's
 * curation IS the IP." The iframe hides all of that behind Databricks UX.
 * Splitting curation (left) from conversation (right) makes the curation
 * legible — buyers see exactly what the publisher has invested in, then see
 * the engine answer questions against it.
 *
 * Build-on-Databricks supportability: this uses ONLY the REST Conversation
 * API with SP authentication (mirroring databricks-uc.ts), not the first-
 * party Genie iframe.
 */

import { Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import { Panel, PanelGroup, PanelResizeHandle } from "react-resizable-panels";
import { ModulePage } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { SpaceInternalsPanel } from "@/components/genie/space-internals-panel";
import { GenieChatPanel, type GenieChatHandle } from "@/components/genie/genie-chat-panel";
import { USE_CASES } from "@/lib/use-cases";
import { useIsMobile } from "@/hooks/use-mobile";

export default function GeniePage() {
  return (
    <Suspense fallback={null}>
      <GeniePageInner />
    </Suspense>
  );
}

function GeniePageInner() {
  const params = useSearchParams();
  const initialId =
    USE_CASES.find((u) => u.id === params.get("space"))?.id ?? USE_CASES[0].id;
  const [activeId, setActiveId] = useState(initialId);
  useEffect(() => {
    const next = params.get("space");
    if (next && USE_CASES.some((u) => u.id === next)) setActiveId(next);
  }, [params]);
  const active = USE_CASES.find((u) => u.id === activeId) ?? USE_CASES[0];

  return (
    <ModulePage
      breadcrumb={[{ label: "Helix", href: "/" }, { label: "Genie spaces" }]}
      title="Genie spaces"
      blurb="Conversational data exploration on the publisher's curated catalog — chat on the left, curation internals on the right."
      dense
      toolbar={
        <div className="flex items-center gap-2">
          <WhyDatabricks sectionId="genie" />
          <div className="flex items-center gap-1 rounded-md border border-slate-200 bg-white p-0.5">
            {USE_CASES.map((u) => {
              const isActive = u.id === active.id;
              return (
                <button
                  key={u.id}
                  type="button"
                  onClick={() => setActiveId(u.id)}
                  className={`px-2.5 py-1 rounded text-[12px] font-medium transition-colors ${
                    isActive
                      ? "bg-[color:var(--brand-topbar)] text-white"
                      : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
                  }`}
                >
                  {u.title}
                </button>
              );
            })}
          </div>
        </div>
      }
    >
      {/* ConversationSurface is NOT keyed on spaceId — we want it to survive
          tab switches so in-flight asks keep polling + writing to the right
          space's history. The hook handles per-space state internally. */}
      <ConversationSurface spaceId={active.genieSpaceId} />
    </ModulePage>
  );
}

/** Inner surface — held separate so the chat ref is local to a single
 *  space lifecycle (recreated when the user switches spaces via the
 *  outer page's `key`). */
function ConversationSurface({ spaceId }: { spaceId: string }) {
  const chatRef = useRef<GenieChatHandle>(null);
  const [internalsVisible, setInternalsVisible] = useState(true);
  // On mobile (narrow viewport) the curation/internals pane is dropped — just
  // the chat, full-width. Width-based, so desktop + device-emulation both work.
  const isMobile = useIsMobile();
  const showInternals = internalsVisible && !isMobile;

  const handleSampleQuestionClick = useCallback((q: string) => {
    chatRef.current?.ask(q);
    // If the user clicked from a hidden state… we don't get here because
    // the internals panel isn't rendered. But if they unhide, click works.
  }, []);

  const toggleInternals = useCallback(() => {
    setInternalsVisible((v) => !v);
  }, []);

  return (
    <div className="h-full min-h-0 rounded-md border border-slate-200 bg-white overflow-hidden">
      {showInternals ? (
        <PanelGroup direction="horizontal">
          <Panel defaultSize={70} minSize={40}>
            <GenieChatPanel
              ref={chatRef}
              spaceId={spaceId}
              internalsVisible
              onToggleInternals={toggleInternals}
            />
          </Panel>
          <PanelResizeHandle className="w-1 bg-slate-200 hover:bg-slate-300 transition-colors" />
          <Panel defaultSize={30} minSize={20} maxSize={55}>
            <SpaceInternalsPanel
              spaceId={spaceId}
              onSampleQuestionClick={handleSampleQuestionClick}
            />
          </Panel>
        </PanelGroup>
      ) : (
        <GenieChatPanel
          ref={chatRef}
          spaceId={spaceId}
          internalsVisible={false}
          // Hide the "show internals" toggle on mobile — there's no room for the
          // pane; on desktop (user collapsed it) keep the toggle so it can return.
          onToggleInternals={isMobile ? undefined : toggleInternals}
        />
      )}
    </div>
  );
}

