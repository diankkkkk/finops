import Link from "next/link";
import { notFound } from "next/navigation";
import {
  ChevronRight,
  Boxes,
  ShieldCheck,
  ArrowRight,
  Zap,
  LockKeyhole,
  Code2,
  Gauge,
  KeyRound,
  Tags,
} from "lucide-react";
import { ModelTryIt } from "@/components/helix/model-try-it";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";
import { GetDataActions } from "@/components/helix/get-data-actions";
import { MODELS, getModel } from "@/lib/models";
import { getModelExtras } from "@/lib/model-extras";
import { relativeTimeShort } from "@/lib/relative-time";

export function generateStaticParams() {
  return MODELS.map((m) => ({ id: m.id }));
}

export default async function ModelDetailPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  const model = getModel(id);
  if (!model) notFound();
  const extras = getModelExtras(id);

  const isApiMode = model.productionMode === "api";
  const isEnrichmentCat = model.category === "Enrichment";

  // Icon represents the CATEGORY (what the thing does).
  // Badge represents the PRODUCTION MODE (how it's delivered + whether
  // inputs are sensitive enough to need privacy-preserving compute).
  const CategoryIcon = isEnrichmentCat ? Tags : Boxes;
  const categoryIconClass = isEnrichmentCat
    ? "bg-emerald-50 text-emerald-600"
    : "bg-violet-50 text-violet-600";

  return (
      <div className="px-10 py-6 h-full overflow-auto">
        {/* Breadcrumb */}
        <nav className="flex items-center gap-1 text-[12px] text-slate-500 mb-3 min-w-0">
          <Link href="/products" className="hover:text-slate-900">Products</Link>
          <ChevronRight className="h-3 w-3" />
          <span className="text-slate-900 font-medium truncate">{model.name}</span>
        </nav>

        {/* Header */}
        <div className="pb-6 border-b border-slate-200">
          <div className="flex items-start justify-between gap-4 mb-3">
            <div className="flex items-center gap-3">
              <div className={`h-10 w-10 rounded inline-flex items-center justify-center shrink-0 ${categoryIconClass}`}>
                <CategoryIcon className="h-5 w-5" />
              </div>
              <h1 className="text-[28px] font-semibold tracking-tight text-slate-900">
                <BrandedText>{model.name}</BrandedText>
              </h1>
            </div>
            <div className="shrink-0 flex items-center gap-2">
              <WhyDatabricks sectionId="models-catalog" />
              <a
                href={isApiMode ? "#integrate" : "#production"}
                className="inline-flex items-center gap-1.5 px-3 py-2 rounded-md text-[13px] font-medium text-slate-700 border border-slate-300 bg-white hover:bg-slate-50"
              >
                {isApiMode ? <KeyRound className="h-4 w-4" /> : <ShieldCheck className="h-4 w-4" />}
                {isApiMode ? "Integration details" : "Production setup"}
              </a>
              <GetDataActions entity={{ id: model.id, name: model.name }} kind="model" />
            </div>
          </div>
          <p className="text-[13.5px] text-slate-700 leading-relaxed max-w-3xl">
            <BrandedText>{model.description}</BrandedText>
          </p>
          <div className="mt-4 flex flex-wrap items-center gap-2 text-[12px]">
            <span className="px-2 py-0.5 rounded text-slate-700 bg-slate-100 border border-slate-200">
              {model.category}
            </span>
            <span className="text-slate-300 mx-1">·</span>
            <span className="text-slate-600">
              <span className="font-mono text-slate-900">{model.version}</span>
            </span>
            <span className="text-slate-300 mx-1">·</span>
            <span className="text-slate-600">
              Updated <span className="text-slate-900">{relativeTimeShort(model.lastUpdated)}</span>
            </span>
            <span className="text-slate-300 mx-1">·</span>
            <span className="text-slate-600">{model.refreshCadence}</span>
            <span className="text-slate-300 mx-1">·</span>
            {isApiMode ? (
              <span className="inline-flex items-center gap-1 text-[10.5px] font-medium px-1.5 py-[1px] rounded-full border border-blue-200 bg-blue-50 text-[color:var(--brand-topbar)]">
                <Code2 className="h-2.5 w-2.5" />
                REST API
              </span>
            ) : (
              <span className="inline-flex items-center gap-1 text-[10.5px] font-medium px-1.5 py-[1px] rounded-full border border-violet-200 bg-violet-50 text-violet-700">
                <LockKeyhole className="h-2.5 w-2.5" />
                Privacy-Enhancing
              </span>
            )}
          </div>
        </div>

        {/* Key Information — Use Cases / Benefits / Features.
            Mirrors the /products/[id] pattern; plain section headings + disc bullets. */}
        {extras && (
          <section className="mt-6 mb-6 border-b border-slate-200 pb-6">
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
              <KeyInfoPanel title="Use Cases" items={extras.useCases} />
              <KeyInfoPanel title="Benefits"  items={extras.benefits} />
              <KeyInfoPanel title="Features"  items={extras.features} />
            </div>
          </section>
        )}

        {/* Methodology */}
        <div className="mt-6">
          <h2 className="text-[15px] font-semibold text-slate-900 mb-2">Methodology</h2>
          <p className="text-[13px] text-slate-700 leading-relaxed max-w-3xl">
            <BrandedText>{model.methodology}</BrandedText>
          </p>
        </div>

        {/* Input + Output schemas */}
        <div className="mt-6 grid grid-cols-1 lg:grid-cols-2 gap-5">
          <div className="bg-white border border-slate-200 rounded-md p-5">
            <div className="flex items-center gap-2 mb-3">
              <ArrowRight className="h-4 w-4 text-slate-500" />
              <h2 className="text-[14px] font-semibold text-slate-900">Input Schema</h2>
              <span className="text-[11px] text-slate-500">(you send)</span>
            </div>
            <table className="w-full text-[12.5px]">
              <thead>
                <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-3">Column</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Description</th>
                </tr>
              </thead>
              <tbody>
                {model.inputs.map((f) => (
                  <tr key={f.name} className="border-b border-slate-100">
                    <td className="py-2 pr-3 font-mono font-medium text-slate-900">{f.name}</td>
                    <td className="py-2 pr-3 font-mono text-[11.5px] text-slate-600">{f.type}</td>
                    <td className="py-2 pr-3 text-slate-700">
                      {f.description}
                      {f.example && (
                        <span className="ml-1 text-slate-400 font-mono text-[11px]">
                          e.g. {f.example}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          <div className="bg-white border border-slate-200 rounded-md p-5">
            <div className="flex items-center gap-2 mb-3">
              <ArrowRight
                className={`h-4 w-4 rotate-180 ${isEnrichmentCat ? "text-emerald-600" : "text-violet-600"}`}
              />
              <h2 className="text-[14px] font-semibold text-slate-900">Output Schema</h2>
              <span className="text-[11px] text-slate-500">(you receive)</span>
            </div>
            <table className="w-full text-[12.5px]">
              <thead>
                <tr className="text-left text-[10.5px] font-semibold uppercase tracking-wide text-slate-500 border-b border-slate-200">
                  <th className="py-2 pr-3">Column</th>
                  <th className="py-2 pr-3">Type</th>
                  <th className="py-2 pr-3">Description</th>
                </tr>
              </thead>
              <tbody>
                {model.outputs.map((f) => (
                  <tr key={f.name} className="border-b border-slate-100">
                    <td className="py-2 pr-3 font-mono font-medium text-slate-900">{f.name}</td>
                    <td className="py-2 pr-3 font-mono text-[11.5px] text-slate-600">{f.type}</td>
                    <td className="py-2 pr-3 text-slate-700">
                      {f.description}
                      {f.example && (
                        <span className="ml-1 text-slate-400 font-mono text-[11px]">
                          e.g. {f.example}
                        </span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>

        {/* Live API surface */}
        <div id="try-it" className="mt-8 scroll-mt-6">
          <div className="flex items-center gap-2 mb-3">
            <div className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-blue-50 text-[color:var(--brand-topbar)]">
              {isApiMode ? <Code2 className="h-4 w-4" /> : <Zap className="h-4 w-4" />}
            </div>
            <h2 className="text-[16px] font-semibold text-slate-900">
              {isApiMode ? "Call the API" : "Try with JSON"}
            </h2>
            <span className="text-[12px] text-slate-500">
              — {isApiMode ? "the actual production endpoint" : "sanity-check the inputs/outputs in seconds"}
            </span>
          </div>
          <p className="text-[12.5px] text-slate-600 mb-4 max-w-3xl leading-relaxed">
            {isApiMode ? (
              <>
                Drop a request payload below and hit Run. This is the same endpoint your production pipeline will call — same response shape, same latency, same per-call billing. Jump to <a href="#integrate" className="text-[color:var(--brand-topbar)] hover:underline">Integration details</a> below for auth, rate limits, and SDK snippets when you&apos;re ready to wire it in.
              </>
            ) : (
              <>
                <BrandedText>Drop a handful of holdings into the request body and run it through the model — Helix executes server-side, you get the JSON output back. Useful for sanity-checking the inputs/outputs before committing to a Clean Room contract. When you&apos;re ready to run real portfolios at scale, jump to </BrandedText>
                <a href="#production" className="text-[color:var(--brand-topbar)] hover:underline">Production setup</a> below.
              </>
            )}
          </p>
          {model.sampleRun && model.apiEndpoint && (
            <ModelTryIt
              apiEndpoint={model.apiEndpoint}
              sampleInput={model.sampleRun.inputs}
              sampleOutput={model.sampleRun.outputs}
            />
          )}
        </div>

        {/* Production section — branches by productionMode */}
        {isApiMode ? <ApiIntegrationSection model={model} /> : <CleanRoomSection model={model} />}
      </div>
  );
}

/* ── Analytics models: Production via Clean Room ───────────────────────── */

function CleanRoomSection({ model: _model }: { model: ReturnType<typeof getModel> }) {
  return (
    <div id="production" className="mt-10 scroll-mt-6">
      <div className="flex items-center gap-2 mb-3">
        <div className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-violet-50 text-violet-600">
          <ShieldCheck className="h-4 w-4" />
        </div>
        <h2 className="text-[16px] font-semibold text-slate-900">
          Production setup — private at scale
        </h2>
      </div>
      <p className="text-[12.5px] text-slate-600 mb-4 max-w-3xl leading-relaxed">
        <BrandedText>When you&apos;re ready to run your real portfolio data (thousands of holdings, periodic refresh, regulatory audit trail) and you don&apos;t want it sitting in a JSON request body, Helix provisions a private execution environment for your account. You never touch our backend infrastructure; Helix runs everything via the same API surface you tested above.</BrandedText>
      </p>

      <div className="bg-white border border-slate-200 rounded-md p-5">
        <div className="grid grid-cols-1 md:grid-cols-4 gap-5">
          {[
            {
              step: "1",
              title: "Sign an SLA",
              body: "One-time agreement defining the input columns, output columns, refresh cadence, and per-run pricing.",
            },
            {
              step: "2",
              title: "Connect your data",
              body: "Share your portfolio table into the private compute environment we set up for you, using whichever open sharing protocol matches your catalog (Delta Sharing, Iceberg REST). Or upload via secure SFTP / API.",
            },
            {
              step: "3",
              title: "Invoke via API",
              body: "Same endpoint shape as the Try-It above. The model runs in the private environment — your data and our model never sit in the same place outside that environment.",
            },
            {
              step: "4",
              title: "Receive results",
              body: "Outputs land in your Unity Catalog (or via API response). Per-invocation audit log captures inputs row count, outputs row count, latency, and billing record.",
            },
          ].map((s) => (
            <div key={s.step}>
              <div className="flex items-center gap-2 mb-2">
                <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-violet-100 text-violet-700 text-[11px] font-semibold">
                  {s.step}
                </span>
                <h3 className="text-[13px] font-semibold text-slate-900">{s.title}</h3>
              </div>
              <p className="text-[12px] text-slate-600 leading-relaxed"><BrandedText>{s.body}</BrandedText></p>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}

/* ── Enrichment services: API Integration ──────────────────────────────── */

function ApiIntegrationSection({ model }: { model: NonNullable<ReturnType<typeof getModel>> }) {
  const endpointUrl = `https://api.helix.example${model.apiEndpoint ?? ""}`;

  const curlSample = `curl -X POST '${endpointUrl}' \\
  -H 'Authorization: Bearer $HELIX_API_KEY' \\
  -H 'Content-Type: application/json' \\
  -d '${JSON.stringify(model.sampleRun?.inputs?.slice(0, 2) ?? [], null, 2)
    .replace(/\n/g, "\n  ")}'`;

  const pythonSample = `import os, requests

resp = requests.post(
    "${endpointUrl}",
    headers={"Authorization": f"Bearer {os.environ['HELIX_API_KEY']}"},
    json=${JSON.stringify(model.sampleRun?.inputs?.slice(0, 2) ?? [], null, 4)
      .replace(/\n/g, "\n    ")},
    timeout=10,
)
rows = resp.json()`;

  return (
    <div id="integrate" className="mt-10 scroll-mt-6">
      <div className="flex items-center gap-2 mb-3">
        <div className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-emerald-50 text-emerald-600">
          <Code2 className="h-4 w-4" />
        </div>
        <h2 className="text-[16px] font-semibold text-slate-900">
          API integration
        </h2>
        <span className="text-[12px] text-slate-500">— wire the lookup into your pipeline</span>
      </div>
      <p className="text-[12.5px] text-slate-600 mb-4 max-w-3xl leading-relaxed">
        <BrandedText>This is a high-throughput lookup service. The production mode is the same API you just used — no Clean Room contract, no per-customer environment. Provision an API key, respect the rate limits, and call as often as your pipeline needs.</BrandedText>
      </p>

      {/* Auth / Rate limits / SLA tiles */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-4 mb-5">
        <InfoTile
          icon={KeyRound}
          title="Authentication"
          body="Bearer-token API key minted under your Account → API keys page. Per-key scopes restrict which endpoints the key can call; rotation supported without downtime."
        />
        <InfoTile
          icon={Gauge}
          title="Rate limits"
          body="Standard tier: 100 requests/second per key, 10M lookups/month. Enterprise: 1,000 rps, unlimited monthly volume. Bursts above the limit return HTTP 429 with a `Retry-After` header."
        />
        <InfoTile
          icon={ShieldCheck}
          title="SLA"
          body="99.95% availability, p95 latency under 250ms, 24×7 paged support on Enterprise. Per-call audit log retained 13 months for compliance."
        />
      </div>

      {/* SDK snippets */}
      <div className="bg-white border border-slate-200 rounded-md overflow-hidden">
        <div className="px-4 py-2 border-b border-slate-200 bg-slate-50 text-[11px] font-semibold uppercase tracking-wide text-slate-500">
          Example calls
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-2 divide-y lg:divide-y-0 lg:divide-x divide-slate-200">
          <CodeBlock label="curl" code={curlSample} />
          <CodeBlock label="Python" code={pythonSample} />
        </div>
      </div>

      <p className="mt-4 text-[12px] text-slate-500 italic">
        Want a typed SDK? The TypeScript and Python SDKs under <Link href="/developer" className="text-[color:var(--brand-topbar)] hover:underline">Developer → SDKs &amp; APIs</Link> auto-generate from the endpoint&apos;s OpenAPI spec, so the input/output types above are guaranteed to match.
      </p>
    </div>
  );
}

/** Key Information panel — plain heading + disc bullets, no icons. */
function KeyInfoPanel({ title, items }: { title: string; items: string[] }) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-5">
      <h2 className="text-[14px] font-semibold text-slate-900 mb-3">{title}</h2>
      <ul className="list-disc pl-5 space-y-1.5 marker:text-slate-400">
        {items.map((it, i) => (
          <li key={i} className="text-[12.5px] text-slate-700 leading-relaxed">
            <BrandedText>{it}</BrandedText>
          </li>
        ))}
      </ul>
    </div>
  );
}

function InfoTile({
  icon: Icon,
  title,
  body,
}: {
  icon: typeof Code2;
  title: string;
  body: string;
}) {
  return (
    <div className="bg-white border border-slate-200 rounded-md p-4">
      <div className="flex items-center gap-2 mb-2">
        <Icon className="h-4 w-4 text-emerald-600" />
        <h3 className="text-[13px] font-semibold text-slate-900">{title}</h3>
      </div>
      <p className="text-[12px] text-slate-600 leading-relaxed"><BrandedText>{body}</BrandedText></p>
    </div>
  );
}

function CodeBlock({ label, code }: { label: string; code: string }) {
  return (
    <div>
      <div className="px-4 py-1.5 text-[10.5px] font-mono uppercase tracking-wide text-slate-500 bg-slate-50/60 border-b border-slate-100">
        {label}
      </div>
      <pre className="px-4 py-3 text-[12px] font-mono text-slate-800 whitespace-pre overflow-x-auto leading-relaxed">
        <BrandedText>{code}</BrandedText>
      </pre>
    </div>
  );
}
