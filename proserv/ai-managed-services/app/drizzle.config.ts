import 'dotenv/config';
import type { Config } from 'drizzle-kit';

/**
 * drizzle-kit config for generating SQL migrations at dev time.
 *
 * Migrations are generated (`npm run db:generate`) into ./drizzle/ and
 * applied at app startup by server/db/migrate.ts. They ARE committed: run
 * `npm run db:generate` locally after editing server/db/schema.ts and commit
 * the new incremental migration. The Apps container build never regenerates
 * them. We do NOT use `drizzle-kit push`.
 *
 * The dbCredentials block below is only used for `drizzle-kit introspect`
 * and similar schema-reading commands (not for migration generation).
 * Generation is schema-only and doesn't need a live connection.
 */
export default {
  schema: './server/db/schema.ts',
  out: './drizzle',
  dialect: 'postgresql',
  schemaFilter: ['app'],
  dbCredentials: {
    host: process.env.PGHOST ?? '',
    port: Number(process.env.PGPORT ?? 5432),
    database: process.env.PGDATABASE ?? 'databricks_postgres',
    ssl: process.env.PGSSLMODE === 'require' ? { rejectUnauthorized: false } : false,
    // Auth is resolved by the pool at runtime via Lakebase OAuth;
    // drizzle-kit generate doesn't connect, so no credential field here.
    user: process.env.PGUSER ?? '',
  },
} satisfies Config;
