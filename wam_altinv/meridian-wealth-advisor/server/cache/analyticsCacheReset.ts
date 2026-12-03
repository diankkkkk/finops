// One-shot invalidation of AppKit's persistent analytics result cache.
//
// AppKit's analytics plugin caches every query result in Lakebase
// (`appkit.appkit_cache_entries`) with a hardcoded 1-hour TTL, keyed by
// query-key + params + SQL-text hash. When we reseed the warehouse (e.g. add
// families), already-cached param bindings (a specific advisor_id, or the
// firm-wide 'ALL') keep serving the pre-reseed rows until their TTL lapses —
// which is why a fresh data load can still show the old household count in the
// switcher for some personas but not others.
//
// This clears those entries on boot, but only when RESET_TOKEN below changes,
// so day-to-day caching still works. Bump the token whenever the seed data
// changes and you need every persona to see it immediately.

interface AppKitLakebase {
  lakebase: { query(text: string, params?: unknown[]): Promise<{ rows: Record<string, unknown>[] }> };
}

// Bump this string whenever seed data changes and the cache must be flushed.
const RESET_TOKEN = '2026-07-22-r6-growth-variation';

const MARKER_TABLE = 'app.appkit_cache_reset_marker';
const CACHE_TABLE = 'appkit.appkit_cache_entries';

export async function resetAnalyticsCacheOnce(appkit: AppKitLakebase): Promise<void> {
  try {
    await appkit.lakebase.query('CREATE SCHEMA IF NOT EXISTS app');
    await appkit.lakebase.query(
      `CREATE TABLE IF NOT EXISTS ${MARKER_TABLE} (token TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW())`
    );

    const { rows } = await appkit.lakebase.query(`SELECT 1 FROM ${MARKER_TABLE} WHERE token = $1`, [RESET_TOKEN]);
    if (rows.length > 0) return; // already flushed for this token

    // Clear the analytics result cache so every param binding re-queries the
    // warehouse. TRUNCATE is safe: the table is a pure cache and repopulates on
    // the next request. If the cache table doesn't exist yet (Lakebase storage
    // not initialized), the DELETE is a no-op guarded by the catch.
    try {
      await appkit.lakebase.query(`TRUNCATE TABLE ${CACHE_TABLE}`);
      console.log('[analytics-cache-reset] flushed AppKit analytics cache');
    } catch (err) {
      console.warn('[analytics-cache-reset] cache table not present yet:', (err as Error).message);
    }

    await appkit.lakebase.query(`INSERT INTO ${MARKER_TABLE} (token) VALUES ($1) ON CONFLICT DO NOTHING`, [
      RESET_TOKEN,
    ]);
  } catch (err) {
    console.warn('[analytics-cache-reset] skipped:', (err as Error).message);
  }
}
