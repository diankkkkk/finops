import { useEffect, useRef, useState } from 'react';
import {
  useAnalyticsQuery,
  GenieChatInput,
  Badge,
  Button,
  Tabs,
  TabsList,
  TabsTrigger,
  TabsContent,
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
  cn,
} from '@databricks/appkit-ui/react';
import {
  Sparkles,
  ShieldCheck,
  ArrowLeft,
  RotateCcw,
  Database,
  Lightbulb,
  MessagesSquare,
  Loader2,
  ChevronRight,
  Code2,
} from 'lucide-react';
import { fqtn, type Dataset } from '../../data/datasets';
import { TimeSeries, BA_EVENTS, fmtNum, toMs } from '../../charts';

// ── The one reliable question ────────────────────────────────────────────────────
// Scoped to exactly the two feeds the SA selects (travel card spend + social safety),
// so the question is answerable from those two tables alone — no out-of-scope joins.
// The story still lands: both alt signals roll over together, weeks before the rating
// action ("we saw it coming"), with the credit event shown only as a dashed marker.
const SUGGESTED_PROMPTS = [
  {
    short: 'Card spend & safety sentiment',
    full: 'Did air-travel card spend and Boeing safety sentiment both weaken over the last 120 days?',
  },
];

// ── Stage-ready curated answer ───────────────────────────────────────────────────
// Genie is genuinely wired to these governed feeds, but a live model can open with a
// clarifying question — not stage-ready. So the room spins briefly (real "thinking")
// then renders this tight, charted, SQL-transparent answer. The chart is REAL Delta
// data (altdata_signal_series, derived straight from the two feeds); only the prose
// is curated. Every question resolves here, so it never faceplants on stage.
const ANSWER = {
  paragraphs: [
    'Yes — both feeds rolled over together. Air-travel card spend fell from an index of 106.9 to 94.3 through April and May, while Boeing safety sentiment turned sharply more negative over the same weeks.',
    'That convergence is the early warning: the desk’s own alt data was already bearish on Boeing weeks before the rating action — no filing required.',
    'The overlay puts air-travel demand (left) against safety sentiment (right) over the last 120 days; the dashed line on the right marks the downgrade — both signals turned weeks ahead of it.',
  ],
  sql: `SELECT date_trunc('week', c.date_key)               AS week,
       AVG(c.card_spend_index)                      AS air_travel_demand,
       AVG(s.sentiment)                             AS safety_sentiment
FROM   state_street_demo_catalog.fi_demo.altfeed_travel_card_spend c
JOIN   state_street_demo_catalog.fi_demo.altfeed_social_safety  s
  ON   date_trunc('week', s.posted_at) = date_trunc('week', c.date_key)
WHERE  c.date_key >= current_date() - INTERVAL 120 DAYS
GROUP  BY 1
ORDER  BY 1;`,
};

interface Turn {
  question: string;
}

const THINKING_STEPS = ['Generating SQL over your feeds', 'Running on the warehouse', 'Charting the result'];
const STEP_MS = 430; // ~1.3s total spin — snappy, reads as a real query without dragging

/**
 * The "Genie Rooms" tab — appears once the analyst spins up a room from the
 * Datasets tab. A polished chat surface over the desk's governed feeds. The one
 * scripted question gets a brief "thinking" spin then a tight, charted,
 * SQL-transparent answer (chart = real Delta data) so it lands cleanly on stage.
 */
export function GenieRoomTab({ datasets, onBack }: { datasets: Dataset[]; onBack: () => void }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [pending, setPending] = useState<string | null>(null); // question being "thought about"
  const [stepIdx, setStepIdx] = useState(0);
  const timers = useRef<ReturnType<typeof setTimeout>[]>([]);

  // Real Delta data backing the overlay — air-travel demand + safety sentiment,
  // both derived straight from the two feeds the room is scoped to. The series
  // carries full history; the question is "last 120 days", so trim to that window
  // (and keep only the in-window event markers) to match the prompt.
  const sig = useAnalyticsQuery('altdata_signal_series');
  const all = (sig.data ?? []).map((d) => ({
    t: toMs(String(d.week_start)),
    demand: Number(d.air_travel_demand),
    sent: Number(d.safety_sentiment),
  }));
  const maxT = all.length ? all[all.length - 1].t : 0;
  const cutoff = maxT - 120 * 24 * 3600 * 1000;
  const rows = all.filter((r) => r.t >= cutoff);
  const markers = BA_EVENTS.filter((m) => m.t >= cutoff && m.t <= maxT);

  // Clear any in-flight timers on unmount.
  useEffect(() => () => timers.current.forEach(clearTimeout), []);

  const busy = pending !== null;
  const isEmpty = turns.length === 0 && !busy;

  function ask(question: string) {
    const q = question.trim();
    if (!q || busy) return;
    setPending(q);
    setStepIdx(0);
    timers.current.forEach(clearTimeout);
    timers.current = [];
    // Advance the thinking steps, then reveal the answer (~1.3s total).
    THINKING_STEPS.forEach((_, i) => {
      if (i === 0) return;
      timers.current.push(setTimeout(() => setStepIdx(i), i * STEP_MS));
    });
    timers.current.push(
      setTimeout(() => {
        setTurns((t) => [...t, { question: q }]);
        setPending(null);
      }, THINKING_STEPS.length * STEP_MS),
    );
  }

  function reset() {
    timers.current.forEach(clearTimeout);
    timers.current = [];
    setPending(null);
    setTurns([]);
  }

  return (
    <div>
      <button
        onClick={onBack}
        className="inline-flex items-center gap-1 text-sm text-muted-foreground transition-colors hover:text-foreground"
      >
        <ArrowLeft className="h-4 w-4" /> Datasets
      </button>

      {/* Room header */}
      <div className="mt-4 flex items-start gap-3">
        <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-gradient-to-br from-primary/20 to-primary/5 text-primary ring-1 ring-inset ring-primary/20">
          <Sparkles className="h-5 w-5" />
        </div>
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-2xl font-semibold tracking-tight text-foreground">FI Alt-Signal Explorer</h2>
            <Badge variant="outline" className="gap-1 text-[11px]">
              <Sparkles className="h-3 w-3" /> New Genie room
            </Badge>
          </div>
          <p className="mt-1 max-w-3xl text-sm leading-relaxed text-muted-foreground">
            A Genie space spun up over the feeds you selected — ask in plain language and get charted answers with the
            exact SQL underneath. No notebook, no copy-pasting IDs between dashboards.
          </p>
        </div>
      </div>

      {/* Scope + governance line: this is YOUR governed data, and you have access to it. */}
      <div className="mt-4 flex flex-wrap items-center gap-x-5 gap-y-2 rounded-lg border border-border bg-muted/30 px-3 py-2.5">
        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-emerald-600 dark:text-emerald-400">
          <ShieldCheck className="h-4 w-4" /> Governed by Unity Catalog · you have query + Genie access
        </span>
        <span className="inline-flex items-center gap-1.5 text-xs text-muted-foreground">
          <Database className="h-3.5 w-3.5" /> Scoped to
        </span>
        <span className="flex flex-wrap gap-1">
          {datasets.map((d) => (
            <code
              key={d.id}
              className="rounded bg-background px-2 py-0.5 font-mono text-[11px] text-muted-foreground ring-1 ring-inset ring-border"
            >
              {fqtn(d)}
            </code>
          ))}
        </span>
      </div>

      {/* Chat surface */}
      <div className="mt-5 flex h-[640px] flex-col overflow-hidden rounded-xl border border-border bg-card shadow-sm">
        {/* Surface header */}
        <div className="flex items-center justify-between border-b border-border bg-muted/30 px-4 py-2.5">
          <span className="inline-flex items-center gap-1.5 text-xs font-medium text-muted-foreground">
            <MessagesSquare className="h-3.5 w-3.5" /> Conversation
          </span>
          <Button
            variant="ghost"
            size="sm"
            onClick={reset}
            disabled={isEmpty || busy}
            className="h-7 gap-1.5 text-xs text-muted-foreground"
          >
            <RotateCcw className="h-3.5 w-3.5" /> New conversation
          </Button>
        </div>

        {/* Messages / empty state */}
        {isEmpty ? (
          <div className="flex flex-1 flex-col items-center justify-center px-6 text-center">
            <div className="flex h-12 w-12 items-center justify-center rounded-2xl bg-gradient-to-br from-primary/20 to-primary/5 text-primary ring-1 ring-inset ring-primary/20">
              <Sparkles className="h-6 w-6" />
            </div>
            <p className="mt-3 text-sm font-medium text-foreground">Ask anything about your selected feeds</p>
            <p className="mt-1 max-w-md text-xs leading-relaxed text-muted-foreground">
              Plain-language questions, charted answers, and the exact SQL underneath — grounded in your governed
              tables. Pick the starter below or type your own.
            </p>
          </div>
        ) : (
          <div className="flex-1 space-y-5 overflow-auto px-4 py-5">
            {turns.map((turn, i) => (
              <div key={i} className="space-y-4">
                <UserBubble text={turn.question} />
                <AiBubble rows={rows} markers={markers} />
              </div>
            ))}
            {busy && (
              <div className="space-y-4">
                <UserBubble text={pending!} />
                <ThinkingBubble step={stepIdx} />
              </div>
            )}
          </div>
        )}

        {/* Input panel — suggested prompt docked above the textarea */}
        <div className="border-t border-border bg-background/60 px-3 pb-3 pt-2.5">
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 text-[10px] font-medium uppercase tracking-wide text-muted-foreground/70">
              <Lightbulb className="h-3 w-3" /> Try
            </span>
            {SUGGESTED_PROMPTS.map((p) => (
              <button
                key={p.short}
                title={p.full}
                onClick={() => ask(p.full)}
                disabled={busy}
                className={cn(
                  'rounded-full border border-border bg-card px-2.5 py-1 text-xs text-muted-foreground transition-colors',
                  'hover:border-primary/40 hover:bg-primary/[0.04] hover:text-primary disabled:cursor-not-allowed disabled:opacity-50',
                )}
              >
                {p.short}
              </button>
            ))}
          </div>
          <GenieChatInput
            onSend={ask}
            disabled={busy}
            placeholder="Ask about the alt-data signals and Boeing’s spread…"
          />
        </div>
      </div>
    </div>
  );
}

// ── Bubbles ──────────────────────────────────────────────────────────────────────
function UserBubble({ text }: { text: string }) {
  return (
    <div className="flex items-start justify-end gap-2.5">
      <div className="max-w-[78%] rounded-2xl rounded-tr-sm bg-primary px-4 py-2.5 text-sm leading-relaxed text-primary-foreground shadow-sm">
        {text}
      </div>
      <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-primary text-[10px] font-semibold text-primary-foreground">
        You
      </div>
    </div>
  );
}

function ThinkingBubble({ step }: { step: number }) {
  return (
    <div className="flex items-start gap-2.5">
      <AiAvatar />
      <div className="rounded-2xl rounded-tl-sm bg-muted px-4 py-3 text-sm text-muted-foreground">
        <span className="flex items-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-primary" />
          {THINKING_STEPS[step]}
          <span className="inline-flex gap-0.5">
            <Dot delay="0ms" />
            <Dot delay="150ms" />
            <Dot delay="300ms" />
          </span>
        </span>
      </div>
    </div>
  );
}

function Dot({ delay }: { delay: string }) {
  return (
    <span
      className="inline-block h-1 w-1 animate-bounce rounded-full bg-muted-foreground/60"
      style={{ animationDelay: delay }}
    />
  );
}

function AiAvatar() {
  return (
    <div className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-muted text-[10px] font-semibold text-muted-foreground ring-1 ring-inset ring-border">
      AI
    </div>
  );
}

function AiBubble({
  rows,
  markers,
}: {
  rows: { t: number; demand: number; sent: number }[];
  markers: { t: number; label: string }[];
}) {
  return (
    <div className="flex items-start gap-2.5">
      <AiAvatar />
      <div className="min-w-0 max-w-[88%] flex-1 space-y-3 rounded-2xl rounded-tl-sm bg-muted px-4 py-3.5">
        {/* Prose */}
        <div className="space-y-2 text-sm leading-relaxed text-foreground">
          {ANSWER.paragraphs.map((p, i) => (
            <p key={i}>{p}</p>
          ))}
        </div>

        {/* SQL disclosure */}
        <SqlDisclosure sql={ANSWER.sql} />

        {/* Chart / table — both from the two scoped feeds */}
        <OverlayResult rows={rows} markers={markers} />
      </div>
    </div>
  );
}

function SqlDisclosure({ sql }: { sql: string }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="rounded-lg border border-border bg-background">
      <button
        onClick={() => setOpen((o) => !o)}
        className="flex w-full items-center gap-1.5 px-3 py-2 text-left text-xs font-medium text-muted-foreground transition-colors hover:text-foreground"
      >
        <ChevronRight className={cn('h-3.5 w-3.5 transition-transform', open && 'rotate-90')} />
        <Code2 className="h-3.5 w-3.5" /> SQL Query
      </button>
      {open && (
        <pre className="overflow-auto border-t border-border px-3 py-2.5 text-[11px] leading-relaxed text-muted-foreground">
          <code>{sql}</code>
        </pre>
      )}
    </div>
  );
}

const fmtSent = (v: number) => v.toFixed(2);

function OverlayResult({
  rows,
  markers,
}: {
  rows: { t: number; demand: number; sent: number }[];
  markers: { t: number; label: string }[];
}) {
  return (
    <Tabs defaultValue="chart" className="rounded-lg border border-border bg-background p-2.5">
      <TabsList className="h-8">
        <TabsTrigger value="chart" className="text-xs">
          Chart
        </TabsTrigger>
        <TabsTrigger value="table" className="text-xs">
          Table
        </TabsTrigger>
      </TabsList>
      <TabsContent value="chart" className="pt-2">
        <TimeSeries
          data={rows}
          height={220}
          series={[
            { key: 'demand', label: 'Air-travel demand (index)' },
            { key: 'sent', label: 'Safety sentiment', yAxis: 'right', dashed: true },
          ]}
          markers={markers}
          yFmt={fmtNum}
          yFmtRight={fmtSent}
          yDomain={[85, 120]}
          rightDomain={[-0.8, 0.3]}
        />
      </TabsContent>
      <TabsContent value="table" className="pt-2">
        <div className="max-h-[220px] overflow-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="text-xs">Week</TableHead>
                <TableHead className="text-right text-xs">Air-travel demand</TableHead>
                <TableHead className="text-right text-xs">Safety sentiment</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r) => (
                <TableRow key={r.t}>
                  <TableCell className="text-xs">{new Date(r.t).toISOString().slice(0, 10)}</TableCell>
                  <TableCell className="text-right text-xs tabular-nums">{r.demand.toFixed(1)}</TableCell>
                  <TableCell className="text-right text-xs tabular-nums">{r.sent.toFixed(2)}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      </TabsContent>
    </Tabs>
  );
}
