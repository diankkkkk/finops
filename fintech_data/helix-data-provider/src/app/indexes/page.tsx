"use client";

import { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { ArrowRight, Check, LineChart, Lock, Sparkles, Trash2 } from "lucide-react";
import { ModulePage } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { getPublishedIndexes, deletePublishedIndex, type PublishedIndex } from "@/lib/published-indexes";
import { formatRelativeTime } from "@/lib/format";
import { RequestLicenseModal } from "@/components/helix/request-license-modal";

type Filter = "all" | "licensed" | "available";

export default function IndexesPage() {
  const [indexes, setIndexes] = useState<PublishedIndex[]>([]);
  const [filter, setFilter] = useState<Filter>("all");
  useEffect(() => {
    setIndexes(getPublishedIndexes());
  }, []);

  const [requestFor, setRequestFor] = useState<PublishedIndex | null>(null);
  const refresh = () => setIndexes(getPublishedIndexes());

  const counts = useMemo(
    () => ({
      all: indexes.length,
      licensed: indexes.filter((i) => i.ownedByMe).length,
      available: indexes.filter((i) => !i.ownedByMe).length,
    }),
    [indexes],
  );
  const visible = useMemo(
    () =>
      filter === "licensed"
        ? indexes.filter((i) => i.ownedByMe)
        : filter === "available"
        ? indexes.filter((i) => !i.ownedByMe)
        : indexes,
    [indexes, filter],
  );

  return (
    <ModulePage
      breadcrumb={[{ label: "Indexes" }]}
      title="Indexes"
      blurb="Tradeable benchmarks built on the publisher's data — daily computed levels, constituents, and methodology docs. Licensed on AUM tracking (typically 3-5 bps), not flat subscription. Indexes are built via Index Builder; licensed ones surface inside Markets and Assets as benchmarks."
      toolbar={<WhyDatabricks sectionId="indexes-catalog" />}
    >
      <div className="mb-4 flex items-center justify-between gap-2 flex-wrap">
        <div className="inline-flex rounded-md border border-slate-200 bg-white p-0.5">
          <FilterTab label="All"        active={filter === "all"}        count={counts.all}       onClick={() => setFilter("all")} />
          <FilterTab label="Licensed"   active={filter === "licensed"}   count={counts.licensed}  onClick={() => setFilter("licensed")} />
          <FilterTab label="Available"  active={filter === "available"}  count={counts.available} onClick={() => setFilter("available")} />
        </div>
        <Link
          href="/index-builder"
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md text-[12.5px] font-semibold border border-violet-200 bg-violet-50 text-violet-700 hover:bg-violet-100"
        >
          <Sparkles className="h-3.5 w-3.5" />
          Open Index Builder
        </Link>
      </div>

      {visible.length === 0 ? (
        <EmptyState filter={filter} />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {visible.map((i) => (
            <IndexCard
              key={i.id}
              idx={i}
              onRequestLicense={() => setRequestFor(i)}
              onDelete={
                i.isSeed
                  ? undefined
                  : () => {
                      if (window.confirm(`Delete "${i.name}"? This removes the saved index from your local catalog.`)) {
                        deletePublishedIndex(i.id);
                        refresh();
                      }
                    }
              }
            />
          ))}
        </div>
      )}

      {requestFor && (
        <RequestLicenseModal
          idx={requestFor}
          onClose={() => {
            setRequestFor(null);
            refresh();
          }}
        />
      )}
    </ModulePage>
  );
}

function FilterTab({
  label,
  active,
  count,
  onClick,
}: {
  label: string;
  active: boolean;
  count: number;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`inline-flex items-center gap-2 px-3 py-1.5 rounded text-[12.5px] font-medium transition-colors ${
        active
          ? "bg-[color:var(--brand-topbar)] text-white shadow-sm"
          : "text-slate-600 hover:text-slate-900 hover:bg-slate-50"
      }`}
    >
      {label}
      <span
        className={`inline-flex items-center justify-center min-w-[20px] h-[18px] px-1.5 rounded-full text-[10.5px] font-semibold ${
          active ? "bg-white/20 text-white" : "bg-slate-100 text-slate-600"
        }`}
      >
        {count}
      </span>
    </button>
  );
}

function EmptyState({ filter }: { filter: Filter }) {
  const copy: Record<Filter, { title: string; body: string }> = {
    all: {
      title: "No indexes in the catalog",
      body: "Indexes appear here once they're published via the Index Builder.",
    },
    licensed: {
      title: "You haven't licensed any indexes yet",
      body: "Switch to Available to see what's licensable in the catalog, or build your own via the Index Builder.",
    },
    available: {
      title: "All indexes in the catalog are already licensed",
      body: "Nothing new to license. Build a fresh one via the Index Builder.",
    },
  };
  const c = copy[filter];
  return (
    <div className="rounded-md border border-dashed border-slate-300 bg-white p-10 text-center">
      <div className="inline-flex h-12 w-12 items-center justify-center rounded-full bg-violet-50 text-violet-700 mb-3">
        <LineChart className="h-6 w-6" />
      </div>
      <div className="text-[14px] font-semibold text-slate-900">{c.title}</div>
      <p className="mt-2 text-[12.5px] text-slate-600 max-w-lg mx-auto leading-relaxed">{c.body}</p>
    </div>
  );
}

function IndexCard({
  idx,
  onRequestLicense,
  onDelete,
}: {
  idx: PublishedIndex;
  onRequestLicense: () => void;
  /** Set on user-published (non-seed) indexes only. Seeds are baked
   *  into the build and can't be deleted from the UI. */
  onDelete?: () => void;
}) {
  const totalReturn = ((idx.currentLevel - idx.baseLevel) / idx.baseLevel) * 100;
  return (
    <div className="group relative bg-white border border-slate-200 rounded-md p-5 hover:border-[color:var(--brand-topbar)] hover:shadow-sm transition-all flex flex-col">
      {onDelete && (
        <button
          type="button"
          onClick={(e) => {
            // Don't let the click bubble to the surrounding Link.
            e.preventDefault();
            e.stopPropagation();
            onDelete();
          }}
          aria-label={`Delete ${idx.name}`}
          title={`Delete "${idx.name}"`}
          className="absolute top-2 right-2 inline-flex h-7 w-7 items-center justify-center rounded-md text-slate-400 hover:bg-rose-50 hover:text-rose-600 transition-colors z-10 opacity-0 group-hover:opacity-100 focus:opacity-100"
        >
          <Trash2 className="h-3.5 w-3.5" />
        </button>
      )}
      <Link href={`/indexes/${idx.id}`} className="block">
        {/* Status badge sits ABOVE the title so the index name gets the
            full card width — keeps long status labels like "SUBMITTED ·
            AWAITING APPROVAL" from squeezing the title down to "S&P …". */}
        <div className="mb-2">
          <TierBadge idx={idx} />
        </div>
        <div className="flex items-center gap-2 mb-2 min-w-0">
          <div className="h-8 w-8 rounded bg-violet-50 text-violet-700 inline-flex items-center justify-center shrink-0">
            <LineChart className="h-4 w-4" />
          </div>
          <h3 className="text-[14.5px] font-semibold text-slate-900 leading-snug min-w-0 break-words">
            {idx.name}
          </h3>
        </div>
        <div className="text-[11.5px] text-slate-500 mb-3">
          {idx.family} · {idx.universe} · {idx.constituentCount}/{idx.totalUniverse} constituents
          {!idx.isSeed && (
            <>
              {" · "}
              <span className="italic">Submitted {formatRelativeTime(idx.publishedAt)}</span>
            </>
          )}
        </div>

        <div className="grid grid-cols-2 gap-3 text-[12px] mb-3">
          <Stat label="Current level" value={`${idx.currentLevel.toFixed(1)} (+${totalReturn.toFixed(0)}%)`} tone="brand" />
          <Stat label="YTD" value={idx.ytdReturn} tone={idx.ytdReturn.startsWith("−") ? "down" : "up"} />
          <Stat label="Sharpe" value={idx.sharpeRatio} />
          <Stat label="Max DD" value={idx.maxDrawdown} tone="down" />
        </div>
      </Link>

      <div className="mt-auto pt-3 border-t border-slate-100 flex items-center justify-between gap-2">
        <span className="text-[11.5px] text-slate-500 truncate">
          ${idx.aumTrackingB.toFixed(1)}B AUM · {idx.etfCount} ETF{idx.etfCount === 1 ? "" : "s"}
        </span>
        {idx.ownedByMe ? (
          <Link
            href={`/indexes/${idx.id}`}
            className="inline-flex items-center gap-1 text-[11.5px] text-[color:var(--brand-topbar)] hover:underline"
          >
            Open <ArrowRight className="h-3 w-3" />
          </Link>
        ) : (
          <button
            type="button"
            onClick={onRequestLicense}
            className="inline-flex items-center gap-1 text-[11px] font-semibold px-2 py-1 rounded bg-blue-50 text-[color:var(--brand-topbar)] border border-blue-200 hover:bg-blue-100"
          >
            <Sparkles className="h-3 w-3" />
            License
          </button>
        )}
      </div>
    </div>
  );
}

function TierBadge({ idx }: { idx: PublishedIndex }) {
  if (idx.status === "Pending committee") {
    return <Badge tone="amber">Submitted · awaiting approval</Badge>;
  }
  if (idx.ownedByMe) {
    return (
      <Badge tone="emerald">
        <Check className="h-2.5 w-2.5" />
        Licensed
      </Badge>
    );
  }
  return (
    <Badge tone="amber">
      <Lock className="h-2.5 w-2.5" />
      License required
    </Badge>
  );
}

function Badge({ tone, children }: { tone: "emerald" | "amber"; children: React.ReactNode }) {
  const cls =
    tone === "emerald" ? "border-emerald-200 bg-emerald-50 text-emerald-700"
                       : "border-amber-200 bg-amber-50 text-amber-700";
  return (
    <span className={`inline-flex items-center gap-1 text-[10px] uppercase tracking-wide font-semibold px-1.5 py-[1px] rounded-full border shrink-0 ${cls}`}>
      {children}
    </span>
  );
}

function Stat({ label, value, tone }: { label: string; value: string; tone?: "brand" | "up" | "down" }) {
  const cls =
    tone === "brand" ? "text-[color:var(--brand-topbar)] font-semibold" :
    tone === "up"    ? "text-emerald-700 font-semibold" :
    tone === "down"  ? "text-rose-700 font-semibold" :
    "text-slate-900 font-semibold";
  return (
    <div>
      <div className="text-[10.5px] uppercase tracking-wide text-slate-500">{label}</div>
      <div className={`mt-0.5 font-mono tabular-nums ${cls}`}>{value}</div>
    </div>
  );
}

