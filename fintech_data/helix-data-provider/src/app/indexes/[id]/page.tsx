"use client";

import { use, useEffect, useState } from "react";
import Link from "next/link";
import { ArrowLeft, ArrowRight, CalendarDays, ExternalLink, FileText, LineChart, Users } from "lucide-react";
import { ModulePage } from "@/components/helix/module-page";
import { getPublishedIndex, type PublishedIndex } from "@/lib/published-indexes";
import { formatRelativeTime } from "@/lib/format";

export default function IndexDetailPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = use(params);
  // localStorage read needs to be client-side, so we fetch in useEffect.
  const [idx, setIdx] = useState<PublishedIndex | undefined>(undefined);
  const [loaded, setLoaded] = useState(false);
  useEffect(() => {
    setIdx(getPublishedIndex(id));
    setLoaded(true);
  }, [id]);

  if (!loaded) {
    return (
      <ModulePage breadcrumb={[{ label: "Indexes", href: "/indexes" }, { label: "…" }]} title="Loading…">
        <div className="text-[13px] text-slate-500">Loading index details…</div>
      </ModulePage>
    );
  }

  if (!idx) {
    return (
      <ModulePage
        breadcrumb={[{ label: "Indexes", href: "/indexes" }, { label: "Not found" }]}
        title="Index not found"
        blurb="That index doesn't exist (yet). Publish one via the Index Builder."
      >
        <Link href="/indexes" className="inline-flex items-center gap-1 text-[12.5px] text-[color:var(--brand-topbar)] hover:underline">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Indexes
        </Link>
      </ModulePage>
    );
  }

  const totalReturn = ((idx.currentLevel - idx.baseLevel) / idx.baseLevel) * 100;
  return (
    <ModulePage
      breadcrumb={[{ label: "Indexes", href: "/indexes" }, { label: idx.name }]}
      title={idx.name}
      blurb={`${idx.family} · ${idx.universe} · ${idx.constituentCount} of ${idx.totalUniverse} constituents · Methodology ${idx.methodologyVersion}`}
    >
      {!idx.isSeed && (
        <div className="-mt-2 mb-4 text-[12px] text-slate-500 italic">
          Submitted {formatRelativeTime(idx.publishedAt)} · status: {idx.status}
        </div>
      )}
      {idx.description && (
        <div className="mb-5 rounded-md border border-slate-200 bg-slate-50 px-4 py-3 text-[12.5px] text-slate-700 leading-snug">
          {idx.description}
        </div>
      )}
      {/* KPI strip */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mb-6">
        <Kpi label="Current level" value={`${idx.currentLevel.toFixed(2)}`} sub={`(+${totalReturn.toFixed(0)}% since inception)`} tone="brand" />
        <Kpi label="YTD" value={idx.ytdReturn} />
        <Kpi label="Sharpe" value={idx.sharpeRatio} />
        <Kpi label="Max drawdown" value={idx.maxDrawdown} />
        <Kpi label="Tracking error" value={idx.trackingError} sub="vs benchmark" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        {/* Methodology + Schedule */}
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-md p-5">
          <h2 className="text-[14px] font-semibold text-slate-900 mb-3">Methodology</h2>
          <dl className="space-y-2">
            <Row label="Universe"     value={idx.universe} />
            <Row label="Combination"  value={idx.combination} />
            <Row label="Factors"      value={idx.factors.join(", ")} />
            <Row label="Rebalance"    value={idx.rebalance} />
            <Row label="Inception"    value={idx.inceptionDate} mono />
            <Row label="Published"    value={new Date(idx.publishedAt).toLocaleDateString()} mono />
            <Row label="Version"      value={idx.methodologyVersion} mono />
            <Row
              label="Status"
              value={idx.status === "Pending committee" ? "Submitted · awaiting approval" : idx.status}
            />
          </dl>
        </div>

        {/* Licensing panel */}
        <div className="bg-white border border-slate-200 rounded-md p-5">
          <h2 className="text-[14px] font-semibold text-slate-900 mb-3">Licensing</h2>
          <dl className="space-y-2 text-[12.5px]">
            <Row label="Tier"          value={idx.licenseTier} />
            <Row label="ETF AUM"       value={`$${idx.aumTrackingB.toFixed(1)}B`} mono />
            <Row label="ETF count"     value={`${idx.etfCount} licensee${idx.etfCount === 1 ? "" : "s"}`} />
            <Row label="Fee structure" value="3-5 bps AUM-based" />
          </dl>
          <div className="mt-3 pt-3 border-t border-slate-100 text-[11.5px] text-slate-500 leading-snug">
            Daily-calculation feed contingent on an ongoing factor-data license. Without the feed the index can't be computed.
          </div>
        </div>
      </div>

      {/* Constituent placeholder + methodology doc + open-in-workbench */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5 mt-5">
        <div className="lg:col-span-2 bg-white border border-slate-200 rounded-md p-5">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-[14px] font-semibold text-slate-900">Constituents</h2>
            <span className="text-[11.5px] text-slate-500">
              {idx.constituentCount} of {idx.totalUniverse} · Updated semi-annually
            </span>
          </div>
          <div className="rounded border border-dashed border-slate-300 bg-slate-50/60 p-5 text-center text-[12.5px] text-slate-500 leading-relaxed">
            Constituent + weight table renders here. In production this is the live daily Delta-table read; subscribers consume the same data via Delta Sharing.
            <div className="mt-3">
              <Link
                href={`/workbench?sql=${encodeURIComponent(`-- Constituent view for ${idx.name}\nSELECT ticker, weight_pct, sector, inclusion_date\nFROM ${idx.id.replace(/-/g, "_")}_constituents\nORDER BY weight_pct DESC\nLIMIT 50;`)}`}
                className="inline-flex items-center gap-1 text-[12px] text-[color:var(--brand-topbar)] hover:underline"
              >
                Open constituent SQL in Workbench
                <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
          </div>
        </div>

        <div className="bg-white border border-slate-200 rounded-md p-5 space-y-3">
          <h2 className="text-[14px] font-semibold text-slate-900">Artifacts</h2>
          <Artifact icon={FileText} label="Methodology document" sub={`${idx.methodologyVersion} · PDF`} />
          <Artifact icon={CalendarDays} label="Rebalance schedule" sub={idx.rebalance} />
          <Artifact icon={Users} label="Licensee list" sub={`${idx.etfCount} ETF${idx.etfCount === 1 ? "" : "s"} · Internal`} />
          <Artifact icon={LineChart} label="Daily-level feed" sub="Delta Sharing · Iceberg REST" />
        </div>
      </div>

      <div className="mt-6">
        <Link
          href="/indexes"
          className="inline-flex items-center gap-1 text-[12.5px] text-slate-600 hover:text-slate-900"
        >
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Indexes
        </Link>
      </div>
    </ModulePage>
  );
}

function Kpi({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "brand" }) {
  const cls = tone === "brand" ? "text-[color:var(--brand-topbar)]" : "text-slate-900";
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4">
      <div className="text-[11px] uppercase tracking-wide font-semibold text-slate-500">{label}</div>
      <div className={`mt-1.5 text-[20px] font-semibold font-mono tabular-nums ${cls}`}>{value}</div>
      {sub && <div className="text-[11px] text-slate-500 mt-0.5">{sub}</div>}
    </div>
  );
}

function Row({ label, value, mono }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex items-baseline gap-3 text-[12.5px]">
      <div className="text-slate-500 w-28 shrink-0">{label}</div>
      <div className={`flex-1 text-slate-800 ${mono ? "font-mono tabular-nums" : ""}`}>{value}</div>
    </div>
  );
}

type IconFC = typeof FileText;
function Artifact({ icon: Icon, label, sub }: { icon: IconFC; label: string; sub: string }) {
  return (
    <button type="button" className="w-full text-left flex items-center gap-2 px-2 py-1.5 rounded hover:bg-slate-50">
      <Icon className="h-3.5 w-3.5 text-slate-500 shrink-0" />
      <span className="min-w-0 flex-1">
        <span className="block text-[12.5px] font-medium text-slate-900 truncate">{label}</span>
        <span className="block text-[10.5px] text-slate-500 truncate">{sub}</span>
      </span>
      <ArrowRight className="h-3 w-3 text-slate-400 shrink-0" />
    </button>
  );
}
