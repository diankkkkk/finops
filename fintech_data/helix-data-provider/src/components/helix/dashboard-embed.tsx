"use client";

import { useEffect, useState } from "react";
import { LayoutDashboard, Loader2, Maximize2, Minimize2 } from "lucide-react";
import type { UseCase } from "@/lib/use-cases";

/**
 * Embedded Databricks AI/BI Dashboard via a plain `/embed/dashboardsv3/<id>`
 * iframe. No SDK, no scoped token, no service-principal entitlements: the
 * `/embed` endpoint is frame-able and runs the published dashboard
 * (publisher credentials) authenticated by the viewer's workspace SSO —
 * the same pattern proven in the cre-demo / cfo-demo apps. The URL is built
 * from NEXT_PUBLIC_DATABRICKS_HOST + _WORKSPACE_ID (baked at build time) and
 * the use case's `dashboardId`.
 */
export function DashboardEmbed({ useCase }: { useCase: UseCase }) {
  const host = process.env.NEXT_PUBLIC_DATABRICKS_HOST;
  const workspaceId = process.env.NEXT_PUBLIC_DATABRICKS_WORKSPACE_ID;
  const dashboardId = useCase.dashboardId;

  const [status, setStatus] = useState<"loading" | "ready">("loading");

  // Plain published-dashboard embed. Databricks' /embed/dashboardsv3/<id>
  // endpoint is frame-able and runs the published dashboard (publisher
  // credentials) authenticated by the viewer's workspace SSO — no SDK, no
  // scoped token, no service-principal entitlements. Same pattern proven in
  // the cre-demo / cfo-demo apps.
  const embedUrl =
    dashboardId && host && workspaceId
      ? `${host}/embed/dashboardsv3/${dashboardId}?o=${workspaceId}`
      : null;

  // Expand toggle — same pattern as AskTab. Body-scroll lock + Esc to close.
  const [expanded, setExpanded] = useState(false);
  useEffect(() => {
    if (!expanded) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setExpanded(false);
    };
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    window.addEventListener("keydown", onKey);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", onKey);
    };
  }, [expanded]);

  if (!dashboardId || !host || !workspaceId) {
    return <UnconfiguredPlaceholder useCase={useCase} />;
  }

  const expandButton = (
    <button
      type="button"
      onClick={() => setExpanded((e) => !e)}
      className="shrink-0 inline-flex items-center gap-1 px-2.5 py-1 text-[12px] text-slate-700 hover:bg-slate-100 rounded border border-slate-300 bg-white"
    >
      {expanded ? (
        <>
          <Minimize2 className="h-3 w-3" />
          Collapse
        </>
      ) : (
        <>
          <Maximize2 className="h-3 w-3" />
          Expand
        </>
      )}
    </button>
  );

  return (
    <>
      {expanded && (
        <div className="border border-dashed border-slate-300 bg-slate-50 rounded h-[calc(100vh-280px)] min-h-[800px] flex items-center justify-center text-[12.5px] text-slate-500">
          Dashboard expanded to full screen. Press Esc or Collapse to return.
        </div>
      )}

      {/* Single iframe instance: wrapper classes swap between inline and
          fixed-position fullscreen so the SDK iframe state survives the
          toggle (no re-embed, no re-auth). */}
      <div
        className={
          expanded
            ? "fixed inset-0 z-50 bg-white flex flex-col"
            : "bg-white border border-slate-200 rounded-md overflow-hidden flex flex-col"
        }
      >
        <header className="px-5 py-3 border-b border-slate-100 flex items-center justify-between gap-3 shrink-0">
          <div className="flex items-center gap-2 min-w-0">
            <LayoutDashboard className="h-4 w-4 text-[color:var(--brand-topbar)] shrink-0" />
            <div className="min-w-0">
              <div className="text-[13px] font-semibold text-slate-900 truncate">
                {useCase.title} Dashboard
              </div>
              <div className="text-[11px] text-slate-500 mt-0.5 truncate">
                Databricks AI/BI Dashboard · shared across the {useCase.title} family · embedded via Databricks /embed (viewer SSO)
              </div>
            </div>
          </div>
          {expandButton}
        </header>

        <div
          className={
            expanded
              ? "relative flex-1 min-h-0"
              : "relative"
          }
          style={expanded ? undefined : { height: 640 }}
        >
          {status === "loading" && (
            <div className="absolute inset-0 flex items-center justify-center bg-white/60 z-10 pointer-events-none">
              <div className="flex items-center gap-2 text-[12.5px] text-slate-500">
                <Loader2 className="h-4 w-4 animate-spin" />
                Loading dashboard…
              </div>
            </div>
          )}
          {embedUrl && (
            <iframe
              src={embedUrl}
              title={`${useCase.title} Dashboard`}
              onLoad={() => setStatus("ready")}
              className="w-full h-full border-0"
              allow="clipboard-write"
            />
          )}
        </div>
      </div>
    </>
  );
}

function UnconfiguredPlaceholder({ useCase }: { useCase: UseCase }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
      <div className="p-8 bg-gradient-to-b from-slate-50 to-white">
        <div className="max-w-2xl mx-auto text-center">
          <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-blue-50 text-[color:var(--brand-topbar)] mb-4">
            <LayoutDashboard className="h-6 w-6" />
          </div>
          <h3 className="text-[15px] font-semibold text-slate-900 mb-2">
            {useCase.title} dashboard — coming soon
          </h3>
          <p className="text-[13px] text-slate-600 leading-relaxed mb-5">
            A Databricks AI/BI Dashboard is published from the governed UC
            tables in this use-case family. Subscribers embed it via a published /embed iframe, authenticated by the
            viewer's workspace SSO; UC permissions and audit are enforced per-call.
          </p>
          <p className="mt-5 text-[11px] text-slate-400 italic">
            Set <code className="font-mono px-1 py-0.5 rounded bg-slate-100 text-slate-700">dashboardId</code> on the{" "}
            <code className="font-mono px-1 py-0.5 rounded bg-slate-100 text-slate-700">{useCase.id}</code> use case in{" "}
            <code className="font-mono px-1 py-0.5 rounded bg-slate-100 text-slate-700">src/lib/use-cases.ts</code> to embed a live one here.
          </p>
        </div>
      </div>
    </div>
  );
}
