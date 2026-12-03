"use client";

import { createContext, useCallback, useContext, useState, type ReactNode } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import { Bookmark, Loader2, Pin, Send } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

/**
 * Full analyst-note modal that any page can open via the
 * `useResearchNoteModal` hook. Mounted once at the shell level so the
 * dialog can appear over any route without each page duplicating modal
 * state.
 */

type FullNote = {
  reportId: string;
  title: string;
  author: string;
  publishedAt: string;
  category: string;
  region: string;
  tags: string[];
  summary: string;
  body: string;
  tickers: string[];
};

type ResearchNoteCtx = {
  openId: string | null;
  open: (reportId: string) => void;
  close: () => void;
};

const Ctx = createContext<ResearchNoteCtx | null>(null);

export function ResearchNoteProvider({ children }: { children: ReactNode }) {
  const [openId, setOpenId] = useState<string | null>(null);
  const open = useCallback((id: string) => setOpenId(id), []);
  const close = useCallback(() => setOpenId(null), []);
  return (
    <Ctx.Provider value={{ openId, open, close }}>
      {children}
      <FullNoteModal reportId={openId} onClose={close} />
    </Ctx.Provider>
  );
}

export function useResearchNoteModal(): ResearchNoteCtx {
  const ctx = useContext(Ctx);
  if (!ctx) {
    throw new Error("useResearchNoteModal must be used inside ResearchNoteProvider");
  }
  return ctx;
}

function FullNoteModal({
  reportId,
  onClose,
}: {
  reportId: string | null;
  onClose: () => void;
}) {
  const { data, isLoading, error } = useQuery<FullNote>({
    queryKey: ["research-note", reportId],
    queryFn: async () => {
      const res = await fetch(`/api/dashboards/research-inbox/${reportId}`, { cache: "no-store" });
      if (!res.ok) throw new Error(`Fetch failed: ${res.status}`);
      return res.json();
    },
    enabled: !!reportId,
    staleTime: 5 * 60_000,
  });

  return (
    <Dialog open={!!reportId} onOpenChange={(v) => !v && onClose()}>
      <DialogContent className="max-w-3xl max-h-[85vh] overflow-hidden flex flex-col p-0 gap-0">
        {!data && (
          <>
            <DialogTitle className="sr-only">Research note</DialogTitle>
            <DialogDescription className="sr-only">Loading full analyst note</DialogDescription>
          </>
        )}

        {isLoading && (
          <div className="p-10 flex items-center justify-center text-[13px] text-slate-500">
            <Loader2 className="h-4 w-4 animate-spin mr-2" />
            Loading full note...
          </div>
        )}

        {error && (
          <div className="p-6 text-[12.5px] text-rose-700">
            Couldn&apos;t load this note: {(error as Error).message}
          </div>
        )}

        {data && (
          <>
            <DialogHeader className="px-6 pt-6 pb-4 border-b border-slate-100">
              <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">
                {data.category} · {data.region}
              </div>
              <DialogTitle className="text-[19px] font-semibold text-slate-900 leading-snug mt-1">
                {data.title}
              </DialogTitle>
              <DialogDescription className="text-[12px] text-slate-500 mt-1 font-mono">
                {data.author} · {data.publishedAt} · {data.reportId}
              </DialogDescription>
              <div className="mt-3 flex flex-wrap items-center gap-1.5">
                {data.tickers.slice(0, 12).map((t) => (
                  <Link
                    key={t}
                    href={`/companies/${t}`}
                    onClick={onClose}
                    className="px-1.5 py-0.5 rounded font-mono text-[11px] bg-slate-100 text-slate-700 hover:bg-[color:var(--brand-topbar)] hover:text-white"
                  >
                    {t}
                  </Link>
                ))}
                {data.tags.slice(0, 6).map((t) => (
                  <span
                    key={t}
                    className="px-1.5 py-0.5 rounded text-[11px] bg-[color:var(--brand-topbar)]/10 text-[color:var(--brand-topbar)] font-medium"
                  >
                    {t}
                  </span>
                ))}
              </div>
            </DialogHeader>

            <div className="flex-1 overflow-y-auto px-6 py-5">
              {data.body ? (
                <article className="prose prose-sm prose-slate max-w-none prose-headings:font-semibold prose-headings:text-slate-900 prose-p:text-slate-700 prose-strong:text-slate-900 prose-a:text-[color:var(--brand-topbar)]">
                  <ReactMarkdown remarkPlugins={[remarkGfm]}>{data.body}</ReactMarkdown>
                </article>
              ) : (
                <p className="text-[13px] text-slate-600 italic">No body available for this note.</p>
              )}
            </div>

            <div className="px-6 py-4 border-t border-slate-100 flex flex-wrap items-center gap-2">
              <button className="inline-flex items-center gap-1.5 h-8 px-3 rounded text-[12px] font-medium bg-[color:var(--brand-topbar)] text-white border border-transparent hover:opacity-90">
                <Bookmark className="h-3.5 w-3.5" />
                Add to memo
              </button>
              <button className="inline-flex items-center gap-1.5 h-8 px-3 rounded text-[12px] font-medium bg-white border border-slate-200 text-slate-700 hover:bg-slate-50">
                <Send className="h-3.5 w-3.5" />
                Notify PM
              </button>
              <Link
                href="/research/inbox"
                onClick={onClose}
                className="inline-flex items-center gap-1.5 h-8 px-3 rounded text-[12px] font-medium bg-white border border-slate-200 text-slate-700 hover:bg-slate-50 ml-auto"
              >
                <Pin className="h-3.5 w-3.5" />
                Open in inbox
              </Link>
            </div>
          </>
        )}
      </DialogContent>
    </Dialog>
  );
}
