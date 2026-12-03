import { useEffect, useState } from "react";
import { Play, FileText, ArrowRight, CheckCircle2, AlertCircle, Loader2 } from "lucide-react";
import { get, post, num } from "../api";

/** SCENE 3 -- "Art of the Possible": four agents in parallel.
 *  The four lanes are drawn from REAL per-agent start/finish timestamps, and the
 *  wall-vs-serial figure is measured, not asserted. */
export default function Scene3Assembly({ hero }: { hero: string }) {
  const [acct, setAcct] = useState(hero);
  const [run, setRun] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  const [letter, setLetter] = useState<any>(null);

  // A previous account's report must not linger when the user picks another LP.
  useEffect(() => { setRun(null); setLetter(null); }, [acct]);

  const go = async () => {
    setBusy(true); setRun(null);
    try {
      const [r, l] = await Promise.all([
        post<any>(`/api/assemble/${acct}`),
        get<any>(`/api/side-letter/${acct}`),
      ]);
      setRun(r); setLetter(l);
    } finally { setBusy(false); }
  };

  // lane geometry from the real timestamps
  const t0 = run ? Math.min(...run.agents.map((a: any) => Date.parse(a.started_at))) : 0;
  const span = run ? Math.max(...run.agents.map((a: any) => Date.parse(a.finished_at))) - t0 || 1 : 1;

  return (
    <div className="space-y-6">
      <div className="card p-4 flex items-center gap-3">
        <select data-tour="account-select" value={acct} onChange={(e) => setAcct(e.target.value)}
          className="border border-slate-300 rounded px-3 py-1.5 text-sm mono">
          <option value="F08-LP02">F08-LP02 · Ontario Teachers' Trust (fee anomaly)</option>
          <option value="F08-LP06">F08-LP06 · Alpine Family Office (ambiguous terms)</option>
          <option value="F08-LP07">F08-LP07 · Concord Fund-of-Funds (clean)</option>
          <option value="F08-LP05">F08-LP05 · Blue Harbor Insurance (clean)</option>
        </select>
        <button data-tour="assemble-btn" onClick={go} disabled={busy}
          className="flex items-center gap-2 bg-lava text-white text-sm px-4 py-1.5 rounded disabled:opacity-60">
          {busy ? <Loader2 size={15} className="animate-spin" /> : <Play size={15} />}
          {busy ? "Agents working…" : "Assemble quarterly report"}
        </button>
        {run && (
          <div className="ml-auto text-right">
            <div className="mono text-[11px] text-slate-500">
              wall <strong className="text-navy">{run.wall_time_s}s</strong> ·
              serial {run.serial_time_s}s ·
              <strong className="text-lava"> {run.speedup}× parallel</strong>
            </div>
            <div className="text-[10px] text-slate-400">measured from agent start/finish timestamps</div>
          </div>
        )}
      </div>

      {run && (
        <>
          {/* four lanes, positioned by real time */}
          <div className="card p-4">
            <div className="text-sm font-semibold text-navy mb-3">Agents running in parallel</div>
            <div className="space-y-2">
              {run.agents.map((a: any) => {
                const left = ((Date.parse(a.started_at) - t0) / span) * 100;
                const width = Math.max(((Date.parse(a.finished_at) - Date.parse(a.started_at)) / span) * 100, 4);
                const esc = a.status === "escalated";
                return (
                  <div key={a.agent} className="flex items-center gap-3">
                    <div className="w-52 shrink-0 text-[12px]">
                      <span className="font-medium text-slate-700">
                        {a.agent.replace(/_/g, " ").replace(" agent", "")}
                      </span>
                    </div>
                    <div className="flex-1 h-7 bg-slate-100 rounded relative overflow-hidden">
                      <div className={`absolute h-full rounded flex items-center px-2 ${esc ? "bg-amber-400" : "bg-navy"}`}
                        style={{ left: `${left}%`, width: `${width}%` }}>
                        <span className="text-[10px] text-white mono">{a.elapsed_s}s</span>
                      </div>
                    </div>
                    <div className="w-24 shrink-0 text-right">
                      {esc ? <span className="pill bg-amber-100 text-amber-700">escalated</span>
                           : <span className="pill bg-emerald-100 text-emerald-700">completed</span>}
                    </div>
                  </div>
                );
              })}
            </div>
            <div className="text-[10px] text-slate-400 mt-3">
              Bars are positioned by actual start and finish time — overlapping bars are overlapping work.
            </div>
          </div>

          {/* consolidated result */}
          <div className={`card p-4 border-l-4 ${run.status === "requires_review" ? "border-l-amber-400" : "border-l-emerald-500"}`}>
            <div className="flex items-start gap-3">
              {run.status === "requires_review"
                ? <AlertCircle size={18} className="text-amber-500 mt-0.5" />
                : <CheckCircle2 size={18} className="text-emerald-600 mt-0.5" />}
              <div className="min-w-0">
                <div className="text-sm font-semibold text-navy">
                  {run.status === "requires_review" ? "Requires human review" : "Draft ready for approval"}
                </div>
                {run.agents.filter((a: any) => a.finding || a.reason).map((a: any) => (
                  <p key={a.agent} className="text-[12px] text-slate-600 mt-1 leading-relaxed">
                    <span className="mono text-[10px] text-slate-400">
                      {a.agent.replace(/_/g, " ")}:
                    </span>{" "}
                    {a.finding || a.reason}
                  </p>
                ))}
              </div>
            </div>
          </div>

          {/* THE BEFORE/AFTER BEAT: the PDF next to the structured terms */}
          {letter && (
            <div className="grid grid-cols-2 gap-6">
              <div className="card">
                <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
                  <FileText size={15} className="text-slate-400" />
                  <div>
                    <div className="text-sm font-semibold text-navy">Before · the side letter</div>
                    <div className="mono text-[10px] text-slate-500">
                      {letter.document?.document_name} · {letter.document?.page_count}pp ·
                      re-read by hand every quarter
                    </div>
                  </div>
                </div>
                <pre className="p-4 text-[10px] leading-relaxed text-slate-600 max-h-80 overflow-y-auto whitespace-pre-wrap">
{letter.document?.document_text}
                </pre>
              </div>
              <div className="card">
                <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2">
                  <ArrowRight size={15} className="text-lava" />
                  <div>
                    <div className="text-sm font-semibold text-navy">After · structured terms</div>
                    <div className="mono text-[10px] text-slate-500">
                      available to every downstream workflow, no re-reading
                    </div>
                  </div>
                </div>
                <table className="w-full text-[11px]">
                  <tbody>
                    {letter.extracted_terms?.map((t: any) => (
                      <tr key={t.term_key} className="border-b border-slate-100">
                        <td className="px-4 py-1.5 text-slate-500">{t.term_key.replace(/_/g, " ")}</td>
                        <td className="py-1.5 mono text-slate-800">{t.term_value}</td>
                        <td className="py-1.5 mono text-[9px] text-slate-400">cl. {t.source_clause}</td>
                        <td className="px-4 py-1.5 text-right">
                          <span className={`pill ${Number(t.extraction_confidence) < 0.8
                            ? "bg-amber-100 text-amber-700" : "bg-slate-100 text-slate-500"}`}>
                            {num(t.extraction_confidence)}
                          </span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* chain of custody, built as a by-product */}
          <div className="card p-4">
            <div className="text-sm font-semibold text-navy mb-2">
              Chain of custody
              <span className="text-[11px] font-normal text-slate-500 ml-2">
                {run.events.length} events recorded automatically
              </span>
            </div>
            <div className="max-h-56 overflow-y-auto">
              <table className="w-full text-[11px]">
                <tbody>
                  {run.events.map((e: any, i: number) => (
                    <tr key={i} className="border-b border-slate-100">
                      <td className="py-1 mono text-slate-400 w-40">{e.occurred_at?.slice(11, 19)}</td>
                      <td className="py-1 text-slate-700 w-48">{e.actor.replace(/_/g, " ")}</td>
                      <td className="py-1 text-slate-600 w-52">{e.action.replace(/_/g, " ")}</td>
                      <td className="py-1 mono text-[10px] text-slate-400 truncate">{e.object_ref}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </>
      )}
    </div>
  );
}
