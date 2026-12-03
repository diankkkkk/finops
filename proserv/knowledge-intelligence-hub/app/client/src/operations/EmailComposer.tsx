/**
 * Nudge email composer. Opens prefilled with the asset's owning partner, an
 * editable subject + body, an AI rewrite action, and Send (which records the
 * email through the workspace and appends it to the asset's history).
 */
import { useEffect, useState } from 'react';
import { Check, Loader2, Send, Sparkles, X } from 'lucide-react';
import { fetchNudgeDraft, rewriteEmail, sendNudge, type NudgeDraft } from '@/lib/returns';

export function EmailComposer({
  assetId,
  onClose,
  onSent,
}: {
  assetId: string;
  onClose: () => void;
  onSent: () => void;
}) {
  const [draft, setDraft] = useState<NudgeDraft | null>(null);
  const [to, setTo] = useState('');
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('');
  const [rewriting, setRewriting] = useState(false);
  const [sending, setSending] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetchNudgeDraft(assetId)
      .then((d) => {
        setDraft(d);
        setTo(d.to_email);
        setSubject(d.subject);
        setBody(d.body);
      })
      .catch((e) => setError((e as Error).message));
  }, [assetId]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  async function doRewrite() {
    setRewriting(true);
    try {
      setBody(await rewriteEmail(body));
    } finally {
      setRewriting(false);
    }
  }

  async function doSend() {
    setSending(true);
    setError(null);
    try {
      await sendNudge(assetId, { to, subject, body });
      setSent(true);
      onSent();
      setTimeout(onClose, 1100);
    } catch (e) {
      setError((e as Error).message);
      setSending(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      style={{ background: 'color-mix(in oklch, var(--foreground) 55%, transparent)' }}
      onClick={onClose}
    >
      <div
        className="bg-card rounded-2xl shadow-2xl w-full max-w-xl flex flex-col overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-5 py-3.5 border-b border-border">
          <div className="text-sm font-semibold">Nudge the owner</div>
          <button
            onClick={onClose}
            className="rounded-lg p-1.5 text-muted-foreground hover:bg-muted hover:text-foreground transition-colors"
          >
            <X className="size-4" />
          </button>
        </div>

        {sent ? (
          <div className="px-5 py-12 text-center">
            <div
              className="mx-auto mb-3 inline-flex size-12 items-center justify-center rounded-full"
              style={{ background: 'color-mix(in oklch, #16a34a 14%, transparent)', color: '#16a34a' }}
            >
              <Check className="size-6" />
            </div>
            <div className="text-sm font-medium">Sent to {draft?.to_name}</div>
            <div className="text-xs text-muted-foreground mt-1">
              Recorded on the asset history.
            </div>
          </div>
        ) : (
          <div className="p-5 space-y-3">
            <Field label="To">
              <input
                value={to}
                onChange={(e) => setTo(e.target.value)}
                className="w-full bg-transparent outline-none text-sm"
              />
              {draft && (
                <span className="text-xs text-muted-foreground ml-2 shrink-0">
                  {draft.to_name}
                </span>
              )}
            </Field>
            <Field label="Subject">
              <input
                value={subject}
                onChange={(e) => setSubject(e.target.value)}
                className="w-full bg-transparent outline-none text-sm"
              />
            </Field>
            <div className="rounded-lg border border-border focus-within:border-foreground/30 transition-colors">
              <textarea
                value={body}
                onChange={(e) => setBody(e.target.value)}
                rows={9}
                className="w-full bg-transparent outline-none text-sm p-3 resize-none leading-relaxed"
              />
              <div className="flex items-center justify-between px-3 py-2 border-t border-border/60">
                <button
                  onClick={doRewrite}
                  disabled={rewriting}
                  className="inline-flex items-center gap-1.5 text-xs font-medium text-[var(--primary)] hover:opacity-80 disabled:opacity-60 transition-opacity"
                >
                  {rewriting ? <Loader2 className="size-3.5 animate-spin" /> : <Sparkles className="size-3.5" />}
                  AI rewrite
                </button>
                <span className="text-[11px] text-muted-foreground">
                  Sent through your workspace
                </span>
              </div>
            </div>

            {error && <div className="text-xs text-destructive">{error}</div>}

            <div className="flex items-center justify-end gap-2 pt-1">
              <button
                onClick={onClose}
                className="rounded-lg px-3 py-2 text-sm text-muted-foreground hover:text-foreground transition-colors"
              >
                Cancel
              </button>
              <button
                onClick={doSend}
                disabled={sending}
                className="inline-flex items-center gap-2 rounded-lg bg-foreground text-background px-4 py-2 text-sm font-medium hover:opacity-90 disabled:opacity-60 transition-opacity"
              >
                {sending ? <Loader2 className="size-4 animate-spin" /> : <Send className="size-4" />}
                Send
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Field({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 rounded-lg border border-border px-3 py-2 focus-within:border-foreground/30 transition-colors">
      <span className="text-xs text-muted-foreground w-14 shrink-0">{label}</span>
      {children}
    </div>
  );
}
