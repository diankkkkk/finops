import { Download, FileText, X } from 'lucide-react';
import { useEffect, useRef } from 'react';

/** A trust/estate document that can be opened in the viewer. `file_path` is the
 *  Volume-relative path served by the AppKit files plugin (volume key `files`). */
export interface ViewerDoc {
  document_id: string;
  doc_name: string;
  doc_type: string;
  file_path: string | null;
}

/** Build the inline-serving URL for a Volume-relative document path. */
function rawUrl(filePath: string): string {
  return `/api/files/files/raw?path=${encodeURIComponent(filePath)}`;
}

function downloadUrl(filePath: string): string {
  return `/api/files/files/download?path=${encodeURIComponent(filePath)}`;
}

/** Centered modal that renders a document's PDF inline via an iframe. Closes on
 *  Escape and on backdrop click. Renders nothing when `doc` is null. */
export function DocumentViewerModal({ doc, onClose }: { doc: ViewerDoc | null; onClose: () => void }) {
  const panelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!doc) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [doc, onClose]);

  if (!doc) return null;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4 sm:p-8"
      role="dialog"
      aria-modal="true"
      aria-label={`Document: ${doc.doc_name}`}
      onMouseDown={(e) => {
        if (!panelRef.current?.contains(e.target as Node)) onClose();
      }}
    >
      <div
        ref={panelRef}
        className="flex h-full w-full max-w-4xl flex-col overflow-hidden rounded-lg border border-border bg-card shadow-xl animate-in fade-in zoom-in-95"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-3">
          <div className="flex items-start gap-2 min-w-0">
            <FileText size={16} className="mt-0.5 shrink-0 text-primary" />
            <div className="min-w-0">
              <h3 className="truncate text-base font-semibold text-foreground">{doc.doc_name}</h3>
              <p className="text-xs text-muted-foreground">{doc.doc_type}</p>
            </div>
          </div>
          <div className="flex items-center gap-1 shrink-0">
            {doc.file_path && (
              <a
                href={downloadUrl(doc.file_path)}
                className="flex items-center gap-1 rounded p-1.5 text-xs text-muted-foreground hover:bg-muted hover:text-foreground"
                title="Download"
              >
                <Download size={15} />
              </a>
            )}
            <button
              type="button"
              onClick={onClose}
              aria-label="Close document viewer"
              className="rounded p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground"
            >
              <X size={16} />
            </button>
          </div>
        </div>

        <div className="flex-1 bg-muted/40">
          {doc.file_path ? (
            <iframe title={doc.doc_name} src={rawUrl(doc.file_path)} className="h-full w-full border-0" />
          ) : (
            <div className="flex h-full items-center justify-center p-8 text-center">
              <p className="text-sm text-muted-foreground">No source file is available for this document yet.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
