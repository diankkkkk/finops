import { useEffect, useState } from "react";
import { ShieldCheck, Send, GitCompare, History, UserCheck } from "lucide-react";
import { get, money, num, pct } from "../api";

/** SCENE 4 -- four-eyes approval + straight-through distribution.
 *  Four eyes means TWO PEOPLE, so the approvals table carries one row per role and
 *  the persona switcher lets the demo show both sides of the same artifact. */
export default function Scene4Approval({ hero, compare, persona }:
  { hero: string; compare: string; persona: string }) {
  const [arts, setArts] = useState<any[]>([]);
  const [sel, setSel] = useState<string>("");
  const [prov, setProv] = useState<any>(null);
  const [rest, setRest] = useState<any>(null);
  const [cmp, setCmp] = useState<any>(null);

  useEffect(() => {
    get<any>("/api/artifacts").then((d) => {
      setArts(d.rows);
      const final = d.rows.find((r: any) => r.account_id === hero && r.status === "final");
      setSel(final?.artifact_id ?? d.rows[0]?.artifact_id ?? "");
    });
    get<any>(`/api/restatement/${hero}`).then(setRest);
    get<any>("/api/compare").then(setCmp);
  }, [hero]);
  useEffect(() => { if (sel) get<any>(`/api/provenance/${sel}`).then(setProv); }, [sel]);

  return (
    <div className="space-y-6">
      {/* artifacts */}
      <div className="card">
        <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-navy">
          Q1 2026 investor letters
        </div>
        <table className="w-full text-[12px]">
          <thead className="text-slate-500 border-b border-slate-200">
            <tr><th className="text-left px-4 py-2 font-medium">Artifact</th>
              <th className="text-left font-medium">LP</th>
              <th className="text-center font-medium">Ver</th>
              <th className="text-left font-medium">Status</th>
              <th className="text-left font-medium">Template</th>
              <th className="text-left px-4 font-medium">Generated</th></tr>
          </thead>
          <tbody>
            {arts.map((r) => (
              <tr key={r.artifact_id} onClick={() => setSel(r.artifact_id)}
                className={`border-b border-slate-100 cursor-pointer hover:bg-slate-50
                  ${sel === r.artifact_id ? "bg-slate-50" : ""}`}>
                <td className="px-4 py-2 mono text-[10px] text-slate-500">{r.artifact_id}</td>
                <td className="text-slate-800">{r.investor_name}</td>
                <td className="text-center mono">v{r.version}</td>
                <td>{r.status === "final"
                  ? <span className="pill bg-emerald-100 text-emerald-700">final</span>
                  : <span className="pill bg-slate-100 text-slate-500">superseded</span>}</td>
                <td className="mono text-[10px]">{r.template}</td>
                <td className="px-4 mono text-[10px] text-slate-500">{r.generated_at?.slice(0, 16).replace("T", " ")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid grid-cols-2 gap-6">
        {/* four eyes */}
        <div className="card p-4">
          <div className="flex items-center gap-2 mb-3">
            <ShieldCheck size={16} className="text-emerald-600" />
            <div className="text-sm font-semibold text-navy">Four-eyes approval</div>
            {prov?.four_eyes_satisfied && (
              <span className="pill bg-emerald-100 text-emerald-700 ml-auto">satisfied</span>
            )}
          </div>
          {prov?.approvals?.map((a: any) => (
            <div key={a.approver_role}
              className={`flex items-start gap-3 border rounded px-3 py-2 mb-2
                ${persona === "cfo" && a.approver_role === "CFO" ? "border-lava bg-red-50/40" : "border-slate-200"}`}>
              <UserCheck size={15} className="text-emerald-600 mt-0.5 shrink-0" />
              <div className="min-w-0">
                <div className="text-[12px] font-medium text-slate-800">
                  {a.approver_role} · {a.approver_name}
                </div>
                <div className="text-[11px] text-slate-500">{a.comment}</div>
                <div className="mono text-[10px] text-slate-400">
                  {a.decision_at?.slice(0, 16).replace("T", " ")}
                </div>
              </div>
            </div>
          ))}
          <div className="text-[10px] text-slate-400 mt-1">
            Two distinct approver roles are required. You are viewing as{" "}
            <strong>{persona === "cfo" ? "the CFO" : "the IR analyst"}</strong> — switch personas in the
            sidebar to see the other side of the same artifact.
          </div>

          {prov?.delivery?.length > 0 && (
            <div className="mt-4 border-t border-slate-200 pt-3">
              <div className="flex items-center gap-2 text-sm font-semibold text-navy mb-2">
                <Send size={14} className="text-slate-400" /> Straight-through delivery
              </div>
              {prov.delivery.map((d: any, i: number) => (
                <div key={i} className="text-[11px] text-slate-600">
                  <span className="mono">{d.channel}</span> → {d.recipient} ·{" "}
                  <span className="text-slate-400">{d.delivered_at?.slice(0, 16).replace("T", " ")}</span>
                </div>
              ))}
              <div className="text-[10px] text-slate-400 mt-1">
                No email attachment, no re-keying. Delta Sharing delivers the underlying data, not just a PDF.
              </div>
            </div>
          )}
        </div>

        {/* restatement */}
        <div className="card p-4">
          <div className="flex items-center gap-2 mb-3">
            <History size={16} className="text-slate-400" />
            <div className="text-sm font-semibold text-navy">Version history</div>
            {rest?.restated && <span className="pill bg-amber-100 text-amber-700 ml-auto">restated</span>}
          </div>
          {rest?.versions?.map((v: any) => (
            <div key={v.version} className="border-l-2 border-slate-200 pl-3 pb-3 relative">
              <div className="absolute -left-[5px] top-1 w-2 h-2 rounded-full bg-slate-300" />
              <div className="text-[12px] font-medium text-slate-800">
                v{v.version} · {v.status}
              </div>
              <div className="mono text-[10px] text-slate-400">{v.generated_at?.slice(0, 16).replace("T", " ")}</div>
              {v.restatement_reason && (
                <div className="text-[11px] text-slate-600 mt-1">{v.restatement_reason}</div>
              )}
            </div>
          ))}
          {rest?.diff && (
            <div className="bg-slate-50 border border-slate-200 rounded p-3 mt-1">
              <div className="mono text-[10px] text-slate-500 mb-1">{rest.diff.field}</div>
              <div className="flex items-baseline gap-3 text-[13px]">
                <span className="line-through text-slate-400 mono">{money(rest.diff.v1_value, 2)}</span>
                <span className="text-slate-400">→</span>
                <span className="text-navy font-semibold mono">{money(rest.diff.v2_value, 2)}</span>
                <span className="text-emerald-700 mono text-[11px]">{money(rest.diff.delta, 2)}</span>
              </div>
              <div className="text-[11px] text-slate-600 mt-1">{rest.diff.driver}</div>
            </div>
          )}
          <div className="text-[10px] text-slate-400 mt-2">
            "Where did this number come from, and has it been restated?" — answered from the platform,
            not from an email search.
          </div>
        </div>
      </div>

      {/* TWO LPs SIDE BY SIDE -- bespoke does not scale, demonstrated */}
      {cmp && (
        <div className="card p-4" data-tour="compare">
          <div className="flex items-center gap-2 mb-1">
            <GitCompare size={16} className="text-slate-400" />
            <div className="text-sm font-semibold text-navy">Two LPs · same fund · same quarter</div>
          </div>
          <p className="text-[11px] text-slate-500 mb-3">
            Near-identical performance, materially different reporting obligations. Every difference is a
            manual customisation someone used to make by hand, every quarter.
          </p>
          <div className="grid grid-cols-2 gap-6">
            {cmp.lps.map((lp: any) => (
              <div key={lp.account.account_id} className="border border-slate-200 rounded p-3">
                <div className="text-[13px] font-semibold text-navy">{lp.account.investor_name}</div>
                <div className="mono text-[10px] text-slate-500 mb-2">
                  {lp.account.account_id} · {lp.account.investor_type} · {lp.account.domicile}
                </div>
                <div className="text-[11px] space-y-0.5">
                  <D k="Net IRR" v={pct(lp.account.net_irr_pct)} />
                  <D k="TVPI / DPI" v={`${num(lp.account.tvpi)} / ${num(lp.account.dpi)}`} />
                  <D k="Template" v={lp.requirements.template} hl />
                  <D k="Frequency" v={lp.requirements.frequency} hl />
                  <D k="Fee basis" v={lp.requirements.mgmt_fee_basis} hl />
                  <D k="Fee rate" v={pct(lp.requirements.mgmt_fee_rate_pct, 4)} hl />
                  <D k="MFN clause" v={String(lp.requirements.mfn_clause)} hl />
                  <D k="Catch-up" v={pct(lp.requirements.catch_up_pct, 0)} hl />
                  <D k="Co-invest" v={String(lp.requirements.co_invest_rights)} hl />
                  <D k="Regulatory" v={lp.requirements.regulatory_obligations} hl />
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

const D = ({ k, v, hl }: any) => (
  <div className="flex justify-between gap-2 border-b border-slate-100 py-0.5">
    <span className="text-slate-500 shrink-0">{k}</span>
    <span className={`mono text-right ${hl ? "text-navy font-medium" : "text-slate-700"}`}>{v}</span>
  </div>
);
