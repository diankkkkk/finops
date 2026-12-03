/**
 * Full-screen document viewer. Opens the actual artefact (rendered slide /
 * doc / model preview) large, with optional redaction overlays you can toggle
 * and hover to inspect. Used by Sanitize (review the original + boxes) and
 * Discover (open the published, sanitized version).
 *
 * Controlled: parent owns `open` and the asset; this component just renders.
 */
import { useEffect, useState } from 'react';
import { Flag, Star, X } from 'lucide-react';
import type { DetectedEntity, RedactionBox } from './types';
import { entityColor, entityLabel, sanitizedToken, TierBadge, prettySource } from './badges';
import { artefactFor } from './artefact';
import { fetchAssetFeedback, rateAsset, flagAsset, type AssetFeedback } from '@/lib/returns';

export type ViewerAsset = {
  id: string;
  title: string;
  confidentialityTier: number | null;
  sourceSystem: string | null;
  nativeFileType: string | null;
  contentType?: string | null;
  format?: string | null;
  assetCategory?: string | null;
  engagementName: string | null;
  authorName: string | null;
  practice: string | null;
  previewUri: string | null;
  beforePreviewUri?: string | null;
  afterPreviewUri?: string | null;
  detectedEntities?: DetectedEntity[];
  redactionBoxCoords?: RedactionBox[];
};

export function DocumentViewer({
  asset,
  variant,
  showBoxes = true,
  showFeedback = false,
  onClose,
}: {
  asset: ViewerAsset;
  /** 'original' shows the page with redaction boxes; 'sanitized' blacks them out. */
  variant: 'original' | 'sanitized';
  showBoxes?: boolean;
  /** Discover: show the rate-this-result + flag-as-stale feedback bar. */
  showFeedback?: boolean;
  onClose: () => void;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  // Resolve the realistic page screenshot + its redaction zones for this kind
  // of artefact (slide / document / contract / invoice / spreadsheet / …).
  const artefact = artefactFor(asset);
  const img = artefact.imageUrl;
  // This lightweight preview shows page 1 only; overlay just page-1 boxes.
  const boxes = artefact.boxes.filter((b) => (b.page ?? 1) === 1);
  const entityTypes = [...new Set(boxes.map((b) => b.entity_type))];
  const sanitized = variant === 'sanitized';
  const isFramework =
    /framework/i.test(asset.assetCategory ?? '') || /framework|one[- ]?pager/i.test(asset.format ?? '');
  const publishedForm = isFramework ? 'Generalized framework' : 'Sanitized document';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4 sm:p-8"
      style={{ background: 'color-mix(in oklch, var(--foreground) 55%, transparent)' }}
      onClick={onClose}
    >
      <div
        className="bg-card rounded-2xl shadow-2xl w-full max-w-5xl max-h-full flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 px-5 py-4 border-b border-border">
          <div className="min-w-0">
            <div className="text-base font-semibold leading-tight truncate">{asset.title}</div>
            <div className="mt-1.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
              {sanitized && (
                <span
                  className="inline-flex items-center rounded-full px-2 py-0.5 text-[10px] font-semibold"
                  style={{
                    background: isFramework
                      ? 'color-mix(in srgb, #C9622C 14%, transparent)'
                      : 'color-mix(in srgb, #5B7A6D 16%, transparent)',
                    color: isFramework ? '#C9622C' : '#4b6459',
                  }}
                  title={
                    isFramework
                      ? 'Generalized into a reusable framework — client specifics removed'
                      : 'Sanitized for governed reuse — sensitive values replaced with placeholders'
                  }
                >
                  {publishedForm}
                </span>
              )}
              <TierBadge tier={asset.confidentialityTier} />
              {asset.sourceSystem && <span>{prettySource(asset.sourceSystem)}</span>}
              {asset.nativeFileType && <span className="font-mono">{asset.nativeFileType}</span>}
              {asset.engagementName && <span>{asset.engagementName}</span>}
              {asset.authorName && <span>{asset.authorName}</span>}
            </div>
          </div>
          <button
            onClick={onClose}
            className="shrink-0 rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
            aria-label="Close"
          >
            <X className="size-5" />
          </button>
        </div>

        {/* Document */}
        <div className="flex-1 min-h-0 overflow-auto bg-muted/40 p-5 flex items-start justify-center">
          {img ? (
            <div className="relative w-full max-w-3xl shadow-lg rounded-lg overflow-hidden bg-white">
              <img src={img} alt={asset.title} className="w-full block" />
              {showBoxes &&
                boxes.map((b, i) =>
                  sanitized ? (
                    // Published (sanitized) view: each sensitive value is replaced
                    // with a neutral placeholder token — a governed, reusable
                    // asset, not a raw redaction bar.
                    <span
                      key={i}
                      className="absolute flex items-center justify-center overflow-hidden"
                      style={{
                        left: `${b.x * 100}%`,
                        top: `${b.y * 100}%`,
                        width: `${b.w * 100}%`,
                        height: `${b.h * 100}%`,
                        background: '#eef1f5',
                        border: '1px dashed #a9b2bf',
                        borderRadius: 3,
                      }}
                      title={entityLabel(b.entity_type)}
                    >
                      <span
                        className="truncate px-0.5 font-medium leading-none"
                        style={{ fontSize: 9, color: '#5b6672' }}
                      >
                        {sanitizedToken(b.entity_type)}
                      </span>
                    </span>
                  ) : (
                    // Review view: colored outlines, hover for the field type.
                    <span
                      key={i}
                      className="absolute group"
                      style={{
                        left: `${b.x * 100}%`,
                        top: `${b.y * 100}%`,
                        width: `${b.w * 100}%`,
                        height: `${b.h * 100}%`,
                        border: `2px solid ${entityColor(b.entity_type)}`,
                        background: `${entityColor(b.entity_type)}26`,
                        borderRadius: 2,
                      }}
                    >
                      <span
                        className="absolute -top-5 left-0 whitespace-nowrap rounded px-1 text-[10px] font-medium opacity-0 group-hover:opacity-100 transition-opacity z-10"
                        style={{ background: entityColor(b.entity_type), color: '#fff' }}
                      >
                        {entityLabel(b.entity_type)}
                      </span>
                    </span>
                  ),
                )}
            </div>
          ) : (
            <div className="text-sm text-muted-foreground py-16">No preview available.</div>
          )}
        </div>

        {/* Discover feedback — rate the recommendation + flag stale/inaccurate */}
        {showFeedback && <FeedbackBar assetId={asset.id} />}

        {/* Legend / footer */}
        {showBoxes && entityTypes.length > 0 && (
          <div className="px-5 py-3 border-t border-border flex flex-wrap items-center gap-4 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">
              {sanitized
                ? `${boxes.length} fields redacted`
                : `${boxes.length} sensitive fields detected`}
            </span>
            {entityTypes.map((t) => {
              const n = boxes.filter((b) => b.entity_type === t).length;
              return (
                <span key={t} className="inline-flex items-center gap-1.5">
                  <span className="inline-block size-2.5 rounded-sm" style={{ background: entityColor(t) }} />
                  {entityLabel(t)} ({n})
                </span>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}

// ── Discover feedback bar ─────────────────────────────────────────────────────
// Two independent signals captured per (asset, user):
//  • relevance / applicability (1–5) — how useful this recommendation was.
//    This rates the TOOL's suggestion, not the asset's own quality.
//  • flag — the asset looks out-of-date or inaccurate; routes to a curator.
const FLAG_REASONS: [string, string][] = [
  ['out_of_date', 'Out of date'],
  ['inaccurate', 'Inaccurate'],
];

function FeedbackBar({ assetId }: { assetId: string }) {
  const [fb, setFb] = useState<AssetFeedback | null>(null);
  const [saving, setSaving] = useState(false);
  const [flagOpen, setFlagOpen] = useState(false);

  useEffect(() => {
    let live = true;
    setFb(null);
    fetchAssetFeedback(assetId)
      .then((f) => live && setFb(f))
      .catch(() => live && setFb({ relevance: null, applicability: null, flagged: false, flagReason: null, flagNote: null }));
    return () => {
      live = false;
    };
  }, [assetId]);

  const rate = async (patch: { relevance?: number; applicability?: number }) => {
    setSaving(true);
    try {
      setFb(await rateAsset(assetId, patch));
    } finally {
      setSaving(false);
    }
  };
  const setFlag = async (flagged: boolean, reason?: string) => {
    setSaving(true);
    try {
      setFb(await flagAsset(assetId, { flagged, reason: reason ?? null }));
      if (!flagged) setFlagOpen(false);
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="px-5 py-3 border-t border-border flex flex-wrap items-center gap-x-6 gap-y-2">
      <span className="text-xs font-medium text-foreground">Rate this result</span>
      <StarRow
        label="Relevance"
        value={fb?.relevance ?? 0}
        disabled={saving || !fb}
        onRate={(n) => rate({ relevance: n })}
      />
      <StarRow
        label="Applicability"
        value={fb?.applicability ?? 0}
        disabled={saving || !fb}
        onRate={(n) => rate({ applicability: n })}
      />
      <span className="text-[10px] text-muted-foreground">Feedback on the recommendation, not the document</span>

      <div className="ml-auto flex items-center gap-2">
        {fb?.flagged ? (
          <div className="flex items-center gap-2">
            <span
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium"
              style={{ background: 'color-mix(in srgb, #e11d48 12%, transparent)', color: '#e11d48' }}
            >
              <Flag className="size-3" />
              Flagged: {FLAG_REASONS.find(([v]) => v === fb.flagReason)?.[1] ?? 'review'}
            </span>
            <button
              onClick={() => setFlag(false)}
              disabled={saving}
              className="text-[11px] text-muted-foreground hover:text-foreground underline"
            >
              Undo
            </button>
          </div>
        ) : flagOpen ? (
          <div className="flex items-center gap-1.5">
            <span className="text-[11px] text-muted-foreground">Flag as:</span>
            {FLAG_REASONS.map(([v, l]) => (
              <button
                key={v}
                onClick={() => setFlag(true, v)}
                disabled={saving}
                className="rounded-full px-2.5 py-1 text-[11px] font-medium border transition-colors"
                style={{ borderColor: '#e11d48', color: '#e11d48' }}
              >
                {l}
              </button>
            ))}
            <button onClick={() => setFlagOpen(false)} className="text-muted-foreground" aria-label="Cancel flag">
              <X className="size-3.5" />
            </button>
          </div>
        ) : (
          <button
            onClick={() => setFlagOpen(true)}
            className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium border border-border text-muted-foreground hover:text-foreground transition-colors"
            title="Flag this asset as out-of-date or inaccurate"
          >
            <Flag className="size-3" /> Flag out-of-date / inaccurate
          </button>
        )}
      </div>
    </div>
  );
}

function StarRow({
  label,
  value,
  disabled,
  onRate,
}: {
  label: string;
  value: number;
  disabled?: boolean;
  onRate: (n: number) => void;
}) {
  const [hover, setHover] = useState(0);
  const shown = hover || value;
  return (
    <div className="flex items-center gap-1.5">
      <span className="text-[11px] text-muted-foreground w-[76px]">{label}</span>
      <div className="flex items-center" onMouseLeave={() => setHover(0)}>
        {[1, 2, 3, 4, 5].map((n) => (
          <button
            key={n}
            type="button"
            disabled={disabled}
            onMouseEnter={() => setHover(n)}
            onClick={() => onRate(n)}
            className="p-0.5 disabled:cursor-default"
            aria-label={`${label} ${n} of 5`}
          >
            <Star
              className="size-4"
              style={{
                fill: n <= shown ? '#C9622C' : 'transparent',
                color: n <= shown ? '#C9622C' : '#c4c0b4',
              }}
            />
          </button>
        ))}
      </div>
    </div>
  );
}
