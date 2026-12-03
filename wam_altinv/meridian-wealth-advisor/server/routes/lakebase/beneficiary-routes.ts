import { z } from 'zod';
import { Application } from 'express';

interface AppKitWithLakebase {
  lakebase: { query(text: string, params?: unknown[]): Promise<{ rows: Record<string, unknown>[] }> };
  server: { extend(fn: (app: Application) => void): void };
}

const TABLE_EXISTS_SQL = `
  SELECT 1 FROM information_schema.tables
  WHERE table_schema = 'app' AND table_name = 'beneficiary_edits'`;
const SETUP_SCHEMA_SQL = `CREATE SCHEMA IF NOT EXISTS app`;
const CREATE_TABLE_SQL = `
  CREATE TABLE IF NOT EXISTS app.beneficiary_edits (
    id SERIAL PRIMARY KEY,
    household_id TEXT NOT NULL,
    person_key TEXT NOT NULL,
    edit_type TEXT NOT NULL,
    patch JSONB NOT NULL DEFAULT '{}'::jsonb,
    edited_by TEXT NOT NULL DEFAULT 'advisor',
    edited_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
  )`;

const CreateBody = z.object({
  household_id: z.string().min(1),
  person_key: z.string().min(1),
  edit_type: z.enum(['add', 'edit', 'remove', 'confirm']),
  patch: z.record(z.string(), z.unknown()).default({}),
  edited_by: z.string().default('advisor'),
});

export async function setupBeneficiaryLakebaseRoutes(appkit: AppKitWithLakebase) {
  try {
    const { rows } = await appkit.lakebase.query(TABLE_EXISTS_SQL);
    if (rows.length === 0) {
      await appkit.lakebase.query(SETUP_SCHEMA_SQL);
      await appkit.lakebase.query(CREATE_TABLE_SQL);
      console.log('[lakebase] Created table app.beneficiary_edits');
    }
  } catch (err) {
    console.warn('[lakebase] beneficiary_edits setup failed:', (err as Error).message);
  }

  appkit.server.extend((app) => {
    app.get('/api/lakebase/beneficiary-edits', async (req, res) => {
      try {
        const hh = String(req.query.household_id ?? '');
        const result = await appkit.lakebase.query(
          'SELECT id, household_id, person_key, edit_type, patch, edited_by, edited_at FROM app.beneficiary_edits WHERE household_id = $1 ORDER BY edited_at ASC',
          [hh],
        );
        res.json(result.rows);
      } catch (err) {
        console.error('Failed to list beneficiary edits:', err);
        res.status(500).json({ error: 'Failed to list beneficiary edits' });
      }
    });

    app.post('/api/lakebase/beneficiary-edits', async (req, res) => {
      try {
        const parsed = CreateBody.safeParse(req.body);
        if (!parsed.success) { res.status(400).json({ error: 'invalid body' }); return; }
        const { household_id, person_key, edit_type, patch, edited_by } = parsed.data;
        const result = await appkit.lakebase.query(
          `INSERT INTO app.beneficiary_edits (household_id, person_key, edit_type, patch, edited_by)
           VALUES ($1, $2, $3, $4::jsonb, $5)
           RETURNING id, household_id, person_key, edit_type, patch, edited_by, edited_at`,
          [household_id, person_key, edit_type, JSON.stringify(patch), edited_by],
        );
        res.status(201).json(result.rows[0]);
      } catch (err) {
        console.error('Failed to create beneficiary edit:', err);
        res.status(500).json({ error: 'Failed to create beneficiary edit' });
      }
    });

    app.delete('/api/lakebase/beneficiary-edits/:household_id', async (req, res) => {
      try {
        await appkit.lakebase.query('DELETE FROM app.beneficiary_edits WHERE household_id = $1', [req.params.household_id]);
        res.status(204).send();
      } catch (err) {
        console.error('Failed to reset beneficiary edits:', err);
        res.status(500).json({ error: 'Failed to reset beneficiary edits' });
      }
    });
  });
}
