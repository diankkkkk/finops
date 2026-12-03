import { useMemo, useEffect, useState } from 'react';
import {
  Card,
  CardContent,
  Badge,
  Button,
  Checkbox,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  cn,
} from '@databricks/appkit-ui/react';
import {
  Database,
  ChevronRight,
  ArrowRight,
  ArrowLeft,
  CircleCheck,
  Target,
  ListChecks,
  Sparkles,
  TableProperties,
  Rows3,
  RefreshCw,
  Users,
  Newspaper,
  FileText,
  Braces,
  LineChart,
  Satellite,
  ShieldCheck,
  type LucideIcon,
} from 'lucide-react';
import {
  DATASETS,
  LAYER_ORDER,
  LAYER_BLURB,
  datasetsByLayer,
  getDataset,
  fqtn,
  type Dataset,
  type DatasetKind,
  type Layer,
} from '../../data/datasets';
import { fetchDatasetPreview, type DatasetPreview } from '../../lib/datasets';
import { SampleViewer } from './datasetViewers';

// Small per-kind indicator shown on feed cards so the catalog reads as "all sorts of data".
const KIND_ICON: Partial<Record<DatasetKind, LucideIcon>> = {
  social: Users,
  news: Newspaper,
  documents: FileText,
  json: Braces,
  timeseries: LineChart,
  geo: Satellite,
};
const KIND_LABEL: Partial<Record<DatasetKind, string>> = {
  social: 'Social',
  news: 'News',
  documents: 'Documents',
  json: 'Semi-structured',
  timeseries: 'Time series',
  geo: 'Imagery / geo',
};

// ── helpers ─────────────────────────────────────────────────────────────────
function fmtRows(n: number | null | undefined): string {
  if (n == null) return '—';
  return n.toLocaleString();
}

const LAYER_BADGE: Record<Layer, string> = {
  Feeds: 'bg-indigo-50 text-indigo-700 ring-indigo-200 dark:bg-indigo-950/40 dark:text-indigo-300 dark:ring-indigo-900',
  Bronze: 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900',
  Silver: 'bg-slate-100 text-slate-700 ring-slate-200 dark:bg-slate-800/60 dark:text-slate-300 dark:ring-slate-700',
  Gold: 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900',
};
const LAYER_ICON: Record<Layer, string> = {
  Feeds: 'text-indigo-600 dark:text-indigo-400',
  Bronze: 'text-amber-600 dark:text-amber-400',
  Silver: 'text-slate-500 dark:text-slate-400',
  Gold: 'text-emerald-600 dark:text-emerald-400',
};
// Label shown for each layer group (the 'Feeds' pseudo-layer reads as a feed catalog).
const LAYER_TITLE: Record<Layer, string> = {
  Feeds: 'Alt-Data Feeds',
  Bronze: 'Bronze',
  Silver: 'Silver',
  Gold: 'Gold',
};

// A feed is selectable for a Genie room only if it is Genie-accessible. The presenter
// picks the two champion feeds live per the run-of-show (Air-Travel Card Spend +
// Safety Sentiment / Social) — the pre-provisioned "FI Alt-Signal Explorer (Boeing)"
// space is tuned for that pair, so the room answers cleanly.
const isGenieRoomEligible = (d: Dataset) => d.layer === 'Feeds' && d.access.genie;

// ── access chips (Genie / MCP / REST) ─────────────────────────────────────────
function AccessChips({ d }: { d: Dataset }) {
  const items: Array<[string, boolean, string]> = [
    ['Genie', d.access.genie, 'bg-primary'],
    ['MCP', d.access.mcp, 'bg-primary'],
    ['REST', d.access.rest, 'bg-foreground'],
  ];
  return (
    <div className="flex items-center gap-3">
      {items.map(([label, on, dot]) => (
        <span key={label} className="inline-flex items-center gap-1.5 text-[11px]">
          <span className={cn('h-1.5 w-1.5 rounded-full', on ? dot : 'bg-zinc-300 dark:bg-zinc-600')} />
          <span className={on ? 'font-medium text-foreground' : 'text-muted-foreground/50'}>{label}</span>
        </span>
      ))}
    </div>
  );
}

function HealthLine({ d, count }: { d: Dataset; count?: number | null }) {
  return (
    <span className="inline-flex items-center gap-2 text-xs text-muted-foreground">
      <span className="tabular-nums">{fmtRows(count ?? d.rows)} rows</span>
      <span className="text-border">·</span>
      <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
        <CircleCheck className="h-3.5 w-3.5" /> {d.health}
      </span>
      <span className="text-border">·</span>
      <span>synced {d.synced}</span>
    </span>
  );
}

// ── dataset card ──────────────────────────────────────────────────────────────
function DatasetCard({
  d,
  onOpen,
  selectable = false,
  selected = false,
  onToggleSelect,
}: {
  d: Dataset;
  onOpen: (id: string) => void;
  selectable?: boolean;
  selected?: boolean;
  onToggleSelect?: (id: string) => void;
}) {
  return (
    <button
      onClick={() => onOpen(d.id)}
      className={cn(
        'group flex h-full flex-col rounded-xl border bg-card p-5 text-left transition-colors hover:border-primary/50 hover:bg-muted/30',
        selected ? 'border-primary ring-1 ring-primary/40' : 'border-border',
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <span className="flex items-center gap-2">
          {selectable && (
            <span
              role="checkbox"
              aria-checked={selected}
              onClick={(e) => {
                e.stopPropagation();
                onToggleSelect?.(d.id);
              }}
              className="flex items-center"
            >
              <Checkbox checked={selected} className="pointer-events-none" />
            </span>
          )}
          {(() => {
            const Icon = (d.kind && KIND_ICON[d.kind]) || Database;
            return <Icon className={cn('h-4 w-4', LAYER_ICON[d.layer])} />;
          })()}
          <span className="text-sm font-semibold text-foreground">{d.name}</span>
        </span>
        <Badge className={cn('shrink-0 text-[10px] ring-1 ring-inset', LAYER_BADGE[d.layer])}>{LAYER_TITLE[d.layer]}</Badge>
      </div>
      {d.kind && KIND_LABEL[d.kind] && (
        <span className="mt-1.5 inline-flex w-fit items-center gap-1 text-[10px] font-medium uppercase tracking-wide text-muted-foreground/70">
          {KIND_LABEL[d.kind]}
        </span>
      )}
      <p className="mt-2 line-clamp-3 flex-1 text-xs leading-relaxed text-muted-foreground">{d.summary}</p>
      <div className="mt-3 flex flex-wrap gap-1">
        {d.tags.slice(0, 4).map((t) => (
          <span key={t} className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
            {t}
          </span>
        ))}
      </div>
      <div className="mt-3">
        <AccessChips d={d} />
      </div>
      <div className="mt-4 flex items-center justify-between border-t border-border pt-3">
        <HealthLine d={d} />
        <ArrowRight className="h-4 w-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 group-hover:text-primary" />
      </div>
    </button>
  );
}

// ── "Create Genie Room" action bar ──────────────────────────────────────────────
// Shown only when the page supplies an onCreateGenieRoom handler. Lets the analyst
// pick Genie-ready feeds and spin up an embedded room without leaving the app.
function GenieRoomBar({
  selectedIds,
  onCreate,
}: {
  selectedIds: string[];
  onCreate: () => void;
}) {
  const count = selectedIds.length;
  return (
    <div className="mt-5 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-primary/30 bg-primary/5 p-4">
      <div className="flex items-start gap-3">
        <Sparkles className="mt-0.5 h-5 w-5 shrink-0 text-primary" />
        <div>
          <p className="text-sm font-semibold text-foreground">Explore these feeds ad-hoc in Genie</p>
          <p className="mt-0.5 max-w-2xl text-xs text-muted-foreground">
            Select the alt-data feeds you have access to and spin up a Genie room — ask questions in plain language,
            right here in the app. <span className="inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400"><ShieldCheck className="h-3 w-3" /> Governed by Unity Catalog</span>.
          </p>
        </div>
      </div>
      <div className="flex items-center gap-3">
        <span className="text-xs tabular-nums text-muted-foreground">
          {count} feed{count === 1 ? '' : 's'} selected
        </span>
        <Button size="sm" disabled={count === 0} onClick={onCreate}>
          <Sparkles className="mr-1.5 h-3.5 w-3.5" /> Create Genie Room
        </Button>
      </div>
    </div>
  );
}

// ── catalog grid ───────────────────────────────────────────────────────────────
function DatasetGrid({
  onOpen,
  selectable = false,
  selectedIds = [],
  onToggleSelect,
  onCreateRoom,
}: {
  onOpen: (id: string) => void;
  selectable?: boolean;
  selectedIds?: string[];
  onToggleSelect?: (id: string) => void;
  onCreateRoom?: () => void;
}) {
  const selectedSet = new Set(selectedIds);
  return (
    <div>
      <div className="flex items-end justify-between">
        <div>
          <h2 className="text-xl font-semibold tracking-tight text-foreground">Datasets</h2>
          <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
            Every dataset behind this engine, governed in Unity Catalog — from raw external alt-data feeds (social posts,
            news, customs records, satellite imagery) through the Bronze → Silver → Gold lineage to serving-ready signals.
            Structured or not, it is all queryable in SQL or Genie. Click in for the live schema and a native sample.
          </p>
        </div>
        <Badge variant="outline" className="shrink-0 text-[11px]">
          <Database className="mr-1 h-3 w-3" /> {DATASETS.length} datasets
        </Badge>
      </div>

      {selectable && onCreateRoom && <GenieRoomBar selectedIds={selectedIds} onCreate={onCreateRoom} />}

      {LAYER_ORDER.map((layer) => {
        const items = datasetsByLayer(layer);
        if (items.length === 0) return null;
        return (
          <div key={layer} className="mt-7">
            <div className="flex items-baseline gap-2">
              <Badge className={cn('text-[10px] ring-1 ring-inset', LAYER_BADGE[layer])}>{LAYER_TITLE[layer]}</Badge>
              <span className="text-xs text-muted-foreground">{LAYER_BLURB[layer]}</span>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
              {items.map((d) => {
                const eligible = selectable && isGenieRoomEligible(d);
                return (
                  <DatasetCard
                    key={d.id}
                    d={d}
                    onOpen={onOpen}
                    selectable={eligible}
                    selected={selectedSet.has(d.id)}
                    onToggleSelect={onToggleSelect}
                  />
                );
              })}
            </div>
          </div>
        );
      })}
    </div>
  );
}

// ── info card (Use Cases / Benefits / Features) ────────────────────────────────
function InfoCard({ title, icon: Icon, items }: { title: string; icon: typeof Target; items: string[] }) {
  return (
    <Card>
      <CardContent className="p-5">
        <h3 className="flex items-center gap-2 text-sm font-semibold text-foreground">
          <Icon className="h-4 w-4 text-primary" /> {title}
        </h3>
        <ul className="mt-3 space-y-2">
          {items.map((it) => (
            <li key={it} className="flex gap-2 text-xs leading-relaxed text-muted-foreground">
              <span className="mt-1.5 h-1 w-1 shrink-0 rounded-full bg-muted-foreground/50" />
              <span>{it}</span>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}

// ── live schema + sample ────────────────────────────────────────────────────────
function SchemaTab({ preview, loading }: { preview: DatasetPreview | null; loading: boolean }) {
  if (loading) return <Skeleton className="h-64 w-full rounded-lg" />;
  if (!preview) return null;
  return (
    <div className="overflow-auto rounded-lg border border-border" style={{ maxHeight: 460 }}>
      <Table>
        <TableHeader className="sticky top-0 z-10 bg-card">
          <TableRow>
            <TableHead className="w-1/2">Column</TableHead>
            <TableHead>Type</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {preview.schema.map((c) => (
            <TableRow key={c.name}>
              <TableCell className="font-medium text-foreground">{c.name}</TableCell>
              <TableCell className="font-mono text-xs uppercase text-muted-foreground">{c.type}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}

function SampleSection({ d, preview, loading }: { d: Dataset; preview: DatasetPreview | null; loading: boolean }) {
  if (loading) return <Skeleton className="h-64 w-full rounded-lg" />;
  if (!preview) return null;
  // Dispatches on the dataset's kind → native viewer (social / news / documents /
  // json / timeseries / geo), or the generic row grid for plain tables.
  return <SampleViewer kind={d.kind} preview={preview} fields={d.fields} />;
}

// ── dataset detail ──────────────────────────────────────────────────────────────
function DatasetDetail({ d, onBack }: { d: Dataset; onBack: () => void }) {
  const [preview, setPreview] = useState<DatasetPreview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let alive = true;
    setLoading(true);
    setError(null);
    setPreview(null);
    fetchDatasetPreview(d.id)
      .then((p) => alive && setPreview(p))
      .catch((e) => alive && setError((e as Error).message))
      .finally(() => alive && setLoading(false));
    return () => {
      alive = false;
    };
  }, [d.id]);

  return (
    <div>
      {/* Breadcrumb */}
      <button onClick={onBack} className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground">
        <ArrowLeft className="h-4 w-4" />
        Datasets
        <ChevronRight className="h-3.5 w-3.5" />
        <span className="text-foreground">{d.name}</span>
      </button>

      {/* Title + meta */}
      <div className="mt-4 flex items-start gap-3">
        <div className={cn('flex h-11 w-11 items-center justify-center rounded-lg bg-muted', LAYER_ICON[d.layer])}>
          <Database className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">{d.name}</h2>
            <Badge className={cn('text-[10px] ring-1 ring-inset', LAYER_BADGE[d.layer])}>{d.layer}</Badge>
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted-foreground">{d.description}</p>
          <code className="mt-2 inline-block rounded bg-muted px-2 py-0.5 font-mono text-[11px] text-muted-foreground">
            {fqtn(d)}
          </code>
        </div>
      </div>

      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 border-y border-border py-3">
        <span className="flex flex-wrap gap-1">
          {d.tags.map((t) => (
            <span key={t} className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
              {t}
            </span>
          ))}
        </span>
        <span className="text-xs text-muted-foreground">
          Source: <span className="font-medium text-foreground">{d.source}</span>
        </span>
        <HealthLine d={d} count={preview?.rowCount} />
        <AccessChips d={d} />
      </div>

      {/* Use Cases / Benefits / Features */}
      <div className="mt-6 grid grid-cols-1 gap-5 lg:grid-cols-3">
        <InfoCard title="Use Cases" icon={Target} items={d.useCases} />
        <InfoCard title="Benefits" icon={Sparkles} items={d.benefits} />
        <InfoCard title="Features" icon={ListChecks} items={d.features} />
      </div>

      {/* Live schema + sample */}
      <Card className="mt-6">
        <CardContent className="p-5">
          <Tabs defaultValue="sample">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <TabsList>
                <TabsTrigger value="sample">
                  <Rows3 className="mr-1.5 h-3.5 w-3.5" /> Sample
                </TabsTrigger>
                <TabsTrigger value="schema">
                  <TableProperties className="mr-1.5 h-3.5 w-3.5" /> Schema
                </TabsTrigger>
              </TabsList>
              <span className="inline-flex items-center gap-1.5 text-[11px] text-muted-foreground">
                {loading ? (
                  <>
                    <RefreshCw className="h-3 w-3 animate-spin" /> Querying warehouse…
                  </>
                ) : error ? (
                  <span className="text-amber-600 dark:text-amber-400">Live preview unavailable</span>
                ) : (
                  <>
                    <CircleCheck className="h-3 w-3 text-emerald-600 dark:text-emerald-400" />
                    Live from warehouse · {preview?.schema.length ?? 0} columns
                  </>
                )}
              </span>
            </div>

            {error && (
              <p className="mt-4 rounded-md bg-amber-50 p-3 text-xs text-amber-800 dark:bg-amber-950/30 dark:text-amber-200">
                Couldn’t load a live preview ({error}). The schema and sample query the warehouse directly — try again in a moment.
              </p>
            )}

            <TabsContent value="sample" className="mt-4">
              <SampleSection d={d} preview={preview} loading={loading} />
            </TabsContent>
            <TabsContent value="schema" className="mt-4">
              <SchemaTab preview={preview} loading={loading} />
            </TabsContent>
          </Tabs>
        </CardContent>
      </Card>
    </div>
  );
}

// ── tab entry point ─────────────────────────────────────────────────────────────
export function DatasetsTab({
  onCreateGenieRoom,
}: {
  // When provided, the grid shows the "Create Genie Room" flow; the handler
  // receives the selected datasets so the page can reveal an embedded room.
  onCreateGenieRoom?: (datasets: Dataset[]) => void;
} = {}) {
  const [selected, setSelected] = useState<string | null>(null);
  // Start empty — the presenter selects the champion feeds live (see run-of-show).
  const [roomIds, setRoomIds] = useState<string[]>([]);

  const toggleRoom = (id: string) =>
    setRoomIds((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));

  const selectedRoomDatasets = useMemo(
    () => roomIds.map((id) => getDataset(id)).filter((x): x is Dataset => Boolean(x)),
    [roomIds],
  );

  const d = selected ? getDataset(selected) : undefined;
  if (d) return <DatasetDetail d={d} onBack={() => setSelected(null)} />;

  return (
    <DatasetGrid
      onOpen={setSelected}
      selectable={Boolean(onCreateGenieRoom)}
      selectedIds={roomIds}
      onToggleSelect={toggleRoom}
      onCreateRoom={onCreateGenieRoom ? () => onCreateGenieRoom(selectedRoomDatasets) : undefined}
    />
  );
}
