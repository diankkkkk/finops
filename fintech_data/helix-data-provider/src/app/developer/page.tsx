import { Code, GitBranch, Github, Package } from "lucide-react";
import { ModulePage, SectionCard } from "@/components/helix/module-page";
import { WhyDatabricks } from "@/components/helix/why-databricks";
import { BrandedText } from "@/components/helix/branded-text";

// Helper: lowercase the brand name when using it in package names / URLs.
// BrandedText handles the "Helix" → brand swap; we just need to also
// make the displayed form lowercase for the install lines.

const MODELS = [
  {
    name: "credit-risk-classifier",
    version: "v2.3.1",
    framework: "MLflow · sklearn",
    description: "Binary classifier predicting one-year default risk for IG/HY issuers. Inputs: financial ratios, spread history, ratings.",
    accuracy: "AUC 0.86",
  },
  {
    name: "spread-forecast-arima",
    version: "v1.0.4",
    framework: "MLflow · statsmodels",
    description: "ARIMA model forecasting weekly IG OAS spread 4 weeks ahead. Trained on FRED BAMLC0A0CM since 1996.",
    accuracy: "MAPE 8.2%",
  },
  {
    name: "equity-anomaly-detector",
    version: "v3.1.0",
    framework: "MLflow · PyTorch",
    description: "LSTM autoencoder flagging unusual intraday price patterns in S&P 500 equities.",
    accuracy: "Precision 0.71",
  },
  {
    name: "esg-text-classifier",
    version: "v0.9.0",
    framework: "MLflow · transformers",
    description: "DistilBERT model assigning ESG categories to news headlines and disclosures.",
    accuracy: "F1 0.78",
  },
];

const SDKS = [
  { name: "Python SDK",     status: "GA",      version: "0.7.2", install: "pip install Helix-sdk" },
  { name: "TypeScript SDK", status: "Beta",    version: "0.4.0", install: "npm install @Helix/sdk" },
  { name: "REST API",       status: "GA",      version: "v1",    install: "https://api.Helix.example/v1" },
];

export default function DeveloperPage() {
  return (
      <ModulePage
        breadcrumb={[
          { label: "Developer Community" },
        ]}
        title="Developer Community"
        blurb="Models, SDKs, APIs, and reference implementations to build on top of Helix data."
        toolbar={<WhyDatabricks sectionId="developer" />}
      >
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2">
            <SectionCard title="Model catalog">
              <ul className="divide-y divide-slate-100">
                {MODELS.map((m) => (
                  <li key={m.name} className="py-4 first:pt-0 last:pb-0">
                    <div className="flex items-start gap-3">
                      <div className="h-9 w-9 rounded bg-purple-50 text-purple-700 inline-flex items-center justify-center shrink-0">
                        <Package className="h-4 w-4" />
                      </div>
                      <div className="flex-1">
                        <div className="flex items-center gap-2">
                          <code className="text-[13.5px] font-mono font-semibold text-slate-900">
                            {m.name}
                          </code>
                          <span className="text-[11px] text-slate-500 font-mono">{m.version}</span>
                          <span className="text-[11px] px-1.5 py-0.5 rounded bg-slate-100 text-slate-600">
                            {m.framework}
                          </span>
                        </div>
                        <p className="mt-1 text-[12.5px] text-slate-600 leading-relaxed">
                          {m.description}
                        </p>
                        <div className="mt-1.5 text-[11px] text-slate-500 font-mono">
                          {m.accuracy}
                        </div>
                      </div>
                    </div>
                  </li>
                ))}
              </ul>
            </SectionCard>
          </div>

          <div className="space-y-5">
            <SectionCard title="SDKs & APIs">
              <ul className="space-y-3">
                {SDKS.map((s) => (
                  <li key={s.name}>
                    <div className="flex items-center justify-between">
                      <div className="flex items-center gap-2">
                        <Code className="h-3.5 w-3.5 text-slate-400" />
                        <span className="text-[13px] font-medium text-slate-900">{s.name}</span>
                      </div>
                      <span className={`text-[10px] font-semibold uppercase tracking-wide px-1.5 py-0.5 rounded ${
                        s.status === "GA"
                          ? "bg-emerald-50 text-emerald-700"
                          : "bg-blue-50 text-blue-700"
                      }`}>
                        {s.status}
                      </span>
                    </div>
                    <div className="mt-1 text-[11px] text-slate-500 font-mono break-all">
                      <BrandedText>{s.install}</BrandedText>
                    </div>
                  </li>
                ))}
              </ul>
            </SectionCard>

            <SectionCard title="Resources">
              <ul className="space-y-2 text-[13px]">
                <li className="flex items-center gap-2 text-slate-700 hover:text-[color:var(--brand-topbar)] cursor-pointer">
                  <Github className="h-3.5 w-3.5" /> <BrandedText>github.com/Helix</BrandedText>
                </li>
                <li className="flex items-center gap-2 text-slate-700 hover:text-[color:var(--brand-topbar)] cursor-pointer">
                  <GitBranch className="h-3.5 w-3.5" /> Sample notebooks
                </li>
                <li className="flex items-center gap-2 text-slate-700 hover:text-[color:var(--brand-topbar)] cursor-pointer">
                  <Code className="h-3.5 w-3.5" /> Quickstart guides
                </li>
              </ul>
            </SectionCard>
          </div>
        </div>
      </ModulePage>
  );
}
