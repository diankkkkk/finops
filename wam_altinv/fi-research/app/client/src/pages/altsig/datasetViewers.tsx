// Format-aware "Sample" viewers for the Datasets tab. Every dataset's live
// preview arrives as the same { schema, rows } shape from /api/datasets/:id/preview;
// we dispatch on the dataset's `kind` to render it in its NATIVE shape — social
// feed, news list, documents, semi-structured JSON, time-series, or geo tiles —
// rather than a generic row grid. The point: Databricks ingests + governs ALL of
// it, structured or not.
import {
  Badge,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  cn,
} from '@databricks/appkit-ui/react';
import {
  MessageCircle,
  Repeat2,
  ExternalLink,
  FileText,
  Braces,
  Satellite,
  Ship,
  FileSignature,
  MapPin,
  TrendingDown,
  TrendingUp,
} from 'lucide-react';
import { TimeSeries, toMs, fmtNum } from '../../charts';
import type { DatasetKind } from '../../data/datasets';
import type { DatasetPreview } from '../../lib/datasets';

type Fields = Record<string, string> | undefined;

// ── shared helpers ───────────────────────────────────────────────────────────
function colIndex(preview: DatasetPreview, name?: string): number {
  if (!name) return -1;
  return preview.schema.findIndex((c) => c.name.toLowerCase() === name.toLowerCase());
}
/** Resolve a logical viewer role → row value getter, via the dataset's `fields` map. */
function field(preview: DatasetPreview, fields: Fields, role: string, fallback?: string) {
  const name = fields?.[role] ?? fallback ?? role;
  const i = colIndex(preview, name);
  return (row: unknown[]) => (i >= 0 ? row[i] : undefined);
}
function s(v: unknown): string {
  return v == null ? '' : String(v);
}
function num(v: unknown): number {
  return Number(v ?? 0);
}
function fmtDate(v: unknown, withTime = false): string {
  if (v == null || v === '') return '';
  const d = new Date(String(v));
  if (Number.isNaN(d.getTime())) return String(v);
  return d.toLocaleDateString('en-US', {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  });
}
function initials(name: string): string {
  return name
    .replace(/[^A-Za-z. ]/g, '')
    .split(/[ .]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join('');
}

// sentiment / tone → chip color
function sentClasses(n: number): string {
  if (n <= -0.5) return 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900';
  if (n < 0) return 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900';
  if (n > 0.15) return 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900';
  return 'bg-muted text-muted-foreground ring-border';
}
function sentLabel(n: number): string {
  if (n <= -0.5) return `Bearish ${n.toFixed(2)}`;
  if (n < 0) return `Soft ${n.toFixed(2)}`;
  if (n > 0.15) return `Bullish +${n.toFixed(2)}`;
  return `Neutral ${n.toFixed(2)}`;
}
function toneClasses(tone: string): string {
  const t = tone.toLowerCase();
  if (t.includes('hostile') || t.includes('emergency') || t.includes('negative'))
    return 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900';
  if (t.includes('critical') || t.includes('high') || t.includes('watch'))
    return 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900';
  return 'bg-muted text-muted-foreground ring-border';
}

// ── social feed ────────────────────────────────────────────────────────────────
function SocialFeedViewer({ preview, fields }: { preview: DatasetPreview; fields: Fields }) {
  const author = field(preview, fields, 'author');
  const handle = field(preview, fields, 'handle', 'author_handle');
  const role = field(preview, fields, 'role');
  const platform = field(preview, fields, 'platform');
  const date = field(preview, fields, 'date', 'posted_at');
  const text = field(preview, fields, 'text');
  const sentiment = field(preview, fields, 'sentiment');
  const likes = field(preview, fields, 'engagement', 'likes');
  const reposts = field(preview, fields, 'reposts', 'reposts');

  return (
    <div className="space-y-3">
      {preview.rows.map((row, i) => {
        const sent = num(sentiment(row));
        return (
          <div key={i} className="rounded-lg border border-border p-3.5">
            <div className="flex items-start gap-3">
              <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-muted text-xs font-semibold text-foreground">
                {initials(s(author(row))) || '·'}
              </div>
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
                  <span className="text-sm font-semibold text-foreground">{s(author(row))}</span>
                  <span className="text-xs text-muted-foreground">{s(handle(row))}</span>
                  {role(row) != null && (
                    <Badge variant="outline" className="text-[10px]">{s(role(row))}</Badge>
                  )}
                  <span className="text-[11px] text-muted-foreground">· {s(platform(row))}</span>
                  <span className="ml-auto text-[11px] text-muted-foreground">{fmtDate(date(row), true)}</span>
                </div>
                <p className="mt-1.5 text-sm leading-relaxed text-foreground/90">{s(text(row))}</p>
                <div className="mt-2.5 flex items-center gap-4 text-[11px] text-muted-foreground">
                  <Badge className={cn('text-[10px] ring-1 ring-inset', sentClasses(sent))}>{sentLabel(sent)}</Badge>
                  <span className="inline-flex items-center gap-1">
                    <MessageCircle className="h-3.5 w-3.5" /> {num(likes(row)).toLocaleString()}
                  </span>
                  <span className="inline-flex items-center gap-1">
                    <Repeat2 className="h-3.5 w-3.5" /> {num(reposts(row)).toLocaleString()}
                  </span>
                </div>
              </div>
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ── news / media ───────────────────────────────────────────────────────────────
function NewsViewer({ preview, fields }: { preview: DatasetPreview; fields: Fields }) {
  const source = field(preview, fields, 'source');
  const headline = field(preview, fields, 'headline');
  const date = field(preview, fields, 'date', 'published_at');
  const snippet = field(preview, fields, 'snippet');
  const sentiment = field(preview, fields, 'sentiment');
  const topic = field(preview, fields, 'topic');
  const url = field(preview, fields, 'url');

  return (
    <div className="divide-y divide-border rounded-lg border border-border">
      {preview.rows.map((row, i) => {
        const sent = num(sentiment(row));
        return (
          <div key={i} className="p-3.5">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-foreground">{s(source(row))}</span>
              {topic(row) != null && <Badge variant="outline" className="text-[10px]">{s(topic(row))}</Badge>}
              <Badge className={cn('text-[10px] ring-1 ring-inset', sentClasses(sent))}>{sentLabel(sent)}</Badge>
              <span className="ml-auto text-[11px] text-muted-foreground">{fmtDate(date(row))}</span>
            </div>
            <p className="mt-1.5 text-sm font-medium leading-snug text-foreground">{s(headline(row))}</p>
            <p className="mt-1 line-clamp-2 text-xs leading-relaxed text-muted-foreground">{s(snippet(row))}</p>
            {url(row) != null && (
              <span className="mt-1.5 inline-flex items-center gap-1 text-[11px] text-muted-foreground/70">
                <ExternalLink className="h-3 w-3" /> {s(url(row))}
              </span>
            )}
          </div>
        );
      })}
    </div>
  );
}

// ── documents (ADs, lessor commentary, congressional, source docs) ──────────────
function DocumentsViewer({ preview, fields }: { preview: DatasetPreview; fields: Fields }) {
  const docType = field(preview, fields, 'doc_type');
  const title = field(preview, fields, 'title');
  const issuer = field(preview, fields, 'issuer');
  const subtitle = field(preview, fields, 'subtitle');
  const date = field(preview, fields, 'date');
  const excerpt = field(preview, fields, 'excerpt');
  const sentiment = field(preview, fields, 'sentiment');
  const url = field(preview, fields, 'url');
  const badge = field(preview, fields, 'badge');

  return (
    <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
      {preview.rows.map((row, i) => {
        const sentRaw = sentiment(row);
        const badgeText = badge(row) != null ? s(badge(row)) : s(docType(row));
        return (
          <div key={i} className="flex flex-col rounded-lg border border-border p-3.5">
            <div className="flex items-start justify-between gap-2">
              <span className="flex items-center gap-2">
                <FileSignature className="h-4 w-4 shrink-0 text-primary" />
                {badgeText && (
                  <Badge className={cn('text-[10px] ring-1 ring-inset', toneClasses(badgeText))}>{badgeText}</Badge>
                )}
              </span>
              <span className="text-[11px] text-muted-foreground">{fmtDate(date(row))}</span>
            </div>
            <p className="mt-2 text-sm font-medium leading-snug text-foreground">{s(title(row))}</p>
            <p className="mt-1 text-[11px] text-muted-foreground">
              {[s(issuer(row)), s(subtitle(row))].filter(Boolean).join(' · ')}
            </p>
            {excerpt(row) != null && s(excerpt(row)) && (
              <p className="mt-2 line-clamp-3 text-xs leading-relaxed text-muted-foreground">{s(excerpt(row))}</p>
            )}
            <div className="mt-auto flex items-center gap-3 pt-2">
              {sentRaw != null && (
                <Badge className={cn('text-[10px] ring-1 ring-inset', sentClasses(num(sentRaw)))}>{sentLabel(num(sentRaw))}</Badge>
              )}
              {url(row) != null && (
                <span className="inline-flex items-center gap-1 text-[11px] text-muted-foreground/70">
                  <ExternalLink className="h-3 w-3" /> {s(url(row))}
                </span>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ── semi-structured JSON (VARIANT payloads) ─────────────────────────────────────
function prettyJson(v: unknown): string {
  const raw = s(v);
  try {
    return JSON.stringify(JSON.parse(raw), null, 2);
  } catch {
    return raw;
  }
}
function JsonViewer({ preview, fields }: { preview: DatasetPreview; fields: Fields }) {
  const payload = field(preview, fields, 'payload');
  const title = field(preview, fields, 'title');
  const subtitle = field(preview, fields, 'subtitle');
  const date = field(preview, fields, 'date');

  return (
    <div className="space-y-3">
      <p className="flex items-center gap-1.5 text-[11px] text-muted-foreground">
        <Braces className="h-3.5 w-3.5" />
        Semi-structured <span className="font-mono">VARIANT</span> payload — schema-on-read, fully queryable in SQL.
      </p>
      {preview.rows.map((row, i) => (
        <div key={i} className="overflow-hidden rounded-lg border border-border">
          <div className="flex flex-wrap items-center gap-x-2 gap-y-1 border-b border-border bg-muted/40 px-3.5 py-2">
            <span className="text-sm font-semibold text-foreground">{s(title(row))}</span>
            {subtitle(row) != null && <span className="text-xs text-muted-foreground">→ {s(subtitle(row))}</span>}
            <span className="ml-auto text-[11px] text-muted-foreground">{fmtDate(date(row), true)}</span>
          </div>
          <pre className="overflow-x-auto bg-card px-3.5 py-3 font-mono text-[11px] leading-relaxed text-foreground/90">
            {prettyJson(payload(row))}
          </pre>
        </div>
      ))}
    </div>
  );
}

// ── time-series (compact sparkline + stats) ─────────────────────────────────────
function TimeSeriesViewer({ preview, fields }: { preview: DatasetPreview; fields: Fields }) {
  const dateGet = field(preview, fields, 'date', 'date_key');
  const valueName = fields?.value ?? 'value';
  const valueGet = field(preview, fields, 'value');

  const pts = preview.rows
    .map((row) => ({ t: toMs(s(dateGet(row))), v: num(valueGet(row)) }))
    .filter((p) => Number.isFinite(p.t))
    .sort((a, b) => a.t - b.t);

  if (pts.length === 0) return <p className="text-sm text-muted-foreground">No series points in the sample.</p>;

  const vals = pts.map((p) => p.v);
  const last = vals[vals.length - 1];
  const first = vals[0];
  const min = Math.min(...vals);
  const max = Math.max(...vals);
  const delta = last - first;
  const Trend = delta < 0 ? TrendingDown : TrendingUp;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <Badge variant="outline" className="text-[11px]">{valueName}</Badge>
        <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
          <Trend className={cn('h-3.5 w-3.5', delta < 0 ? 'text-rose-500' : 'text-emerald-500')} />
          latest <span className="font-semibold tabular-nums text-foreground">{fmtNum(last)}</span>
        </span>
        <span className="text-xs text-muted-foreground">min <span className="tabular-nums text-foreground">{fmtNum(min)}</span></span>
        <span className="text-xs text-muted-foreground">max <span className="tabular-nums text-foreground">{fmtNum(max)}</span></span>
        <span className="ml-auto text-[11px] text-muted-foreground">most recent {pts.length} observations</span>
      </div>
      <TimeSeries
        data={pts}
        series={[{ key: 'v', label: valueName, area: true }]}
        height={200}
        yFmt={fmtNum}
      />
    </div>
  );
}

// ── geo / imagery ────────────────────────────────────────────────────────────────
function GeoTile({ count, seed }: { count: number; seed: number }) {
  // Deterministic stylized "satellite tile": a terrain rect with `count` glyphs
  // scattered by a hash of the seed. Stands in for the volume blob (pixels live
  // in the UC volume; this is a representative thumbnail).
  const n = Math.min(count, 24);
  const dots = Array.from({ length: n }, (_, i) => {
    const h = Math.abs(Math.sin((seed + 1) * (i + 3) * 12.9898) * 43758.5453);
    const h2 = Math.abs(Math.sin((seed + 5) * (i + 7) * 78.233) * 12543.123);
    return { x: 8 + (h % 1) * 84, y: 10 + (h2 % 1) * 70 };
  });
  return (
    <svg viewBox="0 0 100 90" className="h-24 w-full rounded-md" preserveAspectRatio="none">
      <defs>
        <linearGradient id={`g${seed}`} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="#1f2937" />
          <stop offset="100%" stopColor="#0f172a" />
        </linearGradient>
      </defs>
      <rect width="100" height="90" fill={`url(#g${seed})`} />
      {Array.from({ length: 6 }).map((_, i) => (
        <line key={i} x1={(i + 1) * 14} y1="0" x2={(i + 1) * 14} y2="90" stroke="#334155" strokeWidth="0.3" />
      ))}
      {dots.map((d, i) => (
        <rect key={i} x={d.x} y={d.y} width="3.4" height="3.4" rx="0.6" fill="#fbbf24" opacity="0.92" />
      ))}
    </svg>
  );
}
function GeoViewer({ preview, fields }: { preview: DatasetPreview; fields: Fields }) {
  const facility = field(preview, fields, 'facility');
  const assetType = field(preview, fields, 'asset_type');
  const date = field(preview, fields, 'date', 'captured_at');
  const count = field(preview, fields, 'count', 'object_count');
  const detail = field(preview, fields, 'detail');
  const imageUri = field(preview, fields, 'image_uri');
  const lat = field(preview, fields, 'lat');
  const lon = field(preview, fields, 'lon');

  function assetIcon(t: string) {
    const x = t.toLowerCase();
    if (x.includes('ship') || x.includes('ais')) return Ship;
    if (x.includes('contract')) return FileText;
    return Satellite;
  }

  return (
    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
      {preview.rows.map((row, i) => {
        const c = Math.round(num(count(row)));
        const AssetIcon = assetIcon(s(assetType(row)));
        return (
          <div key={i} className="overflow-hidden rounded-lg border border-border">
            <div className="relative">
              <GeoTile count={c} seed={i + 1} />
              <span className="absolute right-1.5 top-1.5 rounded bg-black/55 px-1.5 py-0.5 text-[10px] font-semibold text-white">
                {c} detected
              </span>
            </div>
            <div className="p-3">
              <div className="flex items-center gap-1.5">
                <AssetIcon className="h-3.5 w-3.5 text-primary" />
                <span className="text-xs font-semibold text-foreground">{s(facility(row))}</span>
              </div>
              <p className="mt-1 line-clamp-2 text-[11px] leading-relaxed text-muted-foreground">{s(detail(row))}</p>
              <div className="mt-2 flex items-center justify-between text-[10px] text-muted-foreground">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3 w-3" /> {num(lat(row)).toFixed(3)}, {num(lon(row)).toFixed(3)}
                </span>
                <span>{fmtDate(date(row))}</span>
              </div>
              {imageUri(row) != null && (
                <p className="mt-1.5 truncate font-mono text-[10px] text-muted-foreground/70" title={s(imageUri(row))}>
                  {s(imageUri(row))}
                </p>
              )}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ── generic row grid (kind: 'table' + medallion tables) ─────────────────────────
function cellText(v: unknown): string {
  if (v == null) return '∅';
  const str = String(v);
  return str.length > 90 ? `${str.slice(0, 90)}…` : str;
}
function RowGridViewer({ preview }: { preview: DatasetPreview }) {
  return (
    <div className="overflow-auto rounded-lg border border-border" style={{ maxHeight: 460 }}>
      <Table>
        <TableHeader className="sticky top-0 z-10 bg-card">
          <TableRow>
            {preview.schema.map((c) => (
              <TableHead key={c.name} className="whitespace-nowrap">{c.name}</TableHead>
            ))}
          </TableRow>
        </TableHeader>
        <TableBody>
          {preview.rows.map((row, i) => (
            <TableRow key={i}>
              {preview.schema.map((c, j) => (
                <TableCell key={c.name} className="max-w-[280px] truncate align-top text-xs tabular-nums" title={String(row[j] ?? '')}>
                  {cellText(row[j])}
                </TableCell>
              ))}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

// ── dispatcher ───────────────────────────────────────────────────────────────────
export function SampleViewer({
  kind,
  preview,
  fields,
}: {
  kind?: DatasetKind;
  preview: DatasetPreview;
  fields?: Fields;
}) {
  switch (kind) {
    case 'social':
      return <SocialFeedViewer preview={preview} fields={fields} />;
    case 'news':
      return <NewsViewer preview={preview} fields={fields} />;
    case 'documents':
      return <DocumentsViewer preview={preview} fields={fields} />;
    case 'json':
      return <JsonViewer preview={preview} fields={fields} />;
    case 'timeseries':
      return <TimeSeriesViewer preview={preview} fields={fields} />;
    case 'geo':
      return <GeoViewer preview={preview} fields={fields} />;
    default:
      return <RowGridViewer preview={preview} />;
  }
}
