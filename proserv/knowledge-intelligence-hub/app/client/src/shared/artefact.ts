/**
 * Maps an asset to a realistic page screenshot + its redaction zones.
 *
 * We don't render 400 unique files. Instead we ship one believable page per
 * document kind (slide, document, contract, invoice, spreadsheet, microsite,
 * notebook, publication) with 6-12 baked-in redaction zones. An asset picks
 * its template from format + content type (so a contract shows a contract, an
 * invoice shows an invoice), and the viewer overlays the matching boxes.
 *
 * The Northstar hero deck keeps its own bespoke before/after renders; for it
 * we defer to the asset's own preview/box data when present.
 */
import templates from './redactionTemplates.json';
import type { RedactionBox } from './types';

export type ArtefactKind = keyof typeof templates;

const KINDS = Object.keys(templates) as ArtefactKind[];

function pick(format: string | null, contentType: string | null, title: string | null): ArtefactKind {
  const f = (format ?? '').toLowerCase();
  const c = (contentType ?? '').toLowerCase();
  const t = (title ?? '').toLowerCase();
  // Content-type signals win first (a commercial doc that's a contract/invoice).
  if (t.includes('invoice') || c.includes('invoice')) return 'invoice';
  if (c.includes('commercial') || t.includes('sow') || t.includes('statement of work') || t.includes('proposal') || t.includes('contract'))
    return 'contract';
  if (c.includes('publication')) return 'publication';
  // Then format.
  if (f.includes('spreadsheet') || f.includes('model')) return 'spreadsheet';
  if (f.includes('microsite')) return 'microsite';
  if (f.includes('code') || f.includes('notebook')) return 'notebook';
  if (f.includes('document')) return 'document';
  if (f.includes('slide')) return 'slide';
  if (f.includes('unstructured')) return 'document';
  return 'slide';
}

export type ArtefactView = {
  kind: ArtefactKind;
  imageUrl: string;
  boxes: RedactionBox[];
  /** One image URL per page (page 1 first). Length is the page count. */
  pages: string[];
};

/**
 * Resolve the screenshot + redaction boxes for an asset. If the asset carries
 * its own redaction box coords (the Northstar hero), prefer those over the
 * template; otherwise fall back to the template for its kind.
 */
export function artefactFor(asset: {
  format?: string | null;
  contentType?: string | null;
  title?: string | null;
  redactionBoxCoords?: RedactionBox[] | null;
  beforePreviewUri?: string | null;
  previewUri?: string | null;
}): ArtefactView {
  const kind = pick(asset.format ?? null, asset.contentType ?? null, asset.title ?? null);
  // Templates are now multi-page documents (…/<kind>_p{N}.png). Each box carries
  // its page; the page count is the highest box page (chart is on the last page).
  const templateBoxes = (templates[kind] as RedactionBox[]).map((b) => ({ ...b, page: b.page ?? 1 }));
  const ownBoxes = asset.redactionBoxCoords ?? [];
  // Curated demo docs carry their own multi-page render + per-page boxes. The
  // before URI is page 1 (…_p1.png); derive the other page URLs from it and page
  // count from the highest box page (the chart always lands on the last page).
  const hasOwnRender = asset.beforePreviewUri && asset.beforePreviewUri.includes('_before');
  if (hasOwnRender && ownBoxes.length > 0) {
    const base = (asset.beforePreviewUri ?? '').replace(/^\/+/, '');
    const pageCount = Math.max(1, ...ownBoxes.map((b) => b.page ?? 1));
    const pages = /_p1\.png$/.test(base)
      ? Array.from({ length: pageCount }, (_, i) => `/api/preview/${base.replace(/_p1\.png$/, `_p${i + 1}.png`)}`)
      : [`/api/preview/${base}`];
    return { kind, imageUrl: pages[0], boxes: ownBoxes, pages };
  }
  const templatePageCount = Math.max(1, ...templateBoxes.map((b) => b.page ?? 1));
  const templatePages = Array.from(
    { length: templatePageCount },
    (_, i) => `/api/preview/templates/${kind}_p${i + 1}.png`,
  );
  return { kind, imageUrl: templatePages[0], boxes: templateBoxes, pages: templatePages };
}

export const ARTEFACT_KINDS = KINDS;
