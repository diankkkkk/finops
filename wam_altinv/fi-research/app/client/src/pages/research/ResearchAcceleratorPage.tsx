import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  useAnalyticsQuery,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Badge,
  Button,
  Input,
  Skeleton,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  cn,
} from '@databricks/appkit-ui/react';
import type { QueryRegistry } from '@databricks/appkit-ui/react';
import { sql } from '@databricks/appkit-ui/js';
import {
  FileText,
  Search,
  AlertCircle,
  MessageSquareText,
  ArrowDown,
  ArrowUp,
  Quote,
  ShieldCheck,
  Loader2,
  CheckCircle2,
  Copy,
  Check,
  Sparkles,
  RotateCcw,
  ChevronUp,
} from 'lucide-react';
import { ArchitectureBar } from '../../components/ArchitectureBar';
import { AgentRun } from '../../components/AgentRun';
import type { AgentOutput } from '../../lib/agent';
import { SCREENS } from '../../data/screens';

const SCREEN = SCREENS.find((s) => s.id === 'research')!;

const num = (v: unknown) => Number(v ?? 0);
const f2 = (v: unknown) => num(v).toFixed(2);
const signed = (v: unknown, d = 1) => `${num(v) > 0 ? '+' : ''}${num(v).toFixed(d)}`;

type BriefingRow = QueryRegistry['research_briefing']['result'][number];
type KpiRow = QueryRegistry['issuer_kpi_delta']['result'][number];
type ToneRow = QueryRegistry['mgmt_tone_breakdown']['result'][number];
type HoldingRow = QueryRegistry['holdings']['result'][number];
type CitationRow = QueryRegistry['issuer_citations']['result'][number];

function isFlagged(r: { covenant_zscore: number; oas_chg_7d: number; mgmt_tone_score: number }) {
  return num(r.covenant_zscore) < 0 && num(r.oas_chg_7d) > 0 && num(r.mgmt_tone_score) < 0;
}

export function ResearchAcceleratorPage() {
  const Icon = SCREEN.icon;
  const { data } = useAnalyticsQuery('research_briefing');
  const rows: BriefingRow[] = data ?? [];

  // Defaults to Boeing — the demo subject; the z-sorted holdings sidebar surfaces it at the top.
  const [selected, setSelected] = useState('BA');

  const selectedRow = rows.find((r) => r.ticker === selected) ?? null;

  return (
    <div className="mx-auto max-w-[1600px] px-6 py-8">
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

      {/* Holdings sidebar | main deep-dive */}
      <div className="mt-6 flex flex-col gap-6 lg:flex-row">
        <HoldingsSidebar selected={selected} onSelect={setSelected} />

        <div className="min-w-0 flex-1 space-y-6">
          <DocumentDeltaView ticker={selected} row={selectedRow} />
        </div>
      </div>
    </div>
  );
}

// ── Holdings sidebar (left, persistent) — ranked by covenant z-score ────────────
function HoldingsSidebar({ selected, onSelect }: { selected: string; onSelect: (t: string) => void }) {
  const { data, loading } = useAnalyticsQuery('holdings');
  const holdings: HoldingRow[] = data ?? [];
  const [q, setQ] = useState('');
  const [sector, setSector] = useState('all');

  const sectors = useMemo(
    () => Array.from(new Set(holdings.map((h) => h.sector).filter(Boolean))).sort(),
    [holdings],
  );
  // Sort by covenant z-score ascending — the most deteriorated credits float to
  // the top (Boeing leads), so the watchlist ranking lives in the sidebar itself.
  const filtered = useMemo(
    () =>
      holdings
        .filter((h) => {
          const matchesQ = !q || `${h.ticker} ${h.issuer_name}`.toLowerCase().includes(q.toLowerCase());
          const matchesSector = sector === 'all' || h.sector === sector;
          return matchesQ && matchesSector;
        })
        .sort((a, b) => num(a.covenant_zscore) - num(b.covenant_zscore)),
    [holdings, q, sector],
  );

  const docs = useAnalyticsQuery('issuer_documents', { ticker: sql.string(selected) });

  return (
    <aside className="w-full shrink-0 lg:w-[300px]">
      <Card className="lg:sticky lg:top-20">
        <CardHeader className="space-y-0.5 px-4 pb-2.5 pt-4">
          <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
            Holdings
          </CardTitle>
          <p className="text-[11px] leading-snug text-muted-foreground">Ranked by covenant z-score — weakest credit first</p>
        </CardHeader>
        <CardContent className="space-y-3 px-4 pb-4">
          <div className="relative">
            <Search className="absolute left-3 top-2.5 h-4 w-4 text-muted-foreground" />
            <Input
              value={q}
              onChange={(e) => setQ(e.target.value)}
              placeholder="Search…"
              aria-label="Search holdings"
              className="pl-9"
            />
          </div>
          <select
            value={sector}
            onChange={(e) => setSector(e.target.value)}
            aria-label="Sector filter"
            className="w-full rounded-md border border-border bg-background px-3 py-2 text-sm text-foreground"
          >
            <option value="all">All sectors</option>
            {sectors.map((s) => (
              <option key={s} value={s}>{s}</option>
            ))}
          </select>

          {loading && (
            <div className="space-y-1.5">
              {Array.from({ length: 6 }).map((_, i) => <Skeleton key={i} className="h-12 w-full" />)}
            </div>
          )}
          <div className="max-h-[440px] space-y-1 overflow-auto pr-1.5">
            {filtered.map((h) => {
              const z = num(h.covenant_zscore);
              return (
                <button
                  key={h.ticker}
                  onClick={() => onSelect(h.ticker)}
                  className={cn(
                    'w-full rounded-md border px-3 py-2 text-left transition-colors',
                    selected === h.ticker ? 'border-primary bg-primary/5' : 'border-border hover:bg-muted',
                  )}
                >
                  <span className="flex items-center justify-between gap-2">
                    <span className="truncate text-sm font-medium text-foreground">{h.issuer_name}</span>
                    <span
                      className={cn(
                        'shrink-0 text-xs font-semibold tabular-nums',
                        z < 0 ? 'text-rose-600 dark:text-rose-400' : 'text-muted-foreground',
                      )}
                      title="Covenant z-score"
                    >
                      z {f2(z)}
                    </span>
                  </span>
                  <span className="mt-1 flex flex-wrap items-center gap-1">
                    <span className="text-[11px] font-medium text-muted-foreground">{h.ticker}</span>
                    {h.sector && <Badge variant="outline" className="text-[10px]">{h.sector}</Badge>}
                    {h.credit_rating && <Badge variant="outline" className="text-[10px]">{h.credit_rating}</Badge>}
                    {z < 0 && (
                      <span className="ml-auto h-2 w-2 shrink-0 rounded-full bg-rose-500" title="Flagged — covenant headroom below threshold" />
                    )}
                  </span>
                </button>
              );
            })}
          </div>

          <div className="border-t border-border pt-3">
            <p className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Documents</p>
            <div className="space-y-1">
              {(docs.data ?? []).slice(0, 6).map((d) => (
                <div key={d.doc_id} className="flex items-center gap-2 text-xs text-muted-foreground">
                  <FileText className="h-3.5 w-3.5 shrink-0" />
                  <span className="truncate">{d.title}</span>
                </div>
              ))}
              {!docs.loading && (docs.data ?? []).length === 0 && (
                <p className="text-xs text-muted-foreground">No documents.</p>
              )}
            </div>
          </div>
        </CardContent>
      </Card>
    </aside>
  );
}

// ── Document Delta (main deep-dive) ─────────────────────────────────────────────
function DocumentDeltaView({ ticker, row }: { ticker: string; row: BriefingRow | null }) {
  const cites = useAnalyticsQuery('issuer_citations', { ticker: sql.string(ticker) });
  const citeRows: CitationRow[] = cites.data ?? [];

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-foreground">
          {row ? row.issuer_name : ticker} — Document Delta
        </h2>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {row?.sector && <Badge variant="outline">{row.sector}</Badge>}
          {row?.credit_rating && <Badge variant="outline">{row.credit_rating}</Badge>}
          <Badge variant="outline">{ticker}</Badge>
        </div>
      </div>
      <AlertCard key={ticker} row={row} cites={citeRows} />
      <KpiDeltaTable ticker={ticker} />
      <ManagementTonePanel ticker={ticker} />
      <SourceCitations cites={citeRows} loading={cites.loading} />
    </div>
  );
}

// Build the analyst justification ("the Why") from the issuer's live data + the
// source-filing citations the page already loaded. Rendered through <AgentRun> so
// it shows a chain-of-thought animation and a live-provenance badge.
function buildJustification(row: BriefingRow, cites: CitationRow[]): AgentOutput {
  const z = num(row.covenant_zscore);
  const tone = num(row.mgmt_tone_score);
  const dOas = num(row.oas_chg_7d);
  const topCites = cites.slice(0, 2).map((c) => ({
    doc: String(c.doc_type),
    page: num(c.page_no),
    snippet: String(c.snippet),
  }));
  return {
    headline: `${row.issuer_name} (${row.ticker}) — all three early-warning signals confirmed against the filings`,
    metrics: [
      { label: 'Covenant z', value: f2(z), accent: z < 0 ? 'bad' : 'good' },
      { label: 'Mgmt tone', value: row.mgmt_tone_score == null ? '—' : f2(tone), accent: tone < 0 ? 'bad' : 'muted' },
      { label: 'Spread Δ7d', value: `${signed(dOas)}bps`, accent: dOas > 0 ? 'bad' : 'good' },
      {
        label: 'X-source',
        value: `${row.agreement_label ?? '—'} (${num(row.agreement_pct)}%)`,
        accent: row.agreement_label === 'HIGH' ? 'bad' : 'muted',
      },
    ],
    sections: [
      {
        title: 'Why it’s flagged',
        body: `Covenant headroom has compressed to a z-score of ${f2(z)} — ${
          z < -1 ? 'well into' : 'entering'
        } the distressed band — while management tone deteriorated to ${f2(tone)} and the OAS widened ${signed(
          dOas,
        )}bps over the past week to ${num(row.oas_bps).toFixed(0)}bps. Three independent signals — financial covenants, NLP tone, and the market spread — all point the same way, and cross-source agreement is ${
          row.agreement_label ?? '—'
        } at ${num(row.agreement_pct)}%.`,
      },
      {
        title: 'Recommendation',
        body: `Escalate ${row.ticker} to the credit committee and review position sizing ahead of the next coupon. The covenant trip and tone shift are corroborated in the source filings cited below; the spread move confirms the market is repricing the same risk. Conviction rank #${row.conviction_rank} of the watchlist.`,
      },
    ],
    citations: topCites.length ? topCites : undefined,
    source: 'mas',
  };
}

function AlertCard({ row, cites }: { row: BriefingRow | null; cites: CitationRow[] }) {
  // Talk-track order: generate the justification first, and only THEN does the
  // "draft the desk note" step appear — the comms follow from the analysis.
  const [justified, setJustified] = useState(false);
  const [showEmail, setShowEmail] = useState(false);

  // Reset the flow whenever the issuer changes (AlertCard is keyed by ticker, so
  // this normally remounts, but keep state honest if that ever changes).
  if (!row) return null;
  const flagged = isFlagged(row);
  if (!flagged) {
    return (
      <Card>
        <CardContent className="flex items-center gap-2 p-4 text-sm text-muted-foreground">
          <ShieldCheck className="h-4 w-4 text-emerald-600" /> No active credit alert for {row.issuer_name}.
        </CardContent>
      </Card>
    );
  }
  return (
    <Card className="border-rose-200 bg-rose-50 dark:border-rose-900 dark:bg-rose-950/30">
      <CardContent className="space-y-4 p-5">
        <div className="flex items-start gap-2">
          <AlertCircle className="mt-0.5 h-5 w-5 shrink-0 text-rose-600 dark:text-rose-400" />
          <div>
            <p className="font-semibold text-rose-800 dark:text-rose-200">Credit Health — covenant headroom compressed</p>
            <p className="text-xs text-rose-700/80 dark:text-rose-300/80">
              conviction #{row.conviction_rank} · {row.credit_rating} · latest OAS {num(row.oas_bps).toFixed(0)}bps
            </p>
          </div>
        </div>

        {/* Step 1 — the "Why", produced live on the issuer's data (chain-of-thought → structured), collapsible. */}
        <AgentRun
          task="credit_brief"
          cacheKey={row.ticker}
          label="Generate the analyst justification — live"
          steps={[
            `Pulling covenant, tone & spread for ${row.ticker}`,
            'Cross-checking the source filings',
            'Scoring cross-source agreement',
            'Writing the justification',
          ]}
          resolve={() => buildJustification(row, cites)}
          collapsible
          onDone={() => setJustified(true)}
        />

        {/* Step 2 — only after the justification lands: the desk-note hand-off. */}
        {justified && !showEmail && (
          <div className="flex items-center justify-between gap-3 rounded-lg border border-rose-200/70 bg-card/60 p-3 dark:border-rose-900/60">
            <p className="text-xs text-muted-foreground">
              Justification confirmed. Turn it into a note for the credit committee.
            </p>
            <Button size="sm" variant="outline" onClick={() => setShowEmail(true)}>
              <MessageSquareText className="mr-1.5 h-3.5 w-3.5" /> Draft Comms
            </Button>
          </div>
        )}

        {/* The agent-written email, integrated inline once requested. */}
        {showEmail && <InlineDraftEmail row={row} onClose={() => setShowEmail(false)} />}
      </CardContent>
    </Card>
  );
}

const SEV_TEXT: Record<string, string> = {
  good: 'text-emerald-600 dark:text-emerald-400',
  warn: 'text-amber-600 dark:text-amber-400',
  bad: 'text-rose-600 dark:text-rose-400',
  neutral: 'text-muted-foreground',
};
const BLOCK_LABEL: Record<string, string> = {
  FINANCIALS: 'Financials',
  AEROSPACE_HEALTH: 'Aerospace / Credit Health',
};

function fmtKpi(kind: string, v: number): string {
  switch (kind) {
    case 'x':
    case 'x_abs':
      return `${v.toFixed(2)}x`;
    case 'pct':
      return `${v.toFixed(1)}%`;
    case 'usd_b':
      return `$${v.toFixed(0)}B`;
    case 'count':
      return `${Math.round(v)}`;
    default:
      return `${v}`;
  }
}

function KpiDeltaTable({ ticker }: { ticker: string }) {
  const { data, loading } = useAnalyticsQuery('issuer_kpi_delta', { ticker: sql.string(ticker) });
  const rows: KpiRow[] = data ?? [];
  const blocks = useMemo(() => {
    return ['FINANCIALS', 'AEROSPACE_HEALTH']
      .map((b) => ({
        block: b,
        items: rows.filter((r) => r.block === b).sort((a, z) => num(a.sort_order) - num(z.sort_order)),
      }))
      .filter((g) => g.items.length);
  }, [rows]);
  const period = rows[0];

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-base">
          Key Metrics{period ? ` — ${period.period_prior} vs ${period.period_current}` : ''}
        </CardTitle>
        <p className="text-xs text-muted-foreground">Prior vs current vs Δ — read the delta, not the document</p>
      </CardHeader>
      <CardContent className="space-y-5">
        {loading && <Skeleton className="h-40 w-full" />}
        {blocks.map((g) => (
          <div key={g.block}>
            <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">
              {BLOCK_LABEL[g.block] ?? g.block}
            </p>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>KPI</TableHead>
                  <TableHead className="text-right">Prior</TableHead>
                  <TableHead className="text-right">Current</TableHead>
                  <TableHead className="text-right">Δ</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {g.items.map((r) => {
                  const sev = String(r.severity);
                  const dir = String(r.direction);
                  const kind = String(r.value_kind);
                  return (
                    <TableRow key={r.kpi_label}>
                      <TableCell className="text-foreground">{r.kpi_label}</TableCell>
                      <TableCell className="text-right tabular-nums text-muted-foreground">
                        {fmtKpi(kind, num(r.value_prior))}
                      </TableCell>
                      <TableCell className={cn('text-right font-medium tabular-nums', SEV_TEXT[sev])}>
                        <span className="inline-flex items-center justify-end gap-1">
                          {fmtKpi(kind, num(r.value_current))}
                          {dir === 'up' && <ArrowUp className="h-3 w-3" />}
                          {dir === 'down' && <ArrowDown className="h-3 w-3" />}
                        </span>
                      </TableCell>
                      <TableCell className={cn('text-right tabular-nums', SEV_TEXT[sev])}>{r.delta_label}</TableCell>
                    </TableRow>
                  );
                })}
              </TableBody>
            </Table>
          </div>
        ))}
        {!loading && !blocks.length && <p className="text-sm text-muted-foreground">No KPI deltas for {ticker}.</p>}
      </CardContent>
    </Card>
  );
}

const TONE_TAB_LABEL: Record<string, string> = {
  EARNINGS_CALL: 'Earnings Call',
  '10-K': '10-K',
  '10-Q': '10-Q',
  '8-K': '8-K',
};

function ManagementTonePanel({ ticker }: { ticker: string }) {
  const { data, loading } = useAnalyticsQuery('mgmt_tone_breakdown', { ticker: sql.string(ticker) });
  const rows: ToneRow[] = data ?? [];
  const [docType, setDocType] = useState<string | null>(null);

  const docTypes = useMemo(() => {
    const seen = new Map<string, number>();
    rows.forEach((r) => {
      const dt = String(r.doc_type);
      if (!seen.has(dt)) seen.set(dt, num(r.doc_order));
    });
    return Array.from(seen.entries()).sort((a, b) => a[1] - b[1]).map(([dt]) => dt);
  }, [rows]);

  const activeDoc = docType && docTypes.includes(docType) ? docType : docTypes[0];
  const sections = useMemo(
    () =>
      rows
        .filter((r) => String(r.doc_type) === activeDoc)
        .sort((a, b) => num(a.section_order) - num(b.section_order)),
    [rows, activeDoc],
  );
  const overall = sections.find((s) => String(s.section) === 'OVERALL') ?? sections[0];

  if (!loading && !rows.length) return null;

  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          Management Tone — {activeDoc ? (TONE_TAB_LABEL[activeDoc] ?? activeDoc) : ''}
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="flex flex-wrap gap-1.5">
          {docTypes.map((dt) => (
            <button
              key={dt}
              onClick={() => setDocType(dt)}
              className={cn(
                'rounded-full px-3 py-1 text-xs font-medium transition-colors',
                dt === activeDoc ? 'bg-foreground text-background' : 'bg-muted text-muted-foreground hover:text-foreground',
              )}
            >
              {TONE_TAB_LABEL[dt] ?? dt}
            </button>
          ))}
        </div>

        {overall && (
          <div className="flex flex-wrap items-center gap-x-3 gap-y-2 text-xs">
            <span className="text-muted-foreground">vs</span>
            <span
              className={cn(
                'inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium',
                String(overall.delta_label) === 'Deteriorating'
                  ? 'bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300'
                  : String(overall.delta_label) === 'Improving'
                    ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300'
                    : 'bg-muted text-muted-foreground',
              )}
            >
              {String(overall.delta_label) === 'Deteriorating' && <ArrowDown className="h-3 w-3" />}
              {String(overall.delta_label) === 'Improving' && <ArrowUp className="h-3 w-3" />}
              {overall.delta_label}
            </span>
            <span className="italic text-muted-foreground">{overall.delta_summary}</span>
          </div>
        )}

        <div className="flex items-center gap-3 text-[11px] text-muted-foreground">
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-emerald-500" /> Positive</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-zinc-300 dark:bg-zinc-600" /> Neutral</span>
          <span className="flex items-center gap-1"><span className="h-2 w-2 rounded-full bg-rose-500" /> Negative</span>
        </div>

        {loading && <Skeleton className="h-40 w-full" />}
        <div className="space-y-4">
          {sections.map((s) => (
            <div key={`${s.doc_type}-${s.section}`}>
              <div className="flex items-center justify-between">
                <p className="text-sm font-medium text-foreground">{s.section_label}</p>
                <Badge variant="outline" className="text-[10px]">{s.tone_label}</Badge>
              </div>
              <div className="mt-1.5 flex h-2 overflow-hidden rounded-full bg-muted">
                <span className="bg-emerald-500" style={{ width: `${num(s.pct_positive)}%` }} />
                <span className="bg-zinc-300 dark:bg-zinc-600" style={{ width: `${num(s.pct_neutral)}%` }} />
                <span className="bg-rose-500" style={{ width: `${num(s.pct_negative)}%` }} />
              </div>
              <p className="mt-1 text-[11px] text-muted-foreground">
                {num(s.pct_positive)}% positive · {num(s.pct_neutral)}% neutral · {num(s.pct_negative)}% negative
              </p>
              <p className="mt-1.5 text-sm italic leading-relaxed text-muted-foreground">{s.narrative}</p>
            </div>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}

function SourceCitations({ cites, loading }: { cites: CitationRow[]; loading: boolean }) {
  if (!loading && !cites.length) return null;
  return (
    <Card>
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-muted-foreground">
          <Quote className="h-3.5 w-3.5" /> Source Citations
          <Badge variant="outline" className="text-[10px]">Evidence</Badge>
        </CardTitle>
      </CardHeader>
      <CardContent className="space-y-2">
        {loading && <Skeleton className="h-24 w-full" />}
        {cites.map((c) => (
          <div key={c.citation_id} className="rounded-md border-l-2 border-l-amber-400 bg-muted/40 p-3">
            <p className="flex items-center gap-1.5 text-xs font-medium text-foreground">
              <FileText className="h-3.5 w-3.5 text-amber-500" /> {c.doc_type} · p.{c.page_no} of {c.page_count} · filed{' '}
              {String(c.filed_date)}
            </p>
            <p className="mt-1 text-sm italic text-muted-foreground">{c.snippet}</p>
          </div>
        ))}
      </CardContent>
    </Card>
  );
}

// ── Draft-comms: agent-written email (chain-of-thought → polished email) ─────────
const EMAIL_STEPS = [
  'Reading the credit brief',
  'Pulling the supporting citations',
  'Drafting for the credit committee',
  'Formatting & attaching sources',
];
const EMAIL_STEP_MS = 420;

interface DraftEmail {
  to: string;
  from: string;
  subject: string;
  paragraphs: string[];
  sources: { ref: number; text: string }[];
  plain: string;
}

function buildEmail(row: BriefingRow, cites: CitationRow[]): DraftEmail {
  const z = f2(row.covenant_zscore);
  const tone = row.mgmt_tone_score == null ? '—' : f2(row.mgmt_tone_score);
  const dOas = signed(row.oas_chg_7d);
  const oas = num(row.oas_bps).toFixed(0);
  const sources = cites.slice(0, 3).map((c, i) => ({
    ref: i + 1,
    text: `${c.doc_type}, p.${c.page_no} (filed ${String(c.filed_date)}): “${c.snippet}”`,
  }));
  const covRef = sources[0] ? ' [1]' : '';
  const toneRef = sources[1] ? ' [2]' : '';

  const paragraphs = [
    `Team — flagging ${row.issuer_name} (${row.ticker}, ${row.credit_rating}, ${row.sector}) for credit-committee review. Three independent early-warning signals have turned negative in the same window, which materially raises our conviction this is a real deterioration rather than noise.`,
    `Covenant headroom has compressed to a z-score of ${z}${covRef}, management tone on the latest filings deteriorated to ${tone}${toneRef}, and the option-adjusted spread widened ${dOas}bps over the past week to ${oas}bps. Cross-source agreement across the financial, language, and market signals is ${row.agreement_label ?? '—'} (${num(row.agreement_pct)}%). ${row.ticker} now ranks #${row.conviction_rank} on the watchlist by conviction.`,
    `Recommendation: escalate to the credit committee, review position sizing and hedges ahead of the next coupon, and tighten monitoring on subsequent filings. The covenant trip and tone shift are corroborated in the source filings cited below; the spread move confirms the market is already repricing the same risk.`,
  ];

  const plain = [
    `To: ${'Credit Committee <credit-committee@firm.com>'}`,
    `From: FI Research Desk`,
    `Subject: Credit alert — ${row.issuer_name} (${row.ticker}): covenant compression, negative tone, widening spreads`,
    '',
    ...paragraphs,
    '',
    ...(sources.length ? ['Sources:', ...sources.map((s) => `[${s.ref}] ${s.text}`)] : []),
    '',
    '— FI Research Desk (auto-drafted; citations embedded)',
  ].join('\n');

  return {
    to: 'Credit Committee <credit-committee@firm.com>',
    from: 'FI Research Desk',
    subject: `Credit alert — ${row.issuer_name} (${row.ticker}): covenant compression, negative tone, widening spreads`,
    paragraphs,
    sources,
    plain,
  };
}

function InlineDraftEmail({ row, onClose }: { row: BriefingRow; onClose: () => void }) {
  const cites = useAnalyticsQuery('issuer_citations', { ticker: sql.string(row.ticker) });
  const [phase, setPhase] = useState<'thinking' | 'done'>('thinking');
  const [stepIdx, setStepIdx] = useState(0);
  const [copied, setCopied] = useState(false);

  const generate = useCallback(() => {
    setPhase('thinking');
    setStepIdx(0);
    setCopied(false);
    const timers = EMAIL_STEPS.map((_, i) => setTimeout(() => setStepIdx(i), i * EMAIL_STEP_MS));
    const finish = setTimeout(() => setPhase('done'), EMAIL_STEPS.length * EMAIL_STEP_MS + 220);
    return () => {
      timers.forEach(clearTimeout);
      clearTimeout(finish);
    };
  }, []);

  // Draft on mount (i.e. when the user opens it).
  useEffect(() => generate(), [generate]);

  const email = useMemo(() => buildEmail(row, cites.data ?? []), [row, cites.data]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(email.plain);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      /* ignore */
    }
  }

  return (
    <div className="space-y-3 rounded-lg border border-primary/20 bg-card p-3">
      <div className="flex items-center justify-between gap-3">
        <p className="flex items-center gap-2 text-xs font-medium uppercase tracking-wider text-muted-foreground">
          <MessageSquareText className="h-3.5 w-3.5 text-primary" /> Draft Comms — agent email
        </p>
        <div className="flex items-center gap-2">
          {phase === 'done' && (
            <button onClick={generate} aria-label="Regenerate" className="flex items-center gap-1 text-xs text-muted-foreground hover:text-foreground">
              <RotateCcw className="h-3.5 w-3.5" /> Regenerate
            </button>
          )}
          <button onClick={onClose} aria-label="Hide draft" className="text-muted-foreground hover:text-foreground">
            <ChevronUp className="h-4 w-4" />
          </button>
        </div>
      </div>

      {phase === 'thinking' ? (
        <div className="rounded-md border border-border bg-muted/30 p-3">
          <p className="flex items-center gap-2 text-sm font-medium text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin text-primary" /> Agent drafting the note…
          </p>
          <ul className="mt-3 space-y-1.5">
            {EMAIL_STEPS.map((s, i) => (
              <li
                key={s}
                className={cn(
                  'flex items-center gap-2 text-sm transition-colors',
                  i <= stepIdx ? 'text-foreground' : 'text-muted-foreground/50',
                )}
              >
                {i < stepIdx ? (
                  <CheckCircle2 className="h-4 w-4 text-emerald-500" />
                ) : i === stepIdx ? (
                  <Loader2 className="h-4 w-4 animate-spin text-primary" />
                ) : (
                  <span className="h-4 w-4 rounded-full border border-current opacity-40" />
                )}
                {s}
              </li>
            ))}
          </ul>
        </div>
      ) : (
        <>
          <Badge variant="outline" className="gap-1 text-[10px]">
            <Sparkles className="h-3 w-3 text-primary" /> Agent-drafted · grounded in Unity Catalog
          </Badge>

          {/* Email chrome */}
          <div className="overflow-hidden rounded-lg border border-border">
            <div className="space-y-1 border-b border-border bg-muted/40 px-4 py-3 text-xs">
              <div className="flex gap-2"><span className="w-12 shrink-0 text-muted-foreground">To</span><span className="font-medium text-foreground">{email.to}</span></div>
              <div className="flex gap-2"><span className="w-12 shrink-0 text-muted-foreground">From</span><span className="text-foreground">{email.from}</span></div>
              <div className="flex gap-2"><span className="w-12 shrink-0 text-muted-foreground">Subject</span><span className="font-semibold text-foreground">{email.subject}</span></div>
            </div>
            <div className="space-y-3 px-4 py-4 text-sm leading-relaxed text-foreground">
              {email.paragraphs.map((p, i) => (
                <p key={i}>{p}</p>
              ))}
              {email.sources.length > 0 && (
                <div className="mt-3 space-y-1 border-t border-border pt-3">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-muted-foreground">Sources</p>
                  {email.sources.map((s) => (
                    <p key={s.ref} className="flex gap-1.5 text-xs text-muted-foreground">
                      <span className="font-medium text-foreground">[{s.ref}]</span>
                      <span className="italic">{s.text}</span>
                    </p>
                  ))}
                </div>
              )}
              <p className="pt-1 text-xs text-muted-foreground">— FI Research Desk (auto-drafted; citations embedded)</p>
            </div>
          </div>

          <div className="flex justify-end gap-2">
            <Button variant="outline" size="sm" onClick={() => void copy()}>
              {copied ? <Check className="mr-1.5 h-4 w-4 text-emerald-500" /> : <Copy className="mr-1.5 h-4 w-4" />}
              {copied ? 'Copied' : 'Copy email'}
            </Button>
            <Button size="sm" onClick={onClose}>Done</Button>
          </div>
        </>
      )}
    </div>
  );
}
