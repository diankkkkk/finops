import { useEffect, useState } from "react";
import { FileCheck, CheckCircle2, AlertCircle } from "lucide-react";
import { get, num } from "../api";

/** SCENE 1 -- LP onboarding. Built LAST and kept deliberately thin: it is the least
 *  differentiated part of the PRD (generic KYC/sanctions machinery), so if time ran
 *  short this is what should be missing, not the payoff. The point it DOES make --
 *  side-letter terms become structured data -- is the one that matters downstream. */
export default function Scene1Onboarding({ hero }: { hero: string }) {
  const [acct, setAcct] = useState(hero);
  const [d, setD] = useState<any>(null);
  useEffect(() => { get<any>(`/api/onboarding/${acct}`).then(setD); }, [acct]);

  return (
    <div className="space-y-6">
      <div className="card p-4 flex items-center gap-3">
        <select value={acct} onChange={(e) => setAcct(e.target.value)}
          className="border border-slate-300 rounded px-3 py-1.5 text-sm mono">
          {["F08-LP02", "F08-LP03", "F08-LP05", "F08-LP06", "F08-LP07"].map((a) =>
            <option key={a} value={a}>{a}</option>)}
        </select>
        {d?.investor && (
          <div className="text-sm text-slate-700">
            <strong>{d.investor.investor_name}</strong>
            <span className="text-slate-500"> · {d.investor.investor_type} · {d.investor.domicile}</span>
          </div>
        )}
      </div>

      <div className="grid grid-cols-3 gap-6">
        <div className="card p-4">
          <div className="text-sm font-semibold text-navy mb-3">Document ingestion</div>
          {d?.documents?.map((doc: any) => (
            <div key={doc.document_id} className="flex items-start gap-2 border-b border-slate-100 py-2">
              <FileCheck size={15} className="text-emerald-600 mt-0.5 shrink-0" />
              <div className="min-w-0">
                <div className="text-[12px] text-slate-800 truncate">{doc.document_name}</div>
                <div className="mono text-[10px] text-slate-400">
                  {doc.document_type} · {doc.page_count}pp · executed {String(doc.execution_date).slice(0, 10)}
                </div>
              </div>
            </div>
          ))}
          {d?.extraction && (
            <div className="mt-3 bg-slate-50 rounded px-3 py-2">
              <div className="text-[11px] text-slate-600">
                <strong>{d.extraction.extracted_terms}</strong> terms extracted to structured data
              </div>
              <div className="mono text-[10px] text-slate-400">
                min confidence {num(d.extraction.min_confidence)}
              </div>
            </div>
          )}
        </div>

        <div className="card p-4">
          <div className="text-sm font-semibold text-navy mb-3">Risk & accreditation</div>
          {d?.checks?.map((c: any) => (
            <div key={c.check} className="flex items-start gap-2 border-b border-slate-100 py-2">
              {c.status === "cleared"
                ? <CheckCircle2 size={15} className="text-emerald-600 mt-0.5 shrink-0" />
                : <AlertCircle size={15} className="text-amber-500 mt-0.5 shrink-0" />}
              <div className="min-w-0">
                <div className="text-[12px] text-slate-800">{c.check.replace(/_/g, " ")}</div>
                <div className="text-[10px] text-slate-500">{c.detail ?? c.status}</div>
              </div>
            </div>
          ))}
        </div>

        <div className="card p-4">
          <div className="text-sm font-semibold text-navy mb-3">Regulatory obligations</div>
          {d?.regulatory_obligations?.map((o: any) => (
            <div key={o.obligation} className="flex items-center justify-between border-b border-slate-100 py-2">
              <div>
                <div className="text-[12px] text-slate-800">{o.obligation}</div>
                <div className="text-[10px] text-slate-500">{o.jurisdiction}</div>
              </div>
              <span className="pill bg-emerald-100 text-emerald-700">{o.status}</span>
            </div>
          ))}
          <div className="text-[10px] text-slate-400 mt-3">
            These flow automatically into every quarterly report for this LP — no compliance analyst
            checking a list by hand.
          </div>
        </div>
      </div>
    </div>
  );
}
