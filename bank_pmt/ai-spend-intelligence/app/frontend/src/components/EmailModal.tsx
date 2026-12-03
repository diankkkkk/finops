import { useCallback, useEffect, useRef, useState } from "react"
import { X, Sparkles, Copy, Send, RefreshCw, Check } from "lucide-react"

export interface EmailRequest { action: string; context: string; title?: string }
const TONES = ["professional", "friendly", "urgent", "concise"] as const

export function EmailModal({ req, onClose }: { req: EmailRequest | null; onClose: () => void }) {
  const [tone, setTone] = useState<string>("professional")
  const [subject, setSubject] = useState("")
  const [body, setBody] = useState("")
  const [loading, setLoading] = useState(false)
  const [rewrite, setRewrite] = useState(0)
  const [copied, setCopied] = useState(false)
  const [sent, setSent] = useState(false)
  const seq = useRef(0)

  const gen = useCallback(async (t: string, rw: number) => {
    if (!req) return
    const my = ++seq.current
    setLoading(true)
    try {
      const res = await fetch("/api/generate-email", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: req.action, context: req.context, tone: t, rewrite_count: rw }),
      })
      const json = await res.json()
      if (my !== seq.current) return
      setSubject(json.subject || `AI Spend — ${req.action}`)
      setBody(json.body || "")
    } catch {
      if (my === seq.current) setBody("Could not reach the AI Gateway. Please retry.")
    } finally {
      if (my === seq.current) setLoading(false)
    }
  }, [req])

  useEffect(() => {
    if (req) { setRewrite(0); setSent(false); setCopied(false); void gen(tone, 0) }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [req])

  if (!req) return null

  const pickTone = (t: string) => { setTone(t); void gen(t, rewrite) }
  const doRewrite = () => { const r = rewrite + 1; setRewrite(r); void gen(tone, r) }
  const copy = () => { navigator.clipboard?.writeText(`Subject: ${subject}\n\n${body}`); setCopied(true); setTimeout(() => setCopied(false), 1500) }

  return (
    <>
      <button className="drawer-scrim" aria-label="Close" onClick={onClose} />
      <div className="emodal" role="dialog" aria-modal="true" aria-label="Draft email">
        <div className="emodal-head">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <Sparkles size={18} style={{ color: "var(--nav-active-ink)" }} />
            <div>
              <b style={{ fontSize: 15 }}>{req.title || req.action}</b>
              <div style={{ fontSize: 11.5, color: "var(--muted)" }}>Claude-drafted via the workspace AI Gateway · flag for human review</div>
            </div>
          </div>
          <button className="ex" onClick={onClose} aria-label="Close"><X size={18} /></button>
        </div>

        <div className="emodal-body">
          <div className="tone-row">
            <span className="tone-lbl">Tone</span>
            {TONES.map((t) => (
              <button key={t} className={`tone-btn${tone === t ? " on" : ""}`} onClick={() => pickTone(t)}>{t}</button>
            ))}
            <button className="tone-btn rewrite" onClick={doRewrite} disabled={loading}>
              <RefreshCw size={12} className={loading ? "spin" : ""} /> AI Rewrite{rewrite > 0 ? ` (${rewrite})` : ""}
            </button>
          </div>

          {loading && !body ? (
            <div style={{ padding: "8px 0" }}>
              <div className="sk" style={{ height: 16, width: "60%" }} />
              <div className="sk" style={{ height: 120, marginTop: 12 }} />
            </div>
          ) : (
            <>
              <label className="efield-lbl">Subject</label>
              <input className="einput" value={subject} onChange={(e) => setSubject(e.target.value)} />
              <label className="efield-lbl">Body</label>
              <textarea className="ebody" value={body} onChange={(e) => setBody(e.target.value)} rows={12} />
            </>
          )}
        </div>

        <div className="emodal-foot">
          <button className="gbtn ghost" onClick={copy}>{copied ? <><Check size={13} /> Copied</> : <><Copy size={13} /> Copy</>}</button>
          <button className="gbtn" onClick={() => { setSent(true); setTimeout(onClose, 900) }} disabled={loading}>
            {sent ? <><Check size={14} /> Sent</> : <><Send size={14} /> Send (demo)</>}
          </button>
        </div>
      </div>
    </>
  )
}
