/**
 * Intake (SUBMIT stage). The entry point of the lifecycle — where knowledge is
 * created / uploaded and enters governance. Distinct from Sanitize (the review
 * console): here you SUBMIT, and everything you submit lands in sanitization,
 * because nothing is discoverable until it has been cleared.
 *
 *  - Upload a document → it becomes an in-sanitization asset and appears in the
 *    Sanitize queue.
 *  - Source connectors: the systems the corpus auto-ingests from.
 *  - What you just submitted, with a link into Sanitize.
 *
 * Styled with the shared library/research design system (see libraryTheme):
 * warm paper surface, hairline borders, flat (no shadows), amber = the single
 * accent, serif headings + big stat numbers.
 */
import { useCallback, useEffect, useRef, useState } from 'react';
import {
  Inbox,
  UploadCloud,
  Loader2,
  CheckCircle2,
  ArrowRight,
  FileText,
  Plug,
  Clock3,
  X,
} from 'lucide-react';
import { useNavigate } from 'react-router';
import {
  uploadIntake,
  fetchIntakeSources,
  fetchSourceFiles,
  syncSourceFiles,
  type IntakeSourcesResult,
  type IntakeSource,
  type SourceFile,
} from '@/lib/returns';
import { extractPdfText } from '@/lib/pdfText';
import { dataMutated } from '@/lib/events';
import { ChevronHeader } from '@/shell/ChevronHeader';
import { TierBadge } from '@/shared/badges';
import { PAL, SERIF, hairline, amberWash } from '@/shared/libraryTheme';

// Classification-tier hues for the per-source ingest mix bar.
const TIER_HUE = { Public: '#16a34a', Internal: '#2563eb', Confidential: '#d97706', Restricted: '#7c3aed' } as const;
type TierName = keyof typeof TIER_HUE;
// Default-tier chip hues (each source has a default confidentiality tier at ingest).
const DEFAULT_TIER_HUE: Record<string, string> = { Blue: '#2563eb', Yellow: '#d97706', Green: '#16a34a', Purple: '#7c3aed' };

type Submitted = { id: string; title: string; tier: number };

// A flat card on the paper surface — white, hairline border, no shadow.
const cardStyle: React.CSSProperties = {
  background: PAL.surface,
  border: hairline,
  borderRadius: 8,
};

export function IntakeView() {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [submitted, setSubmitted] = useState<Submitted[]>([]);
  const [error, setError] = useState<string | null>(null);

  const submitFiles = useCallback(
    async (files: FileList | File[]) => {
      const list = Array.from(files);
      if (list.length === 0) return;
      setBusy(true);
      setError(null);
      try {
        for (const f of list) {
          // Extract text in the browser so ANY dropped PDF is sanitizable.
          // Empty string → server falls back to baked-in demo text by name.
          const docText = await extractPdfText(f);
          const r = await uploadIntake({ filename: f.name, docText: docText || undefined });
          setSubmitted((prev) => [{ id: r.id, title: r.title, tier: r.tier }, ...prev].slice(0, 12));
        }
        // Notify the rest of the app (Sanitize queue → "Uploaded Today", the
        // Connected-sources tiles) so a just-uploaded doc appears without a
        // manual reload.
        dataMutated.emit();
      } catch (e) {
        setError((e as Error).message);
      } finally {
        setBusy(false);
      }
    },
    [],
  );

  return (
    <div className="h-full flex flex-col">
      <ChevronHeader active="submit" />
      <div className="flex-1 min-h-0 overflow-y-auto">
      <div className="mx-auto w-full max-w-5xl px-6 py-8">

      {/* Everything below the step nav sits on one warm paper surface. */}
      <div
        className="p-5 sm:p-7 space-y-7"
        style={{ background: PAL.paper, color: PAL.navy, border: hairline, borderRadius: 16 }}
      >
        <div>
          <h1
            className="text-[26px] font-semibold flex items-center gap-2 leading-none"
            style={{ fontFamily: SERIF, color: PAL.navy }}
          >
            <Inbox className="size-6" style={{ color: PAL.amber }} /> Intake
          </h1>
          <p className="text-sm mt-1.5 max-w-2xl" style={{ color: PAL.muted }}>
            Submit knowledge into the governed lifecycle. Anything you upload enters
            sanitization first — nothing is discoverable until it has been cleared.
          </p>
        </div>

        {/* Upload dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            if (e.dataTransfer.files?.length) void submitFiles(e.dataTransfer.files);
          }}
          onClick={() => inputRef.current?.click()}
          className="p-10 text-center cursor-pointer transition-colors"
          style={{
            border: `1.5px dashed ${dragOver ? PAL.amber : PAL.border}`,
            borderRadius: 12,
            background: dragOver ? amberWash(6) : PAL.surface,
          }}
          role="button"
          aria-label="Upload documents"
        >
          <input
            ref={inputRef}
            type="file"
            multiple
            className="hidden"
            onChange={(e) => {
              if (e.target.files?.length) void submitFiles(e.target.files);
              e.target.value = '';
            }}
          />
          <div className="flex flex-col items-center gap-2">
            {busy ? (
              <Loader2 className="size-8 animate-spin" style={{ color: PAL.amber }} />
            ) : (
              <UploadCloud className="size-8" style={{ color: PAL.muted }} />
            )}
            <div className="text-base font-medium" style={{ color: PAL.navy }}>
              {busy ? 'Submitting…' : 'Drop documents here, or click to browse'}
            </div>
            <div className="text-xs" style={{ color: PAL.muted }}>
              PDF, PPTX, DOCX, XLSX — each becomes an in-sanitization asset
            </div>
          </div>
        </div>
        {error ? (
          <div className="text-sm" style={{ color: '#B4373A' }}>
            Upload failed: {error}
          </div>
        ) : null}

        {/* Just submitted */}
        {submitted.length > 0 ? (
          <div className="p-4" style={cardStyle}>
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold flex items-center gap-2" style={{ color: PAL.navy }}>
                <CheckCircle2 className="size-4" style={{ color: PAL.sage }} /> Submitted to sanitization
              </div>
              <button
                onClick={() => navigate('/operations')}
                className="text-xs font-medium inline-flex items-center gap-1 hover:underline"
                style={{ color: PAL.amber }}
              >
                Open Sanitize <ArrowRight className="size-3.5" />
              </button>
            </div>
            <ul className="mt-3">
              {submitted.map((s) => (
                <li
                  key={s.id}
                  className="flex items-center gap-2 py-2 text-sm"
                  style={{ borderTop: hairline }}
                >
                  <FileText className="size-4 shrink-0" style={{ color: PAL.muted }} />
                  <span className="truncate flex-1" style={{ color: PAL.navy }}>
                    {s.title}
                  </span>
                  <TierBadge tier={s.tier} />
                  <span className="text-[11px]" style={{ color: PAL.muted }}>
                    in sanitization
                  </span>
                </li>
              ))}
            </ul>
          </div>
        ) : null}

        {/* Connected sources — configured once at ingest; governance (default
            tier · schedule · scope) is set per source before anything is reusable. */}
        <ConnectedSources />
      </div>
      </div>
      </div>
    </div>
  );
}

// ----------------------------------------------------------------------------
// Connected sources — the "Configure data sources" view: connect the firm's
// repositories once, with governance (default tier · schedule · scope) set per
// source at ingest. Each card shows docs synced and how many are not synced yet.
// ----------------------------------------------------------------------------
function initials(name: string): string {
  const parts = name.split(' ').filter(Boolean);
  if (parts.length >= 2) return (parts[0][0] + parts[1][0]).toUpperCase();
  return name.slice(0, 2).toUpperCase();
}

function ConnectedSources() {
  const [data, setData] = useState<IntakeSourcesResult | null>(null);
  const [active, setActive] = useState<IntakeSource | null>(null);

  const load = useCallback(() => {
    void fetchIntakeSources().then(setData).catch(() => {});
  }, []);
  useEffect(() => {
    load();
    return dataMutated.subscribe(load);
  }, [load]);

  const s = data?.stats;
  // The five headline tiles (top panel). "New this week" is the actionable one
  // (landed but not yet synced) — accented so the admin sees there's work.
  const stats: { value: string; label: string; hint: string; accent?: boolean }[] = [
    { value: (s?.totalSynced ?? 0).toLocaleString(), label: 'Documents synced', hint: 'across all sources' },
    { value: String(s?.sourcesSynced ?? 0), label: 'Sources synced', hint: 'connected & ingesting' },
    { value: (s?.syncedLastHour ?? 0).toLocaleString(), label: 'Synced in last hour', hint: 'recent ingest' },
    { value: (s?.newThisWeek ?? 0).toLocaleString(), label: 'New this week', hint: 'landed · not yet synced', accent: true },
    { value: (s?.awaitingSanitization ?? 0).toLocaleString(), label: 'Awaiting sanitization', hint: 'in the Sanitize queue' },
  ];
  const tierLegend = Object.entries(TIER_HUE) as [TierName, string][];
  const sources = data?.sources ?? [];

  return (
    <div>
      <div className="text-sm font-semibold mb-1 flex items-center gap-2" style={{ color: PAL.navy }}>
        <Plug className="size-4" style={{ color: PAL.muted }} /> Connected sources
        <span className="text-xs font-normal" style={{ color: PAL.muted }}>
          · auto-ingested via Lakeflow Connect — click a source to browse &amp; sync newly-landed files
        </span>
      </div>

      {/* Headline tiles (top panel) */}
      <div className="grid grid-cols-2 md:grid-cols-5 gap-3 mt-3">
        {stats.map((st) => (
          <div key={st.label} className="p-3.5" style={cardStyle}>
            <div className="font-semibold tabular-nums leading-none" style={{ fontFamily: SERIF, fontSize: 24, color: st.accent ? PAL.amber : PAL.navy }}>
              {st.value}
            </div>
            <div className="text-[12px] mt-1.5 font-medium" style={{ color: PAL.navy }}>
              {st.label}
            </div>
            <div className="text-[11px] mt-0.5" style={{ color: PAL.muted }}>
              {st.hint}
            </div>
          </div>
        ))}
      </div>

      {/* Source cards — each clickable */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3 mt-3">
        {sources.map((c) => {
          const mixTotal = c.mix.reduce((a, b) => a + b, 0) || 1;
          return (
            <button
              key={c.name}
              onClick={() => setActive(c)}
              className="p-4 flex flex-col gap-3 text-left transition-colors hover:border-current"
              style={cardStyle}
              title={`Browse ${c.name} and sync newly-landed files`}
            >
              <div className="flex items-start gap-2.5">
                <span
                  className="inline-flex items-center justify-center shrink-0 rounded-lg text-[12px] font-semibold"
                  style={{ width: 36, height: 36, background: `color-mix(in srgb, ${c.color} 14%, #FFFFFF)`, color: c.color }}
                >
                  {initials(c.name)}
                </span>
                <div className="min-w-0 flex-1">
                  <div className="text-sm font-semibold truncate" style={{ color: PAL.navy }}>
                    {c.name}
                  </div>
                  <div className="text-[11.5px] truncate" style={{ color: PAL.muted }}>
                    {c.type}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1.5 text-[11px]" style={{ color: PAL.sage }}>
                <span className="size-1.5 rounded-full" style={{ background: PAL.sage }} /> Connected · sync {c.sync}
              </div>

              <div className="flex items-baseline gap-2">
                <span className="font-semibold tabular-nums leading-none" style={{ fontFamily: SERIF, fontSize: 22, color: PAL.navy }}>
                  {c.synced.toLocaleString()}
                </span>
                <span className="text-[11.5px]" style={{ color: PAL.muted }}>docs synced</span>
              </div>
              <div className="text-[11.5px] -mt-1.5 flex items-center gap-1.5" style={{ color: c.unsynced > 0 ? PAL.amber : PAL.muted }}>
                <Clock3 className="size-3" />
                {c.unsynced.toLocaleString()} not synced yet
              </div>

              {/* Classification-tier mix bar */}
              <div className="flex h-2 overflow-hidden rounded-full" style={{ background: PAL.track }} title="Confidentiality-tier mix">
                {c.mix.map((v, i) => {
                  const hue = Object.values(TIER_HUE)[i];
                  return <span key={i} style={{ width: `${(v / mixTotal) * 100}%`, background: hue }} />;
                })}
              </div>

              <div className="flex items-center gap-2 text-[11px]">
                <span style={{ color: PAL.muted }}>Default</span>
                <span className="inline-flex items-center gap-1 rounded-full px-2 py-0.5 font-medium" style={{ background: `color-mix(in srgb, ${DEFAULT_TIER_HUE[c.defaultTier]} 12%, #FFFFFF)`, color: DEFAULT_TIER_HUE[c.defaultTier] }}>
                  <span className="size-1.5 rounded-full" style={{ background: DEFAULT_TIER_HUE[c.defaultTier] }} /> {c.defaultTier}
                </span>
                <span className="inline-flex items-center rounded-full px-2 py-0.5 font-medium" style={{ background: PAL.track, color: PAL.navy }}>
                  {c.schedule}
                </span>
              </div>

              <div className="text-[11px] truncate" style={{ color: PAL.muted }}>
                Scope: {c.scope}
              </div>
            </button>
          );
        })}

        {/* Add data source */}
        <div className="p-4 flex flex-col items-center justify-center text-center gap-1" style={{ border: `1px dashed ${PAL.border}`, borderRadius: 8, background: PAL.paper }}>
          <span className="text-lg leading-none" style={{ color: PAL.muted }}>+</span>
          <div className="text-sm font-semibold" style={{ color: PAL.navy }}>Add data source</div>
          <div className="text-[11px]" style={{ color: PAL.muted }}>Box · S3 · Salesforce Files · Slack</div>
        </div>
      </div>

      {/* Tier legend */}
      <div className="flex flex-wrap items-center gap-3 mt-3 text-[11px]" style={{ color: PAL.muted }}>
        <span>Tier mix:</span>
        {tierLegend.map(([label, hue]) => (
          <span key={label} className="inline-flex items-center gap-1.5">
            <span className="size-2 rounded-full" style={{ background: hue }} /> {label}
          </span>
        ))}
      </div>

      {active && (
        <SourceFilesModal
          source={active}
          onClose={() => setActive(null)}
          onSynced={load}
        />
      )}
    </div>
  );
}

// ----------------------------------------------------------------------------
// Source file picker — opens on a source card. Lists that source's files
// (newly-landed / not-synced first, selectable), and syncs the selected ones
// into the sanitization queue.
// ----------------------------------------------------------------------------
const TIER_COLOUR_HUE: Record<string, string> = {
  Green: '#16a34a', Blue: '#2563eb', Yellow: '#d97706', Purple: '#7c3aed', Unclassified: '#94a3b8',
};

function SourceFilesModal({
  source,
  onClose,
  onSynced,
}: {
  source: IntakeSource;
  onClose: () => void;
  onSynced: () => void;
}) {
  const [files, setFiles] = useState<SourceFile[] | null>(null);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [syncing, setSyncing] = useState(false);

  const load = useCallback(() => {
    void fetchSourceFiles(source.name).then(setFiles).catch(() => setFiles([]));
  }, [source.name]);
  useEffect(load, [load]);

  const unsynced = (files ?? []).filter((f) => !f.synced);
  const synced = (files ?? []).filter((f) => f.synced);
  const allSelected = unsynced.length > 0 && unsynced.every((f) => selected.has(f.docId));

  const toggle = (id: string) =>
    setSelected((prev) => {
      const n = new Set(prev);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const toggleAll = () =>
    setSelected(allSelected ? new Set() : new Set(unsynced.map((f) => f.docId)));

  async function sync() {
    if (selected.size === 0) return;
    setSyncing(true);
    try {
      await syncSourceFiles([...selected]);
      dataMutated.emit(); // refresh Sanitize queue + funnel elsewhere
      setSelected(new Set());
      load(); // selected files move into the synced list
      onSynced(); // refresh the source cards + headline tiles
    } finally {
      setSyncing(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'rgba(26,43,76,0.35)' }}
      onClick={onClose}
    >
      <div
        className="w-full max-w-2xl max-h-[85vh] flex flex-col overflow-hidden"
        style={{ background: PAL.paper, border: hairline, borderRadius: 16 }}
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start gap-3 p-5" style={{ borderBottom: hairline }}>
          <span
            className="inline-flex items-center justify-center shrink-0 rounded-lg text-[12px] font-semibold"
            style={{ width: 36, height: 36, background: `color-mix(in srgb, ${source.color} 14%, #FFFFFF)`, color: source.color }}
          >
            {initials(source.name)}
          </span>
          <div className="min-w-0 flex-1">
            <div className="text-base font-semibold leading-tight" style={{ color: PAL.navy }}>
              {source.name}
            </div>
            <div className="text-[12px]" style={{ color: PAL.muted }}>
              {source.type} · {unsynced.length} newly landed · {synced.length} already synced
            </div>
          </div>
          <button onClick={onClose} className="shrink-0 p-1 rounded-md hover:bg-black/5" aria-label="Close" style={{ color: PAL.muted }}>
            <X className="size-5" />
          </button>
        </div>

        {/* Body */}
        <div className="flex-1 overflow-y-auto p-5 space-y-4">
          {files === null ? (
            <div className="flex items-center gap-2 justify-center py-12 text-sm" style={{ color: PAL.muted }}>
              <Loader2 className="size-4 animate-spin" /> Reading files from {source.name}…
            </div>
          ) : (
            <>
              {/* Not synced — selectable */}
              <div>
                <div className="flex items-center justify-between mb-2">
                  <div className="text-[11px] font-semibold uppercase tracking-wide" style={{ color: PAL.amber, letterSpacing: '0.06em' }}>
                    Newly landed · not synced ({unsynced.length})
                  </div>
                  {unsynced.length > 0 && (
                    <button onClick={toggleAll} className="text-[11px] font-medium" style={{ color: PAL.amber }}>
                      {allSelected ? 'Clear all' : 'Select all'}
                    </button>
                  )}
                </div>
                {unsynced.length === 0 ? (
                  <div className="text-[12px] px-3 py-3" style={{ color: PAL.muted, background: PAL.surface, border: hairline, borderRadius: 8 }}>
                    Nothing new — this source is fully synced.
                  </div>
                ) : (
                  <ul className="space-y-1.5">
                    {unsynced.map((f) => (
                      <li key={f.docId}>
                        <label
                          className="flex items-center gap-2.5 px-3 py-2 cursor-pointer"
                          style={{ background: selected.has(f.docId) ? amberWash(8) : PAL.surface, border: hairline, borderRadius: 8 }}
                        >
                          <input
                            type="checkbox"
                            checked={selected.has(f.docId)}
                            onChange={() => toggle(f.docId)}
                            style={{ accentColor: PAL.amber }}
                          />
                          <FileText className="size-4 shrink-0" style={{ color: PAL.muted }} />
                          <span className="min-w-0 flex-1">
                            <span className="block text-[13px] font-medium truncate" style={{ color: PAL.navy }}>
                              {f.title}
                            </span>
                            <span className="block text-[11px]" style={{ color: PAL.muted }}>
                              {f.docType} · {f.industry}
                            </span>
                          </span>
                        </label>
                      </li>
                    ))}
                  </ul>
                )}
              </div>

              {/* Already synced — read-only */}
              {synced.length > 0 && (
                <details>
                  <summary className="cursor-pointer text-[11px] font-semibold uppercase tracking-wide" style={{ color: PAL.muted, letterSpacing: '0.06em' }}>
                    Already synced ({synced.length})
                  </summary>
                  <ul className="mt-2 space-y-1">
                    {synced.slice(0, 50).map((f) => (
                      <li key={f.docId} className="flex items-center gap-2 px-3 py-1.5 text-[12px]" style={{ color: PAL.muted }}>
                        <CheckCircle2 className="size-3.5 shrink-0" style={{ color: PAL.sage }} />
                        <span className="truncate flex-1" style={{ color: PAL.navy }}>{f.title}</span>
                        <span
                          className="shrink-0 inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] font-medium"
                          style={{ background: `color-mix(in srgb, ${TIER_COLOUR_HUE[f.tier] ?? '#94a3b8'} 14%, #FFFFFF)`, color: TIER_COLOUR_HUE[f.tier] ?? '#94a3b8' }}
                        >
                          {f.tier}
                        </span>
                      </li>
                    ))}
                  </ul>
                </details>
              )}
            </>
          )}
        </div>

        {/* Footer */}
        <div className="flex items-center justify-between gap-3 p-4" style={{ borderTop: hairline }}>
          <span className="text-[12px]" style={{ color: PAL.muted }}>
            {selected.size} selected
          </span>
          <div className="flex items-center gap-2">
            <button
              onClick={onClose}
              className="px-3 py-2 text-sm font-medium rounded-lg transition-colors"
              style={{ background: PAL.surface, border: hairline, color: PAL.navy }}
            >
              Close
            </button>
            <button
              onClick={sync}
              disabled={selected.size === 0 || syncing}
              className="inline-flex items-center gap-1.5 px-4 py-2 text-sm font-medium rounded-lg disabled:opacity-50 hover:opacity-90 transition-opacity"
              style={{ background: PAL.amber, color: '#FFFFFF' }}
            >
              {syncing ? <Loader2 className="size-4 animate-spin" /> : <UploadCloud className="size-4" />}
              Sync {selected.size > 0 ? `${selected.size} file${selected.size === 1 ? '' : 's'}` : 'files'}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
