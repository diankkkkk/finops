import { useEffect, useRef, useState } from "react";
import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Send, ExternalLink, Loader2 } from "lucide-react";
import { Shell } from "@/components/td/shell";
import { PageHeader, Card, Callout, Loading } from "@/components/td/primitives";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { apiGet, apiPost } from "@/lib/api";

type GenieSearch = { q: string };

export const Route = createFileRoute("/genie")({
  validateSearch: (s: Record<string, unknown>): GenieSearch => ({
    q: typeof s.q === "string" ? s.q : "",
  }),
  component: GeniePage,
});

function GeniePage() {
  const { q: initialQ } = Route.useSearch();
  const cfgQ = useQuery({ queryKey: ["genie-config"], queryFn: () => apiGet("/genie/config"), retry: false });
  const cfg = cfgQ.data;
  const [q, setQ] = useState(initialQ);
  const [ans, setAns] = useState<{ answer: string; source: string } | null>(null);
  const [loading, setLoading] = useState(false);

  const ask = (question?: string) => {
    const query = (question ?? q).trim();
    if (!query) return;
    setQ(query);
    setLoading(true);
    setAns(null);
    apiPost("/genie/ask", { question: query })
      .then(setAns)
      .catch(() => setAns({ answer: "Could not answer right now. Please try again.", source: "none" }))
      .finally(() => setLoading(false));
  };

  // Auto-ask when arriving via a deep link (?q=…), once per distinct question.
  const askedFor = useRef<string | null>(null);
  useEffect(() => {
    const query = (initialQ || "").trim();
    if (query && askedFor.current !== query) {
      askedFor.current = query;
      ask(query);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [initialQ]);

  return (
    <Shell active="genie">
      <div className="space-y-6">
        <PageHeader
          eyebrow="Ask Genie"
          title="Ask in plain English, answered from governed data"
          sub="Ask in plain English — answered live from governed data, never hardcoded."
        />

        <Card
          title="Ask Genie"
          desc="Natural-language questions answered from governed data"
          tag={{ kind: "ai", label: cfg?.genie_configured ? "Genie space" : "FM fallback" }}
          right={
            cfg?.genie_url ? (
              <a href={cfg.genie_url} target="_blank" rel="noreferrer">
                <Button size="sm" variant="outline">
                  <ExternalLink className="h-3.5 w-3.5" /> Open in Genie
                </Button>
              </a>
            ) : undefined
          }
        >
          <form onSubmit={(e) => { e.preventDefault(); ask(); }} className="mb-3.5 flex flex-wrap items-center gap-2.5">
            <Input className="min-w-[320px] flex-1" value={q} onChange={(e) => setQ(e.target.value)}
                   placeholder="Ask about liquidity, alerts, a transaction…" />
            <Button type="submit" disabled={loading}>
              {loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <Send className="h-4 w-4" />} Ask
            </Button>
          </form>

          <div className="mb-2 text-[11px] font-bold uppercase tracking-[0.14em] text-muted-foreground">Showcase questions</div>
          <div className="flex flex-wrap gap-1.5">
            {(cfg?.showcase_questions || []).map((sq: string) => (
              <Button key={sq} variant="outline" size="sm" onClick={() => ask(sq)} disabled={loading}
                      className="h-auto whitespace-normal py-1.5 text-left text-[12px]">
                {sq}
              </Button>
            ))}
          </div>

          {!cfg?.genie_configured && (
            <Callout tone="navy" className="mt-3.5 text-[12.5px]">
              No Genie space attached — answering via the Foundation Model over curated, live SQL results. Attach a Genie
              space (set <span className="font-mono">GENIE_SPACE_ID</span>) to route the same questions through Genie.
            </Callout>
          )}
        </Card>

        {loading && <Loading what="governed data" />}

        {ans && (
          <Card
            title="Answer"
            desc={ans.source === "genie" ? "Answered by Genie" : ans.source === "fallback" ? "Answered by the Foundation Model over live SQL results" : "—"}
            tag={{ kind: "ai", label: ans.source === "genie" ? "genie" : "grounded" }}
          >
            <div className="whitespace-pre-wrap text-[13.5px] leading-relaxed text-foreground">{ans.answer}</div>
          </Card>
        )}

        <Callout tone="green" className="text-[13px]">
          Every answer is computed from live data in <span className="font-mono">tokenized_deposits_demo.gold</span> — never hardcoded.
        </Callout>
      </div>
    </Shell>
  );
}
