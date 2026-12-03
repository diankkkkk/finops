/**
 * Direct Genie Q&A — POST /api/genie/ask
 *
 * Thin HTTP wrapper over `askGenieDirect` (server/lib/genieDirect.ts), the
 * same helper the agent's `query_data` tool uses. Kept for API callers; the
 * UI now asks data questions through the assistant dock.
 *
 * Body:  { question: string, conversationId?: string, space?: 'dm' | 'vp' }
 * Reply: GenieAnswer (see genieDirect.ts)
 */
import express, { type Application, type Request, type Response } from 'express';
import { askGenieDirect, genieHost } from '../lib/genieDirect.js';

type Deps = { genieSpaceId: string; genieSpaceVpId?: string };

export function registerGenieRoutes(app: Application, deps: Deps): void {
  const host = genieHost();

  app.post('/api/genie/ask', express.json(), async (req: Request, res: Response) => {
    const question = String(req.body?.question ?? '').trim().slice(0, 2000);
    const conversationId =
      typeof req.body?.conversationId === 'string' && req.body.conversationId ? req.body.conversationId : null;
    const spaceId = req.body?.space === 'vp' && deps.genieSpaceVpId ? deps.genieSpaceVpId : deps.genieSpaceId;
    if (!question) {
      res.status(400).json({ error: 'question is required' });
      return;
    }
    if (!spaceId || !process.env.DATABRICKS_HOST) {
      res.status(503).json({ error: 'Genie space is not configured for this app.' });
      return;
    }
    try {
      res.json(await askGenieDirect({ req, host, spaceId, question, conversationId }));
    } catch (e) {
      console.error('[genie/ask] failed', (e as Error).message);
      res.status(502).json({ error: `Genie request failed: ${(e as Error).message}` });
    }
  });
}
