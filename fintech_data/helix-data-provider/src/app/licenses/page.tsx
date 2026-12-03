"use client";

import { Check, Key } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { usePersona } from "@/components/helix/persona-context";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { PRODUCTS } from "@/lib/products";
import { daysAgo } from "@/lib/relative-time";

/**
 * Subscriber-facing licenses page — what *this* persona has access to.
 * Pulls from the active PersonaContext: which products are subscribed,
 * what tier, seat counts, expiry. Switching persona in Demo Setup
 * changes the view in real time.
 */
export default function LicensesPage() {
  const { persona } = usePersona();

  // Build per-persona license rows from entitlements.
  const seatsByTier: Record<string, number> =
    persona.tier === "Enterprise" ? { default: 50, premium: 25 }
    : persona.tier === "Standard"   ? { default: 25, premium: 10 }
    : { default: 5, premium: 5 };

  // Relative to today so the trial never shows as already expired.
  const expiry = daysAgo(persona.tier === "Trial" ? -30 : -200);

  const licenses = persona.entitlements.map((productId) => {
    const product = PRODUCTS.find((p) => p.id === productId);
    return {
      productId,
      productName: product?.name ?? productId,
      tier: persona.tier === "Trial" ? "Preview" : persona.tier,
      seats: seatsByTier.default,
      status: persona.tier === "Trial" ? "Trial" : "Active",
      expires: expiry,
    };
  });

  // Tier-shaped usage counters (deterministic per persona — same number every render).
  const usage =
    persona.tier === "Enterprise" ? { genie: 12847, users: "68 / 95",  sql: 3421, dashboards: 894 }
    : persona.tier === "Standard"   ? { genie:  4220, users: "21 / 40", sql: 1156, dashboards: 312 }
    : { genie: 240, users: "3 / 5", sql: 88, dashboards: 41 };

  const limits =
    persona.tier === "Enterprise" ? { genie: 20,  api: "100K", concurrent: "unlimited" }
    : persona.tier === "Standard"   ? { genie: 10,  api: "25K",  concurrent: "50" }
    : { genie: 3,   api: "1K",   concurrent: "5" };

  return (
      <ModulePage
        breadcrumb={[{ label: "Licenses" }]}
        title="Licenses & Entitlements"
        blurb={`Active Helix product entitlements for ${persona.org}. Contact your Helix representative to upgrade or extend coverage.`}
        toolbar={
          <div className="flex items-center gap-2">
            <WhyDatabricks sectionId="licenses" />
            <button className="h-9 px-3 inline-flex items-center gap-1.5 text-[13px] rounded text-white" style={{ background: "var(--brand-topbar)" }}>
              <Key className="h-3.5 w-3.5" /> Request license
            </button>
          </div>
        }
      >
        {/* Persona context banner — makes it obvious which subscriber you're viewing as. */}
        <div className="mb-5 flex items-center gap-3 px-4 py-3 rounded-md border border-slate-200 bg-white">
          <div
            className="h-8 w-8 rounded-full text-white text-[11.5px] font-semibold inline-flex items-center justify-center shrink-0"
            style={{ background: persona.avatarColor }}
          >
            {persona.firstName[0]}
            {persona.lastName[0]}
          </div>
          <div className="min-w-0 flex-1">
            <div className="text-[13px] font-semibold text-slate-900 truncate">
              {persona.firstName} {persona.lastName} · {persona.org}
            </div>
            <div className="text-[11.5px] text-slate-500 truncate">
              {persona.role} · {persona.segment} · {persona.country}
            </div>
          </div>
          <span
            className={`px-2 py-0.5 rounded-full text-[11px] font-medium ${
              persona.tier === "Enterprise"
                ? "bg-violet-50 text-violet-700 border border-violet-200"
                : persona.tier === "Standard"
                  ? "bg-blue-50 text-[color:var(--brand-topbar)] border border-blue-200"
                  : "bg-amber-50 text-amber-700 border border-amber-200"
            }`}
          >
            {persona.tier}
          </span>
        </div>

        <SectionCard title={`Active licenses · ${licenses.length}`}>
          {licenses.length === 0 ? (
            <p className="text-[12.5px] text-slate-500 italic py-2">
              No active entitlements for this subscriber.
            </p>
          ) : (
            <table className="w-full text-[13px]">
              <thead>
                <tr className="text-left text-[11px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-3">Product</th>
                  <th className="py-2 pr-3">Tier</th>
                  <th className="py-2 pr-3 text-right">Seats</th>
                  <th className="py-2 pr-3">Status</th>
                  <th className="py-2 pr-3">Expires</th>
                </tr>
              </thead>
              <tbody>
                {licenses.map((l) => (
                  <tr key={l.productId} className="border-b border-slate-100">
                    <td className="py-2.5 pr-3 font-medium text-slate-900">{l.productName}</td>
                    <td className="py-2.5 pr-3 text-slate-600">{l.tier}</td>
                    <td className="py-2.5 pr-3 text-right font-mono text-slate-700">{l.seats}</td>
                    <td className="py-2.5 pr-3">
                      <span className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[11px] font-medium ${
                        l.status === "Active"
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-amber-50 text-amber-700"
                      }`}>
                        <Check className="h-3 w-3" />
                        {l.status}
                      </span>
                    </td>
                    <td className="py-2.5 pr-3 text-slate-700 font-mono">{l.expires}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </SectionCard>

        <div className="mt-5 grid grid-cols-1 md:grid-cols-2 gap-5">
          <SectionCard title="Usage this month">
            <dl className="space-y-2 text-[13px]">
              <div className="flex justify-between"><dt className="text-slate-600">Genie questions asked</dt><dd className="font-mono text-slate-900">{usage.genie.toLocaleString()}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Distinct users</dt><dd className="font-mono text-slate-900">{usage.users}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">SQL queries executed</dt><dd className="font-mono text-slate-900">{usage.sql.toLocaleString()}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Dashboard views</dt><dd className="font-mono text-slate-900">{usage.dashboards.toLocaleString()}</dd></div>
            </dl>
          </SectionCard>

          <SectionCard title="Rate limits">
            <dl className="space-y-2 text-[13px]">
              <div className="flex justify-between"><dt className="text-slate-600">Genie questions / min / space</dt><dd className="font-mono text-slate-900">{limits.genie}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">API calls / day</dt><dd className="font-mono text-slate-900">{limits.api}</dd></div>
              <div className="flex justify-between"><dt className="text-slate-600">Concurrent users</dt><dd className="font-mono text-slate-900">{limits.concurrent}</dd></div>
            </dl>
          </SectionCard>
        </div>
      </ModulePage>
  );
}
