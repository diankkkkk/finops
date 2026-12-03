"use client";

import { Suspense, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, ChevronRight, FileText, Bookmark, Send, Eye, Pin, Trash2, Loader2, ExternalLink, Mail, MailOpen } from "lucide-react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import { BrandedText } from "@/components/helix/branded-text";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { usePersona } from "@/components/helix/persona-context";
import { useResearchNoteModal } from "@/components/helix/research-note-modal";
import {
  Dialog,
  DialogContent,
  DialogHeader,
  DialogTitle,
  DialogDescription,
} from "@/components/ui/dialog";

// ---- Data model --------------------------------------------------------

type ResearchNote = {
  reportId: string;
  title: string;
  author: string;
  publishedAt: string;
  category: string;
  region: string;
  tags: string[];
  summary: string;
  tickers: string[];
};
type Payload = {
  notes: ResearchNote[];
  categories: { name: string; count: number }[];
  regions: { name: string; count: number }[];
  asOf: string;
};

type Triage = {
  read: Record<string, string>;     // reportId → ISO date
  pinned: Record<string, true>;     // reportId → true
  dismissed: Record<string, true>;  // reportId → true
};

const TRIAGE_KEY = (personaId: string) => `helix.research-inbox.triage.${personaId}`;

function loadTriage(personaId: string): Triage {
  if (typeof window === "undefined") return { read: {}, pinned: {}, dismissed: {} };
  try {
    const raw = window.localStorage.getItem(TRIAGE_KEY(personaId));
    if (!raw) return { read: {}, pinned: {}, dismissed: {} };
    return JSON.parse(raw) as Triage;
  } catch {
    return { read: {}, pinned: {}, dismissed: {} };
  }
}

function saveTriage(personaId: string, t: Triage) {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.setItem(TRIAGE_KEY(personaId), JSON.stringify(t));
  } catch {
    /* ignore */
  }
}

// ---- Persona → category preference map --------------------------------

// Tunes which note categories are most relevant to each persona. Used only
// for the "relevance" sort within personal view; doesn't hide notes.
const PERSONA_CATEGORY_BIAS: Record<string, string[]> = {
  "alice-acme":    ["Equity", "ESG", "Cross-Asset", "Factor"],
  "priya-acme":    ["Equity", "Methodology", "Backtest", "Factor"],
  "marcus-helios": ["Macro", "Cross-Asset", "Fixed Income"],
  "sarah-beacon":  ["ESG", "Governance", "Macro", "Stress"],
  "diana-compass": ["Equity", "ESG", "Wealth"],
};

// ---- Page --------------------------------------------------------------

type ViewMode = "personal" | "all";

export default function ResearchInboxPage() {
  return (
    <Suspense fallback={null}>
      <ResearchInboxInner />
    </Suspense>
  );
}

function ResearchInboxInner() {
  const { persona } = usePersona();
  const searchParams = useSearchParams();
  const { open: openResearchNote } = useResearchNoteModal();
  const [view, setView] = useState<ViewMode>("personal");
  const [category, setCategory] = useState<string>("All");
  const [region, setRegion] = useState<string>("All");
  const [tickerFilter, setTickerFilter] = useState<string>("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showDismissed, setShowDismissed] = useState(false);
  const [triage, setTriage] = useState<Triage>({ read: {}, pinned: {}, dismissed: {} });

  // Deep-link: /research/inbox?open=<reportId> auto-opens the full-note modal
  // via the global ResearchNoteProvider. Lets external surfaces (company page,
  // notifications, etc.) deep-link to a specific note.
  const openParam = searchParams.get("open");
  const openParamConsumedRef = useRef<string | null>(null);
  useEffect(() => {
    if (!openParam) return;
    if (openParamConsumedRef.current === openParam) return;
    openResearchNote(openParam);
    openParamConsumedRef.current = openParam;
  }, [openParam, openResearchNote]);

  // Load triage from localStorage on persona change.
  useEffect(() => {
    setTriage(loadTriage(persona.id));
  }, [persona.id]);

  const seededRef = useRef<Set<string>>(new Set());

  const { data, isLoading, error } = useQuery<Payload>({
    queryKey: ["desks", "research-inbox"],
    queryFn: async () => {
      const res = await fetch("/api/dashboards/research-inbox", { cache: "no-store" });
      if (!res.ok) throw new Error(`Fetch failed: ${res.status}`);
      return res.json();
    },
    refetchOnWindowFocus: true,
    staleTime: 60_000,
  });

  // First-load seeding — when a persona has no saved triage yet, auto-pin
  // the top 2 personal notes so the inbox lands "alive" out of the box
  // (good for the demo cold-open). Only seeds once per persona per session,
  // and only when localStorage is empty (so a user who manually unpinned
  // everything doesn't get re-seeded).
  useEffect(() => {
    if (!data) return;
    if (seededRef.current.has(persona.id)) return;
    if (typeof window === "undefined") return;
    if (window.localStorage.getItem(TRIAGE_KEY(persona.id))) {
      seededRef.current.add(persona.id);
      return;
    }
    const personaBias = new Set(PERSONA_CATEGORY_BIAS[persona.id] ?? []);
    const watch = new Set(persona.watchlist);
    const personal = data.notes
      .filter((n) => n.tickers.some((t) => watch.has(t)) || personaBias.has(n.category))
      .sort((a, b) => b.publishedAt.localeCompare(a.publishedAt));
    const pinIds = personal.slice(0, 2).map((n) => n.reportId);
    if (pinIds.length === 0) {
      seededRef.current.add(persona.id);
      return;
    }
    const seeded: Triage = {
      read: {},
      pinned: Object.fromEntries(pinIds.map((id) => [id, true as const])),
      dismissed: {},
    };
    setTriage(seeded);
    saveTriage(persona.id, seeded);
    seededRef.current.add(persona.id);
  }, [data, persona]);

  // Notes filtered by view + chips + ticker text + dismissed visibility.
  const filtered = useMemo(() => {
    if (!data) return [];
    const watch = new Set(persona.watchlist);
    const personaBias = new Set(PERSONA_CATEGORY_BIAS[persona.id] ?? []);
    return data.notes
      .filter((n) => {
        if (!showDismissed && triage.dismissed[n.reportId]) return false;
        if (view === "personal") {
          // A note is "personal" if it mentions a ticker in the persona's
          // watchlist OR sits in one of the persona's preferred categories.
          const hitsWatch = n.tickers.some((t) => watch.has(t));
          const hitsCategory = personaBias.has(n.category);
          if (!hitsWatch && !hitsCategory) return false;
        }
        if (category !== "All" && n.category !== category) return false;
        if (region !== "All" && n.region !== region) return false;
        if (tickerFilter && !n.tickers.some((t) => t.toUpperCase().includes(tickerFilter.toUpperCase())))
          return false;
        return true;
      })
      .sort((a, b) => {
        // Pinned first, then unread, then newest.
        const aPin = triage.pinned[a.reportId] ? 1 : 0;
        const bPin = triage.pinned[b.reportId] ? 1 : 0;
        if (aPin !== bPin) return bPin - aPin;
        const aUnread = triage.read[a.reportId] ? 0 : 1;
        const bUnread = triage.read[b.reportId] ? 0 : 1;
        if (aUnread !== bUnread) return bUnread - aUnread;
        return b.publishedAt.localeCompare(a.publishedAt);
      });
  }, [data, persona, view, category, region, tickerFilter, triage, showDismissed]);

  const selected = filtered.find((n) => n.reportId === selectedId) ?? filtered[0];

  // Mark as read when selected.
  useEffect(() => {
    if (!selected) return;
    if (triage.read[selected.reportId]) return;
    const next: Triage = {
      ...triage,
      read: { ...triage.read, [selected.reportId]: new Date().toISOString() },
    };
    setTriage(next);
    saveTriage(persona.id, next);
  }, [selected, persona.id]);

  function togglePin(id: string) {
    const isPinned = !!triage.pinned[id];
    const nextPinned = { ...triage.pinned };
    if (isPinned) delete nextPinned[id];
    else nextPinned[id] = true;
    const next: Triage = { ...triage, pinned: nextPinned };
    setTriage(next);
    saveTriage(persona.id, next);
  }

  function dismiss(id: string) {
    const next: Triage = {
      ...triage,
      dismissed: { ...triage.dismissed, [id]: true },
    };
    setTriage(next);
    saveTriage(persona.id, next);
  }

  function toggleRead(id: string) {
    const isRead = !!triage.read[id];
    const nextRead = { ...triage.read };
    if (isRead) delete nextRead[id];
    else nextRead[id] = new Date().toISOString();
    const next: Triage = { ...triage, read: nextRead };
    setTriage(next);
    saveTriage(persona.id, next);
  }

  const unreadCount = useMemo(() => {
    if (!data) return 0;
    return filtered.filter((n) => !triage.read[n.reportId]).length;
  }, [data, filtered, triage]);

  const pinnedCount = useMemo(() => Object.keys(triage.pinned).length, [triage]);

  return (
    <div className="px-10 py-6 h-full flex flex-col bg-[#FAFAFC] min-h-screen">
      <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3">
        <Link href="/research" className="hover:text-slate-900 inline-flex items-center gap-1">
          <ArrowLeft className="h-3 w-3" />
          <BrandedText>Research</BrandedText>
        </Link>
        <ChevronRight className="h-3 w-3" />
        <span className="text-slate-900 font-medium">Inbox</span>
      </nav>

      <div className="flex items-start justify-between mb-6 gap-4">
        <div>
          <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">Research Inbox</h1>
          <p className="mt-1 text-[12px] text-slate-500">
            as of {data?.asOf ?? "—"} · live SQL · analyst_reports
          </p>
          <p className="mt-2 text-[13px] text-slate-600 max-w-3xl">
            Your personalized triage view of analyst notes. Notes are filtered to your watchlist (
            <span className="font-mono">
              {persona.watchlist.slice(0, 4).join(", ")}{persona.watchlist.length > 4 ? "…" : ""}
            </span>
            ) and the categories most relevant to your work. Pin, dismiss, or jump to the corpus library.
          </p>
        </div>
        <div className="shrink-0">
          <WhyDatabricks sectionId="research-inbox" />
        </div>
      </div>

      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-5">
        <KpiCard label="Unread" value={`${unreadCount}`} sub={view === "personal" ? "in your view" : "across corpus"} loading={isLoading} />
        <KpiCard label="Pinned" value={`${pinnedCount}`} sub="across all views" loading={isLoading} />
        <KpiCard label="Watchlist" value={persona.watchlist.join(", ")} sub={`${persona.watchlist.length} tickers`} loading={isLoading} />
        <KpiCard label="Library size" value={data ? `${data.notes.length}` : "—"} sub="open /research for the full corpus" loading={isLoading} />
      </div>

      {/* View toggle + filters */}
      <div className="flex flex-wrap items-center gap-2 mb-4">
        <div className="bg-white border border-slate-200 rounded-md p-1 inline-flex gap-1">
          <button
            onClick={() => setView("personal")}
            className={`px-3 py-1.5 rounded text-[12px] font-medium transition-all ${
              view === "personal"
                ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            My view
          </button>
          <button
            onClick={() => setView("all")}
            className={`px-3 py-1.5 rounded text-[12px] font-medium transition-all ${
              view === "all"
                ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
                : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
            }`}
          >
            All notes
          </button>
        </div>
        <span className="text-[11.5px] text-slate-500 italic">
          {view === "personal"
            ? `Filtered to your watchlist + your focus areas`
            : "Full corpus — same view as /research"}
        </span>
        <div className="ml-auto flex items-center gap-2">
          <button
            onClick={() => setShowDismissed((v) => !v)}
            className="px-2.5 py-1 rounded text-[11.5px] font-medium border bg-white border-slate-200 text-slate-700 hover:border-slate-300"
            title="Toggle dismissed notes"
          >
            {showDismissed ? "Hide dismissed" : "Show dismissed"}
          </button>
          <Link
            href="/research"
            className="px-2.5 py-1 rounded text-[11.5px] font-medium border border-slate-200 text-slate-700 hover:border-slate-300 hover:bg-slate-50"
          >
            Open library →
          </Link>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-1.5 mb-4">
        <span className="inline-block w-20 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">Category</span>
        <FilterChip label="All" active={category === "All"} onClick={() => setCategory("All")} />
        {data?.categories.map((c) => (
          <FilterChip
            key={c.name}
            label={`${c.name} · ${c.count}`}
            active={category === c.name}
            onClick={() => setCategory(c.name)}
          />
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-1.5 mb-5">
        <span className="inline-block w-20 text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">Region</span>
        <FilterChip label="All" active={region === "All"} onClick={() => setRegion("All")} />
        {data?.regions.map((r) => (
          <FilterChip
            key={r.name}
            label={`${r.name} · ${r.count}`}
            active={region === r.name}
            onClick={() => setRegion(r.name)}
          />
        ))}
        <div className="ml-auto">
          <input
            type="text"
            value={tickerFilter}
            onChange={(e) => setTickerFilter(e.target.value)}
            placeholder="ticker filter (e.g. JPM)"
            className="px-3 py-1.5 rounded border border-slate-200 bg-white text-[12px] font-mono w-44 focus:outline-none focus:border-[color:var(--brand-topbar)]"
          />
        </div>
      </div>

      {/* List (no rail — clicking a card opens the modal which is the only
          detail surface). */}
      <div className="flex-1 min-h-0">
        <SectionCard title="Notes" subtitle={`${filtered.length} matching · ${unreadCount} unread`}>
          {data ? (
            filtered.length === 0 ? (
              <div className="text-[12.5px] text-slate-500 italic py-6 text-center">
                Nothing for you here. Try {view === "personal" ? <button onClick={() => setView("all")} className="underline text-[color:var(--brand-topbar)]">switching to All notes</button> : "clearing your filters"}.
              </div>
            ) : (
              <div className="space-y-2">
                {filtered.map((n) => {
                  const isRead = !!triage.read[n.reportId];
                  const isPinned = !!triage.pinned[n.reportId];
                  const watchHit = n.tickers.find((t) => persona.watchlist.includes(t));
                  return (
                    <NoteCard
                      key={n.reportId}
                      note={n}
                      selected={false}
                      isRead={isRead}
                      isPinned={isPinned}
                      watchHit={watchHit}
                      onClick={() => {
                        // Click = open the modal with full body. No rail to
                        // populate; the modal is the read surface.
                        setSelectedId(n.reportId);
                        openResearchNote(n.reportId);
                      }}
                      onPin={() => togglePin(n.reportId)}
                      onToggleRead={() => toggleRead(n.reportId)}
                      onDismiss={() => dismiss(n.reportId)}
                    />
                  );
                })}
              </div>
            )
          ) : (
            <ListSkeleton />
          )}
        </SectionCard>
      </div>

      {error && (
        <div className="mt-5 p-3 bg-rose-50 border border-rose-200 rounded text-[12px] text-rose-700">
          {(error as Error).message}
        </div>
      )}
    </div>
  );
}

// ---- Sub-components ----------------------------------------------------

function FilterChip({ label, active, onClick }: { label: string; active: boolean; onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className={`px-2.5 py-1 rounded-full text-[11.5px] font-medium border transition-all ${
        active
          ? "bg-[color:var(--brand-topbar)] text-white border-[color:var(--brand-topbar)]"
          : "bg-white text-slate-700 border-slate-200 hover:border-slate-300"
      }`}
    >
      {label}
    </button>
  );
}

function NoteCard({
  note,
  selected,
  isRead,
  isPinned,
  watchHit,
  onClick,
  onPin,
  onToggleRead,
  onDismiss,
}: {
  note: ResearchNote;
  selected: boolean;
  isRead: boolean;
  isPinned: boolean;
  watchHit?: string;
  onClick: () => void;
  onPin: () => void;
  onToggleRead: () => void;
  onDismiss: () => void;
}) {
  const priority = note.category.toLowerCase().includes("alert")
    ? "high"
    : note.category.toLowerCase().includes("update")
      ? "med"
      : "low";
  const accent =
    priority === "high"
      ? "border-l-rose-500"
      : priority === "med"
        ? "border-l-amber-500"
        : "border-l-slate-300";
  const sel = selected ? "ring-1 ring-[color:var(--brand-topbar)]/40 bg-[color:var(--brand-topbar)]/[.03]" : "";
  const unreadDot = !isRead && !selected;
  return (
    <div
      onClick={onClick}
      className={`relative border border-slate-200 border-l-[3px] ${accent} rounded p-3 cursor-pointer hover:bg-slate-50 ${sel}`}
    >
      <div className="flex items-start gap-3">
        <FileText className="h-4 w-4 text-slate-400 shrink-0 mt-0.5" />
        <div className="flex-1 min-w-0">
          <div className="flex items-start justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-2 flex-wrap">
              {unreadDot && <span className="h-2 w-2 rounded-full bg-[color:var(--brand-topbar)] shrink-0" title="Unread" />}
              <h3 className={`text-[13.5px] leading-snug ${isRead ? "font-medium text-slate-700" : "font-semibold text-slate-900"}`}>
                {note.title}
              </h3>
              {isPinned && <Pin className="h-3 w-3 text-amber-600" />}
              {watchHit && (
                <span className="text-[10px] font-mono uppercase tracking-wide font-semibold bg-emerald-50 text-emerald-700 px-1.5 py-0.5 rounded">
                  ★ {watchHit}
                </span>
              )}
            </div>
            <span className="text-[10.5px] text-slate-500 font-mono whitespace-nowrap">{note.publishedAt}</span>
          </div>
          <div className="text-[11.5px] text-slate-500 mt-0.5">
            {note.author} · {note.category} · {note.region}
          </div>
          <p className="text-[12.5px] text-slate-600 mt-1.5 line-clamp-2">{note.summary}</p>
          <div className="mt-2 flex items-center gap-1.5 flex-wrap">
            {note.tickers.slice(0, 8).map((t) => (
              <Link
                key={t}
                href={`/companies/${t}`}
                onClick={(e) => e.stopPropagation()}
                className="px-1.5 py-0.5 rounded font-mono text-[10.5px] bg-slate-100 text-slate-700 hover:bg-[color:var(--brand-topbar)] hover:text-white"
              >
                {t}
              </Link>
            ))}
            <div className="ml-auto flex items-center gap-1">
              <button
                onClick={(e) => { e.stopPropagation(); onToggleRead(); }}
                className={`p-1 rounded ${isRead ? "text-slate-400 hover:text-[color:var(--brand-topbar)]" : "text-[color:var(--brand-topbar)] hover:text-slate-700"}`}
                title={isRead ? "Mark unread" : "Mark read"}
              >
                {isRead ? <MailOpen className="h-3.5 w-3.5" /> : <Mail className="h-3.5 w-3.5" />}
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); onPin(); }}
                className={`p-1 rounded ${isPinned ? "text-amber-600" : "text-slate-400 hover:text-slate-700"}`}
                title={isPinned ? "Unpin" : "Pin"}
              >
                <Pin className="h-3.5 w-3.5" />
              </button>
              <button
                onClick={(e) => { e.stopPropagation(); onDismiss(); }}
                className="p-1 rounded text-slate-400 hover:text-rose-600"
                title="Dismiss"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

function NoteDetail({
  note,
  persona,
  isRead,
  onToggleRead,
  onOpenFull,
}: {
  note: ResearchNote;
  persona: string;
  isRead: boolean;
  onToggleRead: () => void;
  onOpenFull: () => void;
}) {
  return (
    <div className="space-y-4">
      <div>
        <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500">{note.category}</div>
        <h3 className="text-[16px] font-semibold text-slate-900 leading-snug mt-1">{note.title}</h3>
        <div className="text-[11.5px] text-slate-500 mt-1 font-mono">
          {note.author} · {note.publishedAt} · {note.region}
        </div>
      </div>

      <p className="text-[13px] text-slate-700 leading-relaxed">{note.summary}</p>

      {note.tickers.length > 0 && (
        <div>
          <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1.5">Mentions</div>
          <div className="flex flex-wrap gap-1.5">
            {note.tickers.map((t) => (
              <Link
                key={t}
                href={`/companies/${t}`}
                className="px-2 py-1 rounded font-mono text-[11px] bg-slate-100 text-slate-800 hover:bg-[color:var(--brand-topbar)] hover:text-white"
              >
                {t}
              </Link>
            ))}
          </div>
        </div>
      )}

      {note.tags.length > 0 && (
        <div>
          <div className="text-[10.5px] uppercase tracking-wide font-semibold text-slate-500 mb-1.5">Tags</div>
          <div className="flex flex-wrap gap-1.5">
            {note.tags.map((t) => (
              <span
                key={t}
                className="px-2 py-1 rounded text-[11px] bg-[color:var(--brand-topbar)]/10 text-[color:var(--brand-topbar)] font-medium"
              >
                {t}
              </span>
            ))}
          </div>
        </div>
      )}

      <div className="pt-3 border-t border-slate-100 flex flex-wrap gap-2">
        <button
          onClick={onOpenFull}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-medium bg-[color:var(--brand-topbar)] text-white hover:opacity-90"
        >
          <Eye className="h-3 w-3" />
          Read full note
        </button>
        <button
          onClick={onToggleRead}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-medium border border-slate-200 text-slate-700 hover:bg-slate-50"
          title={isRead ? "Move back to unread" : "Mark read"}
        >
          {isRead ? <Mail className="h-3 w-3" /> : <MailOpen className="h-3 w-3" />}
          {isRead ? "Mark unread" : "Mark read"}
        </button>
        <button className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-medium border border-slate-200 text-slate-700 hover:bg-slate-50">
          <Bookmark className="h-3 w-3" />
          Add to {persona}&apos;s memo
        </button>
        <button className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-medium border border-slate-200 text-slate-700 hover:bg-slate-50">
          <Send className="h-3 w-3" />
          Notify PM
        </button>
        <Link
          href={`/research#${note.reportId}`}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded text-[12px] font-medium border border-slate-200 text-slate-700 hover:bg-slate-50"
          title="Open in the corpus library"
        >
          <ExternalLink className="h-3 w-3" />
          Library view
        </Link>
      </div>
    </div>
  );
}


// ---- Shared shells -----------------------------------------------------

function SectionCard({ title, subtitle, children }: { title: string; subtitle?: string; children: React.ReactNode }) {
  return (
    <section className="bg-white border border-slate-200 rounded-md h-full flex flex-col">
      <header className="px-5 py-3 border-b border-slate-100 flex items-baseline justify-between">
        <h2 className="text-[14px] font-semibold text-slate-900">{title}</h2>
        {subtitle && <span className="text-[11px] text-slate-500">{subtitle}</span>}
      </header>
      <div className="p-5 flex-1 overflow-y-auto">{children}</div>
    </section>
  );
}
function KpiCard({ label, value, sub, loading }: { label: string; value: string; sub?: string; loading?: boolean }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4 overflow-hidden">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">{label}</div>
      <div className="mt-1.5 text-[20px] font-semibold text-slate-900 leading-tight truncate">
        {loading ? <span className="inline-block bg-slate-100 h-6 w-20 rounded animate-pulse" /> : value}
      </div>
      {sub && <div className="mt-1 text-[12px] text-slate-500 truncate">{sub}</div>}
    </div>
  );
}
function ListSkeleton() { return <div className="space-y-2">{Array.from({ length: 6 }).map((_, i) => <div key={i} className="h-20 bg-slate-50 rounded animate-pulse" />)}</div>; }
function RailSkeleton() { return <div className="space-y-3"><div className="h-16 bg-slate-50 rounded animate-pulse" /><div className="h-32 bg-slate-50 rounded animate-pulse" /></div>; }
