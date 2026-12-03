import { Application } from 'express';
import { getWorkspaceClient } from '@databricks/appkit';

interface AppKitWithServer {
  server: { extend(fn: (app: Application) => void): void };
}

const ENDPOINT_NAME = 'mas-188bcafe-endpoint';

interface ChatMessage {
  role: 'user' | 'assistant' | 'system';
  content: string;
}

// Simple in-memory answer cache for fresh single-turn questions (the scripted
// demo prompts). The MAS runs >60s, so a warm cache keeps repeats instant.
const cache = new Map<string, string>();
const norm = (q: string) => q.trim().toLowerCase();

/** Replay a cached answer as one Responses-API completed event. */
function replayCached(answer: string): string {
  const payload = {
    type: 'response.completed',
    response: { output: [{ type: 'final_response', content: answer }] },
  };
  return `data: ${JSON.stringify(payload)}\n\n` + 'data: [DONE]\n\n';
}

/** Pull final-answer text from the SSE buffer as it flows (final_response item
 * preferred, else all output_text deltas). */
function extract(buffer: string, prev: { finalId: string | null; final: string; all: string; completed: string | null }) {
  let { finalId, final, all, completed } = prev;
  for (const evt of buffer.split('\n\n').filter(Boolean)) {
    for (const line of evt.split('\n').filter((l) => l.startsWith('data:'))) {
      const data = line.slice(5).trim();
      if (!data || data === '[DONE]') continue;
      try {
        const obj = JSON.parse(data) as {
          type?: string; delta?: unknown; item_id?: string;
          item?: { id?: string; type?: string; name?: string };
          response?: { output?: Array<{ type?: string; name?: string; content?: unknown; text?: unknown }> };
        };
        if (obj.type === 'response.output_item.added' &&
            (obj.item?.name === 'final_response' || obj.item?.type === 'final_response') &&
            typeof obj.item.id === 'string') {
          finalId = obj.item.id; final = '';
        }
        if (obj.type === 'response.output_text.delta' && typeof obj.delta === 'string') {
          all += obj.delta;
          if (finalId && obj.item_id === finalId) final += obj.delta;
        }
        if (obj.type === 'response.completed' && obj.response?.output) {
          const fr = obj.response.output.find((o) => o.type === 'final_response' || o.name === 'final_response');
          const c = fr?.content ?? fr?.text;
          if (typeof c === 'string') completed = c;
          else if (Array.isArray(c)) {
            completed = c.map((p) => (p && typeof p === 'object' && typeof (p as { text?: unknown }).text === 'string' ? (p as { text: string }).text : '')).join('');
          }
        }
      } catch { /* keepalive */ }
    }
  }
  return { finalId, final, all, completed };
}

export function setupMasChatRoute(appkit: AppKitWithServer) {
  appkit.server.extend((app) => {
    app.post('/api/mas-chat', async (req, res) => {
      const messages = (req.body?.messages ?? []) as ChatMessage[];
      const forceRefresh = Boolean(req.body?.force_refresh);
      if (!Array.isArray(messages) || messages.length === 0) {
        res.status(400).json({ error: 'messages array required' });
        return;
      }

      const isFresh = messages.length === 1 && messages[0].role === 'user';
      const question = isFresh ? messages[0].content : '';

      if (isFresh && !forceRefresh) {
        const hit = cache.get(norm(question));
        if (hit) {
          res.setHeader('Content-Type', 'text/event-stream');
          res.setHeader('Cache-Control', 'no-cache, no-transform');
          res.setHeader('X-Cache', 'HIT');
          res.flushHeaders?.();
          res.write(replayCached(hit));
          res.end();
          return;
        }
      }

      try {
        const ws = getWorkspaceClient({});
        await ws.config.ensureResolved();
        const host = ws.config.host;
        if (!host) { res.status(500).json({ error: 'host not configured' }); return; }

        const headers = new Headers({ 'Content-Type': 'application/json' });
        await ws.config.authenticate(headers);

        const input = messages
          .filter((m) => m.role === 'user' || m.role === 'assistant')
          .map((m) => ({ role: m.role, content: m.content }));

        const upstream = await fetch(`${host}/serving-endpoints/${ENDPOINT_NAME}/invocations`, {
          method: 'POST', headers, body: JSON.stringify({ input, stream: true }),
        });
        if (!upstream.ok || !upstream.body) {
          const text = await upstream.text().catch(() => '');
          res.status(upstream.status || 502).json({ error: 'serving endpoint error', detail: text.slice(0, 500) });
          return;
        }

        res.setHeader('Content-Type', 'text/event-stream');
        res.setHeader('Cache-Control', 'no-cache, no-transform');
        res.setHeader('X-Cache', 'MISS');
        res.flushHeaders?.();

        const reader = upstream.body.getReader();
        const decoder = new TextDecoder();
        let buffer = '';
        let st = { finalId: null as string | null, final: '', all: '', completed: null as string | null };
        try {
          for (;;) {
            const { done, value } = await reader.read();
            if (done) break;
            const chunk = decoder.decode(value, { stream: true });
            res.write(chunk);
            buffer += chunk;
            const lastSep = buffer.lastIndexOf('\n\n');
            if (lastSep >= 0) {
              st = extract(buffer.slice(0, lastSep + 2), st);
              buffer = buffer.slice(lastSep + 2);
            }
          }
          if (buffer.trim()) st = extract(buffer + '\n\n', st);
        } finally {
          res.end();
        }

        if (isFresh) {
          const answer = (st.completed && st.completed.length > 0 ? st.completed : '') || st.final || st.all || '';
          if (answer.trim()) cache.set(norm(question), answer);
        }
      } catch (err) {
        console.error('[mas-chat] failed:', err);
        if (!res.headersSent) res.status(500).json({ error: (err as Error).message });
        else res.end();
      }
    });
  });
}
