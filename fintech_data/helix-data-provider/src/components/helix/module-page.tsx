import Link from "next/link";
import { ChevronRight } from "lucide-react";
import { ReactNode } from "react";
import { BrandedText } from "@/components/helix/branded-text";

export function ModulePage({
  breadcrumb,
  title,
  blurb,
  toolbar,
  children,
  /** Surfaces with their own bottom UI (chat input, persistent toolbar)
   *  don't need the page-level pb-12 footer. Set `dense` to tighten it. */
  dense = false,
}: {
  breadcrumb: { label: string; href?: string }[];
  title: ReactNode;
  blurb?: string;
  toolbar?: ReactNode;
  children: ReactNode;
  dense?: boolean;
}) {
  return (
    <div className={`px-10 pt-6 h-full flex flex-col ${dense ? "pb-3" : "pb-12"}`}>
      <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3">
        {breadcrumb.map((b, i) => (
          <span key={i} className="flex items-center gap-1">
            {b.href ? (
              <Link href={b.href} className="hover:text-slate-900">
                <BrandedText>{b.label}</BrandedText>
              </Link>
            ) : (
              <span className="text-slate-900 font-medium">
                <BrandedText>{b.label}</BrandedText>
              </span>
            )}
            {i < breadcrumb.length - 1 && <ChevronRight className="h-3 w-3" />}
          </span>
        ))}
      </nav>

      <div className="mb-6">
        <div className="flex items-center justify-between gap-4 mb-1">
          <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">
            <BrandedText>{title}</BrandedText>
          </h1>
          {toolbar && <div className="flex items-center gap-2 shrink-0">{toolbar}</div>}
        </div>
        {blurb && (
          <p className="text-[13px] text-slate-600">
            <BrandedText>{blurb}</BrandedText>
          </p>
        )}
      </div>

      <div className="flex-1 min-h-0">{children}</div>
    </div>
  );
}

/** Small reusable KPI tile. */
export function KpiTile({
  label,
  value,
  delta,
  deltaTone = "neutral",
  sub,
}: {
  label: string;
  value: string;
  delta?: string;
  deltaTone?: "up" | "down" | "neutral";
  sub?: ReactNode;
}) {
  const toneClasses =
    deltaTone === "up"
      ? "text-emerald-700 bg-emerald-50"
      : deltaTone === "down"
      ? "text-rose-700 bg-rose-50"
      : "text-slate-600 bg-slate-100";
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4 overflow-hidden">
      <div className="text-[11px] font-semibold uppercase tracking-wide text-slate-500">
        {label}
      </div>
      {/* Value + delta row. flex-wrap lets the delta pill drop to a new
          line when the value (e.g., "$50.00M") leaves no horizontal
          room. overflow-hidden on the tile prevents any stray content
          from spilling into the neighbor tile. */}
      <div className="mt-1.5 flex items-end gap-2 flex-wrap min-w-0">
        <div className="text-[28px] font-semibold text-slate-900 leading-none break-all">
          {value}
        </div>
        {delta && (
          <span
            className={`text-[11px] font-medium px-1.5 py-0.5 rounded whitespace-nowrap ${toneClasses}`}
          >
            {delta}
          </span>
        )}
      </div>
      {sub && <div className="mt-1 text-[12px] text-slate-500">{sub}</div>}
    </div>
  );
}

/** Section card used to wrap content blocks on mock pages. */
export function SectionCard({
  title,
  subtitle,
  action,
  children,
}: {
  title?: ReactNode;
  subtitle?: ReactNode;
  action?: ReactNode;
  children: ReactNode;
}) {
  const hasHeader = title || subtitle || action;
  return (
    <section className="bg-white border border-slate-200 rounded-md">
      {hasHeader ? (
        <header className="flex items-start justify-between gap-3 px-5 py-3 border-b border-slate-100">
          <div className="min-w-0">
            {title ? <h2 className="text-[14px] font-semibold text-slate-900">{title}</h2> : null}
            {subtitle ? <p className="mt-0.5 text-[11.5px] text-slate-500">{subtitle}</p> : null}
          </div>
          {action ? <div className="shrink-0">{action}</div> : null}
        </header>
      ) : null}
      <div className="p-5">{children}</div>
    </section>
  );
}

/** Polished mini area sparkline with gradient fill + "30d trend" label.
 *  Used at the bottom of Worth-Your-Time-style content cards on the
 *  home page. Tone drives both the stroke color and the gradient
 *  shading — emerald for "up", rose for "down", slate for "neutral".
 *  The label sits below the chart so the squiggle reads as a real
 *  mini-chart, not decoration. */
export function MiniSparkline({
  points,
  tone = "neutral",
  label = "30d trend",
}: {
  points: number[];
  tone?: "up" | "down" | "neutral";
  label?: string;
}) {
  const w = 140;
  const h = 32;
  // Leave a 2px breathing margin top/bottom so the stroke doesn't clip.
  const pad = 2;
  const inner = h - pad * 2;
  const min = Math.min(...points);
  const max = Math.max(...points);
  const range = max - min || 1;
  const linePts = points.map((p, i) => {
    const x = (i / (points.length - 1)) * w;
    const y = pad + (inner - ((p - min) / range) * inner);
    return { x, y };
  });
  const lineD = linePts
    .map((pt, i) => `${i === 0 ? "M" : "L"}${pt.x.toFixed(1)},${pt.y.toFixed(1)}`)
    .join(" ");
  // Close the path at the bottom for the gradient fill underneath.
  const areaD = `${lineD} L${w.toFixed(1)},${h.toFixed(1)} L0,${h.toFixed(1)} Z`;

  const stroke =
    tone === "up" ? "#10b981" : tone === "down" ? "#f43f5e" : "#64748b";
  const fillFrom =
    tone === "up" ? "#10b981" : tone === "down" ? "#f43f5e" : "#64748b";
  const labelTone =
    tone === "up" ? "text-emerald-700" : tone === "down" ? "text-rose-700" : "text-slate-500";
  // Stable per-data unique gradient id. SVG ids resolve document-wide,
  // so two sparklines on the same page sharing an id would both pull
  // from whichever def renders first. Hashing the data series gives us
  // a deterministic id without needing a client-only hook (this
  // component must stay usable from server-rendered pages).
  const seed = points.reduce((acc, p) => (acc * 31 + Math.round(p * 100)) | 0, 7);
  const gradId = `helix-spark-${tone}-${(seed >>> 0).toString(36)}`;

  // Endpoint dot for visual anchoring — last data point of the series.
  const last = linePts[linePts.length - 1];

  return (
    <div className="mt-2 inline-flex items-center gap-2">
      <svg width={w} height={h} viewBox={`0 0 ${w} ${h}`} className="shrink-0 overflow-visible">
        <defs>
          <linearGradient id={gradId} x1="0" y1="0" x2="0" y2="1">
            <stop offset="0%" stopColor={fillFrom} stopOpacity={0.22} />
            <stop offset="100%" stopColor={fillFrom} stopOpacity={0.02} />
          </linearGradient>
        </defs>
        <path d={areaD} fill={`url(#${gradId})`} />
        <path d={lineD} fill="none" stroke={stroke} strokeWidth={1.5} strokeLinecap="round" strokeLinejoin="round" />
        {last && <circle cx={last.x} cy={last.y} r={2} fill={stroke} />}
      </svg>
      <span className={`text-[9.5px] uppercase tracking-wide font-semibold ${labelTone}`}>
        {label}
      </span>
    </div>
  );
}
