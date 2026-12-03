import { useEffect, useMemo, useState } from 'react';
import {
  useAnalyticsQuery,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Input,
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
  Sparkles,
  BadgeCheck,
  Search,
  Target,
  TrendingUp,
  Bookmark,
  BookmarkCheck,
  Plane,
  Boxes,
  ShieldAlert,
  Newspaper,
  Fuel,
  ClipboardList,
  Database,
  AlertTriangle,
  Radar,
  LineChart,
  FileCode2,
  ExternalLink,
} from 'lucide-react';
import { ArchitectureBar } from '../../components/ArchitectureBar';
import { DatasetsTab } from './DatasetsTab';
import { GenieRoomTab } from './GenieRoomTab';
import type { Dataset } from '../../data/datasets';
import { AgentRun } from '../../components/AgentRun';
import { TimeSeries, ScatterPlot, BA_EVENTS, fmtBps, fmtNum, toMs } from '../../charts';
import { SCREENS } from '../../data/screens';
import { ASSET_LINKS } from '../../lib/assets';
import { listSavedExperiments, saveExperiment } from '../../lib/appstate';
import { rankBySimilarity, profileText } from '../../lib/modelSimilarity';

const SCREEN = SCREENS.find((s) => s.id === 'altsig')!;

// ── formatters ────────────────────────────────────────────────────────────────
const n = (v: unknown) => Number(v ?? 0);
const f2 = (v: unknown) => n(v).toFixed(2);
const f3 = (v: unknown) => n(v).toFixed(3);
const pct1 = (v: unknown) => `${n(v).toFixed(1)}%`;

// ARRAY<STRING> columns come back from the analytics result either as a real
// array or as a JSON-ish string (e.g. `["universe:IG","nlp:on"]`); coerce both
// and strip stray brackets/quotes. The nlp:* tag is dropped — the on/off A/B is
// no longer part of the story.
function asTags(v: unknown): string[] {
  let parts: string[];
  if (Array.isArray(v)) {
    parts = v.map(String);
  } else if (typeof v === 'string') {
    const s = v.trim();
    if (s.startsWith('[')) {
      try {
        const parsed = JSON.parse(s);
        parts = Array.isArray(parsed) ? parsed.map(String) : [];
      } catch {
        parts = s.replace(/^\[|\]$/g, '').split(',');
      }
    } else {
      parts = s.split(',');
    }
  } else {
    return [];
  }
  return parts
    .map((t) => t.trim().replace(/^["'\[\]]+|["'\[\]]+$/g, ''))
    .filter(Boolean)
    .filter((t) => !t.startsWith('nlp:'));
}

// The research-memory summary bakes in "AltSig/NLP ON/OFF" from the source
// table; strip it for display so the NLP A/B doesn't leak into the card text.
const cleanSummary = (v: unknown) =>
  String(v ?? '').replace(/,?\s*AltSig\/NLP (?:ON|OFF)\./i, '.');

function sharpeColor(s: number) {
  if (s >= 0.85) return 'text-emerald-600 dark:text-emerald-400';
  if (s >= 0.7) return 'text-amber-600 dark:text-amber-400';
  return 'text-rose-600 dark:text-rose-400';
}
function sharpeBg(s: number) {
  if (s >= 0.85) return 'bg-emerald-500';
  if (s >= 0.7) return 'bg-amber-500';
  return 'bg-rose-400';
}

export function AltSignalEnginePage() {
  const Icon = SCREEN.icon;
  const [selected, setSelected] = useState<string | null>(null);
  // Similarity-search query, lifted so the search bar can live in the wider
  // column above the grid while the results + "similar to champion" chip stay
  // in the Research Memory sidebar.
  const [memQuery, setMemQuery] = useState('');
  // Top-level tab (controlled so the Datasets tab can spin up + jump to a Genie room).
  const [tab, setTab] = useState('engine');
  const [roomDatasets, setRoomDatasets] = useState<Dataset[] | null>(null);

  const createGenieRoom = (datasets: Dataset[]) => {
    setRoomDatasets(datasets);
    setTab('genie-rooms');
  };

  return (
    <div className="mx-auto max-w-[1400px] px-8 py-8">
      {/* Header */}
      <div className="flex items-center gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-lg bg-muted text-foreground">
          <Icon className="h-5 w-5" />
        </div>
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-foreground">{SCREEN.title}</h1>
          <p className="text-sm italic text-muted-foreground">{SCREEN.subtitle}</p>
        </div>
      </div>
      <div className="mt-5">
        <ArchitectureBar chips={SCREEN.arch} />
      </div>

      {/* Signal Engine ↔ Datasets ↔ Genie Rooms tabs */}
      <Tabs value={tab} onValueChange={setTab} className="mt-6">
        <TabsList>
          <TabsTrigger value="engine">
            <LineChart className="mr-1.5 h-3.5 w-3.5" /> Signal Engine
          </TabsTrigger>
          <TabsTrigger value="datasets">
            <Database className="mr-1.5 h-3.5 w-3.5" /> Datasets
          </TabsTrigger>
          {roomDatasets && (
            <TabsTrigger value="genie-rooms">
              <Sparkles className="mr-1.5 h-3.5 w-3.5" /> Genie Rooms
            </TabsTrigger>
          )}
        </TabsList>

        <TabsContent value="engine" className="mt-6">
          {/* Recommendation banner + Explain (agent) */}
          <RecommendationBanner />

          {/* Backtest equity curve + Sharpe/turnover frontier */}
          <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-2">
            <EquityCurveCard />
            <FrontierScatterCard selected={selected} onSelect={setSelected} />
          </div>

          {/* Main: full-width similarity search → research memory (results) + experiment grid.
              The search bar spans both columns so the two cards below stay top- and
              bottom-aligned (equal height, same start Y). */}
          <div className="mt-6">
            <MemorySearchBar value={memQuery} onChange={setMemQuery} />
            <div className="mt-4 grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
              <div className="lg:col-span-4 xl:col-span-3">
                <ResearchMemory selected={selected} onSelect={setSelected} query={memQuery} onQueryChange={setMemQuery} />
              </div>
              <div className="lg:col-span-8 xl:col-span-9">
                <ExperimentGrid selected={selected} onSelect={setSelected} query={memQuery} />
              </div>
            </div>
          </div>

          {/* Boeing alternative data (Master Plan 2.0 · P3 + 3.0 lead overlay) */}
          <BoeingAltData />
        </TabsContent>

        <TabsContent value="datasets" className="mt-6">
          <DatasetsTab onCreateGenieRoom={createGenieRoom} />
        </TabsContent>

        {roomDatasets && (
          <TabsContent value="genie-rooms" className="mt-6">
            <GenieRoomTab datasets={roomDatasets} onBack={() => setTab('datasets')} />
          </TabsContent>
        )}
      </Tabs>
    </div>
  );
}

// ── Recommendation banner ──────────────────────────────────────────────────────
function RecommendationBanner() {
  const { data, loading } = useAnalyticsQuery('recommendation_explain');
  const r = data?.[0];

  if (loading) return <Skeleton className="mt-6 h-28 w-full rounded-xl" />;
  if (!r) return null;

  return (
    <Card className="mt-6 border-primary/30 bg-primary/[0.03]">
      <CardContent className="p-5">
        <div className="flex flex-wrap items-center justify-between gap-x-6 gap-y-2">
          <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
            <div className="flex items-center gap-2">
              <BadgeCheck className="h-5 w-5 text-emerald-600 dark:text-emerald-400" />
              <span className="text-sm font-semibold text-foreground">Champion model · {r.run_id}</span>
              <Badge className="bg-emerald-50 text-emerald-700 ring-1 ring-inset ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900">
                Certified
              </Badge>
            </div>
            <span className="text-sm text-muted-foreground">
              {r.universe} · {r.lookback_days}d · {r.objective}
            </span>
          </div>
          {/* "It's your own Python" — link straight to the training notebook + the
              registered UC model so the desk sees there's no black box underneath. */}
          <div className="flex items-center gap-2">
            <a
              href={ASSET_LINKS.championNotebook}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background/70 px-2.5 py-1.5 text-xs font-medium text-foreground transition-colors hover:border-primary/40 hover:text-primary"
            >
              <FileCode2 className="h-3.5 w-3.5" /> View the notebook
              <ExternalLink className="h-3 w-3 text-muted-foreground" />
            </a>
            <a
              href={ASSET_LINKS.ucModel}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1.5 rounded-md border border-border bg-background/70 px-2.5 py-1.5 text-xs font-medium text-foreground transition-colors hover:border-primary/40 hover:text-primary"
            >
              <BadgeCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" /> Champion in UC
              <ExternalLink className="h-3 w-3 text-muted-foreground" />
            </a>
          </div>
        </div>

        <div className="mt-4 grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Metric label="Sharpe" value={f3(r.sharpe)} accent={sharpeColor(n(r.sharpe))} />
          <Metric label="Turnover" value={pct1(r.turnover_pct)} />
          <Metric label="Information ratio" value={f3(r.information_ratio)} />
          <Metric label="Max drawdown" value={f2(r.max_drawdown)} />
        </div>

        {/* "Your models, your secret sauce" — directly answers the head-of-Quant
            pushback ("why change anything?"). We don't touch the strategy; we run + compare it. */}
        <p className="mt-3 flex items-start gap-2 rounded-md border border-border bg-background/60 p-2.5 text-xs leading-relaxed text-muted-foreground">
          <BadgeCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" />
          <span>
            <span className="font-medium text-foreground">These are your strategies and models — your own Python.</span>{' '}
            Databricks doesn’t change the algorithm. It runs every configuration at scale, logs each to MLflow,
            registers the certified winner as a governed champion model, and lets the desk compare with evidence.
          </span>
        </p>

        {/* Agent explanation (cache-first, spins → structured) */}
        <div className="mt-4">
          <AgentRun
            task="explain_recommendation"
            cacheKey="altsig"
            label="Explain this recommendation"
            steps={['Loading the champion run + the configuration grid', 'Comparing across universes, lookbacks & objectives', 'Attributing the Sharpe edge', 'Writing the explanation']}
          />
        </div>
      </CardContent>
    </Card>
  );
}

function Metric({ label, value, accent }: { label: string; value: string; accent?: string }) {
  return (
    <div>
      <p className="text-xs text-muted-foreground">{label}</p>
      <p className={cn('text-xl font-semibold tabular-nums text-foreground', accent)}>{value}</p>
    </div>
  );
}

// ── Memory similarity search bar (lives above the grid for room) ───────────────
function MemorySearchBar({ value, onChange }: { value: string; onChange: (q: string) => void }) {
  return (
    <div className="rounded-lg border border-border bg-card p-3">
      <div className="relative">
        <Search className="absolute left-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
        <Input
          value={value}
          onChange={(e) => onChange(e.target.value)}
          placeholder="Search research memory by similarity — “IG momentum, low turnover, catches credit events”"
          className="h-10 pl-8 text-sm"
        />
      </div>
      <p className="mt-1.5 flex items-center gap-1 text-[10px] text-muted-foreground">
        <Database className="h-3 w-3" /> Databricks Vector Search over the run history — results rank in Research Memory
      </p>
    </div>
  );
}

// ── Research memory sidebar ────────────────────────────────────────────────────
function ResearchMemory({
  selected,
  onSelect,
  query,
  onQueryChange,
}: {
  selected: string | null;
  onSelect: (id: string) => void;
  query: string;
  onQueryChange: (q: string) => void;
}) {
  const { data, loading } = useAnalyticsQuery('research_memory');
  const [saved, setSaved] = useState<Set<string>>(new Set());
  const [savingId, setSavingId] = useState<string | null>(null);

  useEffect(() => {
    listSavedExperiments()
      .then((rows) => setSaved(new Set(rows.map((r) => r.run_id))))
      .catch(() => setSaved(new Set()));
  }, []);

  const recommended = (data ?? []).find(
    (r) => r.is_recommended === true || String(r.is_recommended) === 'true',
  );

  // Live semantic ranking (Databricks Vector Search framing). Empty query → the
  // default Sharpe-ordered history; a query ranks every config by similarity.
  const ranked = useMemo(() => {
    const all = data ?? [];
    if (!query.trim()) return all.map((row) => ({ row, score: 0 }));
    return rankBySimilarity(all, query).filter((s) => s.score > 0);
  }, [data, query]);
  const searching = query.trim().length > 0;

  async function save(r: NonNullable<typeof data>[number]) {
    setSavingId(r.run_id);
    try {
      const result = await saveExperiment({
        run_id: r.run_id,
        universe: r.universe,
        lookback_days: Number(r.lookback_days),
        objective: r.objective,
        nlp_signals: Boolean(r.nlp_signals),
        sharpe: n(r.sharpe),
        turnover_pct: n(r.turnover_pct),
      });
      setSaved(new Set(result.map((x) => x.run_id)));
    } catch {
      /* ignore */
    } finally {
      setSavingId(null);
    }
  }

  return (
    <Card className="flex h-[600px] flex-col">
      <CardHeader className="pb-3">
        <div className="flex items-center justify-between">
          <CardTitle className="text-base">Research Memory</CardTitle>
          {saved.size > 0 && (
            <Badge variant="outline" className="text-[10px]">
              <BookmarkCheck className="mr-1 h-3 w-3" /> {saved.size} saved
            </Badge>
          )}
        </div>
        <p className="text-xs text-muted-foreground">Your saved models — search by similarity, not keyword</p>
        {/* The headline moment: start from the champion and find everything like it.
            The search box itself lives above the grid (more room); this seeds it. */}
        {recommended && (
          <button
            onClick={() => onQueryChange(profileText(recommended))}
            className="mt-2 inline-flex items-center gap-1.5 rounded-md border border-primary/30 bg-primary/[0.04] px-2.5 py-1.5 text-[11px] font-medium text-primary transition-colors hover:bg-primary/10"
          >
            <Sparkles className="h-3.5 w-3.5" /> Find models similar to the champion ({recommended.run_id})
          </button>
        )}
      </CardHeader>
      <CardContent className="min-h-0 flex-1 space-y-2 overflow-y-auto">
        {searching && !loading && (
          <p className="px-0.5 text-[11px] text-muted-foreground">
            {ranked.length} similar model{ranked.length === 1 ? '' : 's'} · ranked by similarity
          </p>
        )}
        {loading && Array.from({ length: 5 }).map((_, i) => <Skeleton key={i} className="h-20 w-full" />)}
        {!loading && ranked.length === 0 && (
          <p className="py-8 text-center text-sm text-muted-foreground">No similar models found.</p>
        )}
        {ranked.map(({ row: r, score }) => {
          const isSaved = saved.has(r.run_id);
          const pct = Math.round(score * 100);
          return (
          <div
            key={r.run_id}
            role="button"
            tabIndex={0}
            onClick={() => onSelect(r.run_id)}
            onKeyDown={(e) => e.key === 'Enter' && onSelect(r.run_id)}
            className={cn(
              'w-full cursor-pointer rounded-lg border p-3 text-left transition-colors',
              selected === r.run_id
                ? 'border-primary bg-primary/5'
                : 'border-border hover:border-primary/40 hover:bg-muted/50',
            )}
          >
            <div className="flex items-center justify-between">
              <span className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                {r.run_id}
                {(r.is_recommended === true || String(r.is_recommended) === 'true') && (
                  <BadgeCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />
                )}
              </span>
              <span className={cn('text-xs font-semibold tabular-nums', sharpeColor(n(r.sharpe)))}>
                {f3(r.sharpe)}
              </span>
            </div>
            {searching && (
              <div className="mt-1.5">
                <div className="flex items-center justify-between text-[10px] text-muted-foreground">
                  <span>Similarity</span>
                  <span className="tabular-nums">{pct}%</span>
                </div>
                <div className="mt-0.5 h-1 w-full overflow-hidden rounded-full bg-muted">
                  <div className="h-full rounded-full bg-primary" style={{ width: `${pct}%` }} />
                </div>
              </div>
            )}
            <p className="mt-1 line-clamp-2 text-xs leading-snug text-muted-foreground">{cleanSummary(r.summary)}</p>
            <div className="mt-2 flex flex-wrap gap-1">
              {asTags(r.tags).slice(0, 3).map((t) => (
                <span key={t} className="rounded bg-muted px-1.5 py-0.5 text-[10px] text-muted-foreground">
                  {t}
                </span>
              ))}
            </div>
            <button
              onClick={(e) => { e.stopPropagation(); if (!isSaved) void save(r); }}
              disabled={isSaved || savingId === r.run_id}
              className={cn(
                'mt-2 inline-flex items-center gap-1 text-[10px] font-medium',
                isSaved ? 'text-emerald-600 dark:text-emerald-400' : 'text-muted-foreground hover:text-primary',
              )}
            >
              {isSaved ? <BookmarkCheck className="h-3 w-3" /> : <Bookmark className="h-3 w-3" />}
              {isSaved ? 'Saved to research memory' : savingId === r.run_id ? 'Saving…' : 'Start from this config'}
            </button>
          </div>
          );
        })}
      </CardContent>
    </Card>
  );
}

// ── Experiment grid ────────────────────────────────────────────────────────────
function ExperimentGrid({ selected, onSelect, query }: { selected: string | null; onSelect: (id: string) => void; query: string }) {
  const { data, loading, error } = useAnalyticsQuery('experiment_grid');

  // The desk's model family — alt-signal-enabled configs across the sweep.
  const family = useMemo(
    () => (data ?? []).filter((r) => r.nlp_signals === true || String(r.nlp_signals) === 'true'),
    [data],
  );
  const searching = query.trim().length > 0;
  // The similarity search ranks/filters the table the same way it does the
  // Research Memory list, so both views move together.
  const rows = useMemo(() => {
    if (!searching) return family;
    return rankBySimilarity(family, query).filter((s) => s.score > 0).map((s) => s.row);
  }, [family, query, searching]);

  return (
    <Card className="flex h-[600px] flex-col">
      <CardHeader className="flex-row items-end justify-between space-y-0 pb-3">
        <div>
          <CardTitle className="text-base">Experiment Grid</CardTitle>
          <p className="text-xs text-muted-foreground">
            {!data
              ? 'Parameter sweep'
              : searching
                ? `${rows.length} of ${family.length} match · ranked by similarity`
                : `${family.length} configurations · universe × lookback × objective`}
          </p>
        </div>
        <p className="text-[10px] text-muted-foreground">Every run logged to MLflow · champion certified in UC</p>
      </CardHeader>
      <CardContent className="flex min-h-0 flex-1 flex-col">
        {error && <p className="text-sm text-destructive">Error: {error}</p>}
        {loading && <div className="space-y-2">{Array.from({ length: 8 }).map((_, i) => <Skeleton key={i} className="h-8 w-full" />)}</div>}
        {!loading && searching && rows.length === 0 && (
          <p className="py-8 text-center text-sm text-muted-foreground">No matching configurations.</p>
        )}
        {!loading && rows.length > 0 && (
          <div className="min-h-0 flex-1 overflow-auto">
            <Table>
              <TableHeader className="sticky top-0 z-10 bg-card">
                <TableRow>
                  <TableHead>Config</TableHead>
                  <TableHead>Universe</TableHead>
                  <TableHead className="text-right">Lookback</TableHead>
                  <TableHead>Objective</TableHead>
                  <TableHead className="text-right">Sharpe</TableHead>
                  <TableHead className="text-right">Max DD</TableHead>
                  <TableHead className="text-right">Turnover</TableHead>
                  <TableHead className="text-right">IR</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {rows.map((r) => {
                  const s = n(r.sharpe);
                  const isSel = selected === r.run_id;
                  return (
                    <TableRow
                      key={r.run_id}
                      onClick={() => onSelect(r.run_id)}
                      className={cn(
                        'cursor-pointer',
                        r.is_recommended && 'bg-primary/5',
                        isSel && 'outline outline-1 outline-primary',
                      )}
                    >
                      <TableCell className="font-medium">
                        <span className="flex items-center gap-1.5">
                          {r.run_id}
                          {r.is_recommended && <BadgeCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />}
                        </span>
                      </TableCell>
                      <TableCell className="text-muted-foreground">{r.universe}</TableCell>
                      <TableCell className="text-right tabular-nums">{r.lookback_days}d</TableCell>
                      <TableCell className="text-muted-foreground">{r.objective}</TableCell>
                      <TableCell className="text-right">
                        <span className="inline-flex items-center justify-end gap-1.5">
                          <span className={cn('h-1.5 w-1.5 rounded-full', sharpeBg(s))} />
                          <span className={cn('font-semibold tabular-nums', sharpeColor(s))}>{f3(s)}</span>
                        </span>
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-muted-foreground">{f2(r.max_drawdown)}</TableCell>
                      <TableCell className="text-right tabular-nums text-muted-foreground">{pct1(r.turnover_pct)}</TableCell>
                      <TableCell className="text-right tabular-nums text-muted-foreground">{f3(r.information_ratio)}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// ── Backtest equity curve ────────────────────────────────────────────────────────
function EquityCurveCard() {
  const { data, loading } = useAnalyticsQuery('backtest_equity_curve');
  const rows = (data ?? []).map((d) => ({
    t: toMs(String(d.week_start)),
    recommended: n(d.recommended),
    nlp_only: n(d.nlp_only),
    baseline: n(d.baseline),
  }));
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <TrendingUp className="h-4 w-4 text-primary" /> Backtest equity curve
        </CardTitle>
        <p className="text-xs text-muted-foreground">Cumulative return (index 100) — recommended vs certified champion vs baseline</p>
      </CardHeader>
      <CardContent>
        {loading ? (
          <Skeleton className="h-[260px] w-full" />
        ) : (
          <TimeSeries
            data={rows}
            series={[
              { key: 'recommended', label: 'Recommended (+alt-data)' },
              { key: 'nlp_only', label: 'Champion (certified)' },
              { key: 'baseline', label: 'Baseline', dashed: true },
            ]}
            markers={BA_EVENTS}
            yFmt={fmtNum}
          />
        )}
      </CardContent>
    </Card>
  );
}

// ── Sharpe vs turnover frontier ──────────────────────────────────────────────────
function FrontierScatterCard({ selected, onSelect: _onSelect }: { selected: string | null; onSelect: (id: string) => void }) {
  const { data, loading } = useAnalyticsQuery('experiment_grid');
  const family = (data ?? []).filter((r) => r.nlp_signals === true || String(r.nlp_signals) === 'true');
  const points = family.map((r) => ({
    x: n(r.turnover_pct),
    y: n(r.sharpe),
    label: String(r.run_id),
    highlight: Boolean(r.is_recommended),
  }));
  const sel = family.find((r) => r.run_id === selected);
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-base">
          <Target className="h-4 w-4 text-primary" /> Sharpe vs turnover — the frontier
        </CardTitle>
        <p className="text-xs text-muted-foreground">{family.length} configurations · 15% turnover cap · recommended starred — select a run in the grid</p>
      </CardHeader>
      <CardContent>
        {loading ? (
          <Skeleton className="h-[280px] w-full" />
        ) : (
          <>
            <ScatterPlot data={points} xLabel="Turnover %" yLabel="Sharpe" xFmt={(v) => `${v}%`} yFmt={fmtNum} constraint={{ axis: 'x', value: 15, label: '15% cap' }} />
            {sel && (
              <p className="mt-2 rounded-md bg-muted/50 p-2 text-xs text-muted-foreground">
                <span className="font-medium text-foreground">{sel.run_id}</span> — {sel.universe} · {sel.lookback_days}d · {sel.objective} ·
                Sharpe {f3(sel.sharpe)} · turnover {pct1(sel.turnover_pct)}
              </p>
            )}
          </>
        )}
      </CardContent>
    </Card>
  );
}

// ── Boeing Alternative Data (Master Plan 2.0 · P3) ──────────────────────────────
const CATEGORY_ICON: Record<string, typeof Plane> = {
  'Production, factory & supply chain': Boxes,
  'Safety, incidents & regulatory': ShieldAlert,
  'Air travel & aircraft demand': Plane,
  'Order book, pricing & customer': ClipboardList,
  'Sentiment, media & political': Newspaper,
  'Macro, FX & commodity': Fuel,
};

function statusClasses(status: string): string {
  switch (status) {
    case 'ELEVATED':
    case 'NEGATIVE':
      return 'bg-rose-50 text-rose-700 ring-rose-200 dark:bg-rose-950/40 dark:text-rose-300 dark:ring-rose-900';
    case 'SOFTENING':
    case 'WATCH':
      return 'bg-amber-50 text-amber-700 ring-amber-200 dark:bg-amber-950/40 dark:text-amber-300 dark:ring-amber-900';
    case 'ILLUSTRATIVE':
      return 'bg-muted text-muted-foreground ring-border';
    default:
      return 'bg-emerald-50 text-emerald-700 ring-emerald-200 dark:bg-emerald-950/40 dark:text-emerald-300 dark:ring-emerald-900';
  }
}

function BoeingAltData() {
  const flag = useAnalyticsQuery('altdata_forward_flag');
  const cats = useAnalyticsQuery('altdata_categories');
  const abl = useAnalyticsQuery('altdata_ablation');
  const lead = useAnalyticsQuery('altdata_lead_overlay');

  const f = flag.data?.[0];
  const rec = abl.data?.find((r) => r.is_recommended);
  const champ = abl.data?.find((r) => !r.uses_alt_data);
  const leadRows = (lead.data ?? []).map((d) => ({ t: toMs(String(d.week_start)), z: n(d.blended_bearish_z), oas: n(d.ba_oas) }));

  return (
    <div className="mt-8">
      <div className="flex items-center gap-2">
        <Radar className="h-5 w-5 text-primary" />
        <h2 className="text-lg font-semibold text-foreground">Boeing Alternative Data — forward risk</h2>
      </div>
      <p className="mt-1 max-w-3xl text-sm text-muted-foreground">
        Airlines finance aircraft on credit, so Boeing&rsquo;s own credit risk compounds down the chain.
        Alt data surfaces that deterioration <span className="font-medium text-foreground">before the filings do</span> —
        and the same signals are flagging fresh risk today.
      </p>

      {/* Lead overlay — the alt signal rises ~46d before each spread blowout */}
      <Card className="mt-4">
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2 text-base">
            <TrendingUp className="h-4 w-4 text-primary" /> Alt-signal lead vs Boeing OAS
          </CardTitle>
          <p className="text-xs text-muted-foreground">Blended alt-signal (left) rises ahead of the OAS blowout (right) at each event — a ~46-day lead</p>
        </CardHeader>
        <CardContent>
          {lead.loading ? (
            <Skeleton className="h-[260px] w-full" />
          ) : (
            <TimeSeries
              data={leadRows}
              series={[
                { key: 'z', label: 'Blended alt-signal (z)' },
                { key: 'oas', label: 'Boeing OAS (bps)', yAxis: 'right', dashed: true },
              ]}
              markers={BA_EVENTS}
              yFmt={fmtNum}
              yFmtRight={fmtBps}
            />
          )}
        </CardContent>
      </Card>

      <div className="mt-6 grid grid-cols-1 gap-6 lg:grid-cols-3">
        {/* Live forward-signal card */}
        <Card className={cn(f && f.status === 'ELEVATED' && 'border-rose-200 dark:border-rose-900')}>
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center justify-between text-base">
              <span className="flex items-center gap-2">
                <AlertTriangle className="h-4 w-4 text-rose-500" /> Live forward signal
              </span>
              {f && (
                <Badge className={cn('ring-1 ring-inset', statusClasses(String(f.status)))}>{f.status}</Badge>
              )}
            </CardTitle>
            <p className="text-xs text-muted-foreground">Champion + alt-data, current window {f ? `· ${String(f.as_of)}` : ''}</p>
          </CardHeader>
          <CardContent className="space-y-3">
            {flag.loading && <Skeleton className="h-32 w-full" />}
            {f && (
              <>
                <div className="grid grid-cols-3 gap-2">
                  <Metric label="Supplier stress" value={`${f2(f.supplier_credit_stress)}`} accent="text-rose-600 dark:text-rose-400" />
                  <Metric label="Air-travel" value={`${f2(f.air_travel_demand)}`} accent="text-amber-600 dark:text-amber-400" />
                  <Metric label="Safety tone" value={`${f3(f.safety_sentiment)}`} accent="text-rose-600 dark:text-rose-400" />
                </div>
                <div className="rounded-md bg-rose-50 p-2 text-xs leading-relaxed text-rose-900/90 dark:bg-rose-950/30 dark:text-rose-100/90">
                  {f.forward_note}
                </div>
              </>
            )}
          </CardContent>
        </Card>

        {/* Ablation vs the certified champion */}
        <Card className="lg:col-span-2">
          <CardHeader className="pb-3">
            <CardTitle className="flex items-center gap-2 text-base">
              <TrendingUp className="h-4 w-4 text-primary" /> Alt-data ablation vs the certified champion
            </CardTitle>
            <p className="text-xs text-muted-foreground">
              Tested as add-ons to exp_001 (NLP-only, Sharpe 0.978) — incremental Sharpe, earlier lead time, more of the event recovered
            </p>
          </CardHeader>
          <CardContent>
            {abl.loading && <Skeleton className="h-40 w-full" />}
            {!abl.loading && (
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Configuration</TableHead>
                    <TableHead className="text-right">Sharpe</TableHead>
                    <TableHead className="text-right">Δ vs champ</TableHead>
                    <TableHead className="text-right">Lead time</TableHead>
                    <TableHead className="text-right">Event recovery</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {(abl.data ?? []).map((r) => (
                    <TableRow key={r.config} className={cn(Boolean(r.is_recommended) && 'bg-primary/5')}>
                      <TableCell className="font-medium text-foreground">
                        <span className="flex items-center gap-1.5">
                          {Boolean(r.is_recommended) && <BadgeCheck className="h-3.5 w-3.5 text-emerald-600 dark:text-emerald-400" />}
                          {r.config}
                        </span>
                      </TableCell>
                      <TableCell className={cn('text-right font-semibold tabular-nums', sharpeColor(n(r.sharpe)))}>{f3(r.sharpe)}</TableCell>
                      <TableCell className="text-right tabular-nums text-emerald-600 dark:text-emerald-400">
                        {n(r.sharpe_lift_vs_champion) > 0 ? `+${f3(r.sharpe_lift_vs_champion)}` : '—'}
                      </TableCell>
                      <TableCell className="text-right tabular-nums text-foreground">{n(r.lead_time_days)}d</TableCell>
                      <TableCell className="text-right tabular-nums text-foreground">{n(r.event_recovery_pct)}%</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            )}
            {rec && champ && (
              <p className="mt-3 rounded-md bg-muted/50 p-2.5 text-xs leading-relaxed text-muted-foreground">
                <Sparkles className="mr-1 inline h-3.5 w-3.5" />
                Adding all three alt-data signals lifts Sharpe to{' '}
                <span className="font-medium text-foreground">{f3(rec.sharpe)}</span>{' '}
                (+{f3(rec.sharpe_lift_vs_champion)} vs the NLP-only champion), extends the lead time from{' '}
                <span className="font-medium text-foreground">{n(champ.lead_time_days)}→{n(rec.lead_time_days)} days</span>, and
                recovers <span className="font-medium text-foreground">{n(rec.event_recovery_pct)}%</span> of the Boeing
                event move (vs {n(champ.event_recovery_pct)}%). The same signals flag elevated forward risk today.
              </p>
            )}
          </CardContent>
        </Card>
      </div>

      {/* 6 alt-data categories */}
      <div className="mt-6 grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {(cats.data ?? []).map((c) => {
          const CatIcon = CATEGORY_ICON[String(c.category)] ?? Radar;
          const live = Boolean(c.is_live);
          return (
            <Card key={String(c.category)} className={cn(!live && 'opacity-70')}>
              <CardContent className="p-4">
                <div className="flex items-start justify-between gap-2">
                  <span className="flex items-center gap-2">
                    <CatIcon className={cn('h-4 w-4', live ? 'text-primary' : 'text-muted-foreground')} />
                    <span className="text-sm font-medium text-foreground">{c.signal_name}</span>
                  </span>
                  <Badge className={cn('shrink-0 text-[10px] ring-1 ring-inset', statusClasses(String(c.status)))}>
                    {live ? c.status : 'Illustrative'}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] font-medium uppercase tracking-wider text-muted-foreground">{c.category}</p>
                <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{c.why_it_matters}</p>
              </CardContent>
            </Card>
          );
        })}
      </div>

      <p className="mt-3 flex items-start gap-1.5 text-xs text-muted-foreground">
        <Database className="mt-0.5 h-3.5 w-3.5 shrink-0" />
        <span>
          Representative alt-data — in production these arrive via Lakeflow Connect / Delta Sharing from your vendor
          feeds. The three <span className="font-medium text-foreground">live</span> signals are calibrated to lead
          Boeing&rsquo;s spread by ~46 days; the other three categories are illustrative.
        </span>
      </p>
    </div>
  );
}
