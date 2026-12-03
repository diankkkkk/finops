// Client for the cache-first agent surface (/api/agent). Mirrors the server's
// structured-output contract (server/agentCatalog.ts).
export interface AgentMetric {
  label: string;
  value: string;
  delta?: string;
  accent?: 'good' | 'bad' | 'warn' | 'muted';
}
export interface AgentCitation {
  doc: string;
  page?: number;
  snippet: string;
}
export interface AgentSection {
  title?: string;
  body?: string;
  bullets?: string[];
}
/** What grounded the answer — surfaced so it reads as "your governed data + your
 *  context", not a generic LLM. */
export interface AgentGrounding {
  tables?: string[]; // governed Unity Catalog tables the agent queried
  contextDocs?: string[]; // injected context the desk owns (strategy notes, PRDs, filings)
}
export interface AgentOutput {
  headline?: string;
  sections?: AgentSection[];
  metrics?: AgentMetric[];
  citations?: AgentCitation[];
  grounding?: AgentGrounding;
  source: 'cached' | 'mas' | 'ka' | 'genie' | 'fallback';
  model?: string;
  steps?: string[];
}

export async function runAgent(task: string, cacheKey: string, prompt?: string): Promise<AgentOutput> {
  const res = await fetch('/api/agent', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ task, cacheKey, prompt }),
  });
  if (!res.ok) throw new Error(`agent ${res.status}`);
  return res.json() as Promise<AgentOutput>;
}
