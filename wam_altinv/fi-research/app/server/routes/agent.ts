import { Application } from 'express';
import { getWorkspaceClient } from '@databricks/appkit';
import { lookupCatalog, type AgentOutput } from '../agentCatalog';

interface AppKitWithServer {
  server: { extend(fn: (app: Application) => void): void };
}

const MAS_ENDPOINT = 'mas-188bcafe-endpoint';

// Warm cache for live (non-catalog) responses so repeats are instant.
const mem = new Map<string, AgentOutput>();

/** Best-effort non-streaming MAS call → plain answer text. */
async function callMas(prompt: string): Promise<string> {
  const ws = getWorkspaceClient({});
  await ws.config.ensureResolved();
  const host = ws.config.host;
  if (!host) throw new Error('host not configured');
  const headers = new Headers({ 'Content-Type': 'application/json' });
  await ws.config.authenticate(headers);
  const r = await fetch(`${host}/serving-endpoints/${MAS_ENDPOINT}/invocations`, {
    method: 'POST',
    headers,
    body: JSON.stringify({ input: [{ role: 'user', content: prompt }], stream: false }),
  });
  if (!r.ok) throw new Error(`MAS ${r.status}`);
  const j = (await r.json()) as { output?: Array<{ type?: string; name?: string; content?: unknown }> };
  const fr = j.output?.find((o) => o.type === 'final_response' || o.name === 'final_response') ?? j.output?.[j.output.length - 1];
  const c = fr?.content;
  if (typeof c === 'string') return c;
  if (Array.isArray(c)) return c.map((p) => (p && typeof p === 'object' && 'text' in p ? String((p as { text: unknown }).text) : '')).join('');
  return JSON.stringify(j).slice(0, 800);
}

export function setupAgentRoute(appkit: AppKitWithServer) {
  appkit.server.extend((app) => {
    // Cache-first structured agent output. The client (<AgentRun>) supplies the
    // "thinking" animation; this returns the structured payload.
    app.post('/api/agent', async (req, res) => {
      const body = (req.body ?? {}) as { task?: string; cacheKey?: string; prompt?: string };
      const task = String(body.task ?? '');
      const cacheKey = String(body.cacheKey ?? '');
      const prompt = String(body.prompt ?? cacheKey);
      if (!task || !cacheKey) {
        res.status(400).json({ error: 'task and cacheKey required' });
        return;
      }

      const key = `${task}:${cacheKey}`;
      const cached = lookupCatalog(task, cacheKey) ?? mem.get(key);
      if (cached) {
        res.setHeader('X-Cache', 'HIT');
        res.json(cached);
        return;
      }

      // Live fallback (best-effort). Catalog covers the scripted prompts, so this
      // is only hit for ad-hoc input.
      try {
        const answer = await callMas(prompt);
        const out: AgentOutput = { sections: [{ body: answer }], source: 'mas', model: MAS_ENDPOINT };
        mem.set(key, out);
        res.setHeader('X-Cache', 'MISS');
        res.json(out);
      } catch (err) {
        console.error('[agent] live fallback failed:', err);
        res.json({
          headline: 'No cached result',
          sections: [{ body: 'This prompt is not in the demo cache and the live agent could not be reached.' }],
          source: 'fallback',
        } satisfies AgentOutput);
      }
    });
  });
}
