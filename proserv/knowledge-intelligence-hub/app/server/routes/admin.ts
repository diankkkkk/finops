import type { Application } from 'express';
import { syncFromDelta, wipeMirroredTables } from '../db/sync.js';
import { seedExpertise } from '../db/queries/govern.js';
import { seedDemoEngagements, seedDiscoverVolume } from '../db/queries/demoSeed.js';
import type { AppDb } from '../db/index.js';

/**
 * Demo-only admin routes. /api/admin/reset wipes the app-owned tables and
 * re-syncs the mirror from Delta — click it between demos to start clean.
 */

type DataConfig = Parameters<typeof syncFromDelta>[1];

export function registerAdminRoutes(
  app: Application,
  deps: { db: AppDb; data: DataConfig | undefined },
): void {
  const { db, data } = deps;
  app.post('/api/admin/reset', async (_req, res) => {
    await wipeMirroredTables(db);
    if (data) {
      await syncFromDelta(db, data, { forceIfAnyEmpty: true });
    }
    // Re-derive the expert graph over the freshly-synced people (wipe cleared it).
    await seedExpertise(db);
    // Restore the synthetic demo engagements into "Uploaded Today".
    await seedDemoEngagements(db);
    // Restore the big-firm discoverable volume.
    await seedDiscoverVolume(db);
    res.json({ ok: true });
  });
}
