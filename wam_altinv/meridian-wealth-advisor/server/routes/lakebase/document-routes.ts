import { z } from 'zod';
import { Application } from 'express';

interface AppKitWithLakebase {
  lakebase: { query(text: string, params?: unknown[]): Promise<{ rows: Record<string, unknown>[] }> };
  server: { extend(fn: (app: Application) => void): void };
}

const TABLE_EXISTS_SQL = `
  SELECT 1 FROM information_schema.tables
  WHERE table_schema = 'app' AND table_name = 'document_edits'`;
const SETUP_SCHEMA_SQL = `CREATE SCHEMA IF NOT EXISTS app`;
const CREATE_TABLE_SQL = `
  CREATE TABLE IF NOT EXISTS app.document_edits (
    id SERIAL PRIMARY KEY,
    household_id TEXT NOT NULL,
    document_id TEXT NOT NULL,
    edit_type TEXT NOT NULL,
    patch JSONB NOT NULL DEFAULT '{}'::jsonb,
    edited_by TEXT NOT NULL DEFAULT 'advisor',
    edited_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
  )`;

const CreateBody = z.object({
  household_id: z.string().min(1),
  document_id: z.string().min(1),
  edit_type: z.enum(['add', 'update', 'delete']),
  patch: z.record(z.string(), z.unknown()).default({}),
  edited_by: z.string().default('advisor'),
});

export async function setupDocumentLakebaseRoutes(appkit: AppKitWithLakebase) {
  try {
    const { rows } = await appkit.lakebase.query(TABLE_EXISTS_SQL);
    if (rows.length === 0) {
      await appkit.lakebase.query(SETUP_SCHEMA_SQL);
      await appkit.lakebase.query(CREATE_TABLE_SQL);
      console.log('[lakebase] Created table app.document_edits');
    }
  } catch (err) {
    console.warn('[lakebase] document_edits setup failed:', (err as Error).message);
  }

  appkit.server.extend((app) => {
    app.get('/api/lakebase/document-edits', async (req, res) => {
      try {
        const hh = String(req.query.household_id ?? '');
        const result = await appkit.lakebase.query(
          'SELECT id, household_id, document_id, edit_type, patch, edited_by, edited_at FROM app.document_edits WHERE household_id = $1 ORDER BY edited_at ASC',
          [hh]
        );
        res.json(result.rows);
      } catch (err) {
        console.error('Failed to list document edits:', err);
        res.status(500).json({ error: 'Failed to list document edits' });
      }
    });

    app.post('/api/lakebase/document-edits', async (req, res) => {
      try {
        const parsed = CreateBody.safeParse(req.body);
        if (!parsed.success) {
          res.status(400).json({ error: 'invalid body' });
          return;
        }
        const { household_id, document_id, edit_type, patch, edited_by } = parsed.data;
        const result = await appkit.lakebase.query(
          `INSERT INTO app.document_edits (household_id, document_id, edit_type, patch, edited_by)
           VALUES ($1, $2, $3, $4::jsonb, $5)
           RETURNING id, household_id, document_id, edit_type, patch, edited_by, edited_at`,
          [household_id, document_id, edit_type, JSON.stringify(patch), edited_by]
        );
        res.status(201).json(result.rows[0]);
      } catch (err) {
        console.error('Failed to create document edit:', err);
        res.status(500).json({ error: 'Failed to create document edit' });
      }
    });

    // Delete a single edit row by id (used to undo an add/update/delete).
    app.delete('/api/lakebase/document-edits/:id', async (req, res) => {
      try {
        await appkit.lakebase.query('DELETE FROM app.document_edits WHERE id = $1', [req.params.id]);
        res.status(204).send();
      } catch (err) {
        console.error('Failed to delete document edit:', err);
        res.status(500).json({ error: 'Failed to delete document edit' });
      }
    });
  });
}
