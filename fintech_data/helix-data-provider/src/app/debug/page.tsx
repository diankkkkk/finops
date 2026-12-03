"use client";

/**
 * Operator diagnostic page. Same data as `/api/debug/diag`, rendered
 * inline so the user just opens this URL in a workspace-signed-in
 * browser tab and reads off the env state. No curl needed; Apps' SSO
 * is the only gate (which is fine — the payload leaks no secrets).
 */

import { useEffect, useState } from "react";
import Link from "next/link";
import { CheckCircle2, XCircle, AlertCircle, Copy } from "lucide-react";

type Diag = {
  buildSha: string;
  nodeEnv: string | null;
  runtime: string;
  auth: {
    hasPat: boolean;
    patLength: number | null;
    hasObo: boolean;
    oboLength: number | null;
    whichWins: "pat" | "obo" | "none";
  };
  mas: {
    hasAgentEndpoint: boolean;
    agentEndpoint: string | null;
    agentHost: string | null;
  };
  sql: {
    hasHost: boolean;
    hasWarehouse: boolean;
    defaultCatalog: string | null;
  };
  lakebase: {
    hasInstance: boolean;
    hasHost: boolean;
    hasDatabase: boolean;
    hasUser: boolean;
  };
  serverTime: string;
};

export default function DebugPage() {
  const [data, setData] = useState<Diag | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);

  async function load() {
    setLoading(true);
    setError(null);
    try {
      const res = await fetch("/api/debug/diag", { cache: "no-store" });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      setData((await res.json()) as Diag);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    load();
  }, []);

  return (
    <div className="min-h-screen bg-slate-50 p-8">
      <div className="max-w-4xl mx-auto">
        <div className="mb-6">
          <h1 className="text-2xl font-semibold text-slate-900">Diagnostic</h1>
          <p className="mt-1 text-sm text-slate-600">
            Runtime env signals from the running app. No secrets — just booleans, lengths, and
            identifiers. Use this to answer &quot;what does prod actually see right now.&quot;
          </p>
        </div>

        {loading && (
          <div className="bg-white border border-slate-200 rounded-md p-6 text-slate-500 text-sm">
            Loading...
          </div>
        )}

        {error && (
          <div className="bg-rose-50 border border-rose-200 rounded-md p-4 text-rose-700 text-sm">
            Couldn&apos;t load: {error}
          </div>
        )}

        {data && (
          <div className="space-y-4">
            <Card title="Build">
              <Row label="buildSha" value={data.buildSha} mono />
              <Row label="nodeEnv" value={data.nodeEnv ?? "—"} mono />
              <Row label="runtime" value={data.runtime} mono />
              <Row label="serverTime" value={data.serverTime} mono />
            </Card>

            <Card title="Auth (used by /api/ai/product-qa)">
              <Row label="hasPat" value={data.auth.hasPat} />
              <Row label="patLength" value={data.auth.patLength ?? "—"} mono />
              <Row label="hasObo" value={data.auth.hasObo} />
              <Row label="oboLength" value={data.auth.oboLength ?? "—"} mono />
              <Row
                label="whichWins"
                value={data.auth.whichWins}
                mono
                tone={data.auth.whichWins === "pat" ? "good" : data.auth.whichWins === "none" ? "bad" : "warn"}
              />
              {data.auth.whichWins !== "pat" && (
                <p className="mt-2 text-xs text-amber-700 bg-amber-50 border border-amber-200 rounded p-2">
                  resolveToken should return &quot;pat&quot; — anything else means MAS calls will likely fall back
                  to the local pattern engine. See <code>resolveToken</code> in <code>/api/ai/product-qa</code>.
                </p>
              )}
            </Card>

            <Card title="MAS endpoint">
              <Row label="hasAgentEndpoint" value={data.mas.hasAgentEndpoint} />
              <Row label="agentEndpoint" value={data.mas.agentEndpoint ?? "—"} mono />
              <Row label="agentHost" value={data.mas.agentHost ?? "—"} mono />
            </Card>

            <Card title="SQL">
              <Row label="hasHost" value={data.sql.hasHost} />
              <Row label="hasWarehouse" value={data.sql.hasWarehouse} />
              <Row label="defaultCatalog" value={data.sql.defaultCatalog ?? "—"} mono />
            </Card>

            <Card title="Lakebase">
              <Row label="hasInstance" value={data.lakebase.hasInstance} />
              <Row label="hasHost" value={data.lakebase.hasHost} />
              <Row label="hasDatabase" value={data.lakebase.hasDatabase} />
              <Row label="hasUser" value={data.lakebase.hasUser} />
            </Card>

            <div className="flex items-center gap-3 pt-2">
              <button
                onClick={load}
                className="px-3 py-1.5 rounded text-sm font-medium bg-slate-900 text-white hover:bg-slate-800"
              >
                Refresh
              </button>
              <button
                onClick={() => navigator.clipboard.writeText(JSON.stringify(data, null, 2))}
                className="px-3 py-1.5 rounded text-sm font-medium border border-slate-200 text-slate-700 bg-white hover:bg-slate-100 inline-flex items-center gap-1.5"
              >
                <Copy className="h-3.5 w-3.5" />
                Copy JSON
              </button>
              <Link href="/" className="text-sm text-slate-500 hover:text-slate-700 ml-auto">
                ← back to app
              </Link>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

function Card({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <section className="bg-white border border-slate-200 rounded-md">
      <header className="px-4 py-2.5 border-b border-slate-100">
        <h2 className="text-xs font-semibold uppercase tracking-wide text-slate-500">{title}</h2>
      </header>
      <div className="px-4 py-3 space-y-1.5">{children}</div>
    </section>
  );
}

function Row({
  label,
  value,
  mono,
  tone,
}: {
  label: string;
  value: string | number | boolean | null;
  mono?: boolean;
  tone?: "good" | "bad" | "warn";
}) {
  const display =
    typeof value === "boolean" ? (
      <BoolIcon v={value} />
    ) : value === null || value === undefined ? (
      <span className="text-slate-400">—</span>
    ) : (
      <span className={`${mono ? "font-mono" : ""} text-slate-900`}>{String(value)}</span>
    );
  const toneClass =
    tone === "good"
      ? "bg-emerald-50 text-emerald-800 px-1.5 py-0.5 rounded"
      : tone === "bad"
        ? "bg-rose-50 text-rose-800 px-1.5 py-0.5 rounded"
        : tone === "warn"
          ? "bg-amber-50 text-amber-800 px-1.5 py-0.5 rounded"
          : "";
  return (
    <div className="flex items-center gap-3 text-sm">
      <span className="text-slate-500 w-44 shrink-0">{label}</span>
      <span className={toneClass}>{display}</span>
    </div>
  );
}

function BoolIcon({ v }: { v: boolean }) {
  return v ? (
    <span className="inline-flex items-center gap-1 text-emerald-700">
      <CheckCircle2 className="h-3.5 w-3.5" />
      true
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-rose-700">
      <XCircle className="h-3.5 w-3.5" />
      false
    </span>
  );
}
