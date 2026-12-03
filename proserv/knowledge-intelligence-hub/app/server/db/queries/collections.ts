/**
 * Discover "Organizer": each user's personal collections of assets.
 *
 *  - System buckets: 'reviewed' (auto on open), 'saved' (bookmark), 'downloaded'.
 *  - Custom folders: a saved search (name + criteria) that behaves as a smart
 *    folder. Membership is computed client-side from the criteria against the
 *    discoverable set, so the server only stores the folder definition.
 *
 * See migrate.ts for app.user_assets + app.user_folders DDL.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';

export type OrganizerItem = { id: string; title: string; addedAt: string | null };
export type OrganizerFolder = { id: string; name: string; criteria: Record<string, unknown>; createdAt: string | null };
export type Organizer = {
  reviewed: OrganizerItem[];
  saved: OrganizerItem[];
  downloaded: OrganizerItem[];
  folders: OrganizerFolder[];
};

const SYSTEM_BUCKETS = ['reviewed', 'saved', 'downloaded'] as const;
type SystemBucket = (typeof SYSTEM_BUCKETS)[number];

export function isSystemBucket(b: string): b is SystemBucket {
  return (SYSTEM_BUCKETS as readonly string[]).includes(b);
}

/** The user's full organizer: system buckets (with asset titles) + folders. */
export async function getOrganizer(db: AppDb, userEmail: string): Promise<Organizer> {
  const items = await db.execute(sql`
    SELECT ua.asset_id, ua.bucket, ua.added_at, a.title
    FROM app.user_assets ua
    LEFT JOIN app.assets a ON a.id = ua.asset_id
    WHERE ua.user_email = ${userEmail}
    ORDER BY ua.added_at DESC
  `);
  const out: Organizer = { reviewed: [], saved: [], downloaded: [], folders: [] };
  for (const r of items.rows as Array<Record<string, unknown>>) {
    const bucket = r.bucket as string;
    if (!isSystemBucket(bucket)) continue;
    out[bucket].push({
      id: r.asset_id as string,
      title: (r.title as string) ?? (r.asset_id as string),
      addedAt: r.added_at ? String(r.added_at) : null,
    });
  }
  const folders = await db.execute(sql`
    SELECT id, name, criteria, created_at
    FROM app.user_folders
    WHERE user_email = ${userEmail}
    ORDER BY created_at ASC
  `);
  out.folders = (folders.rows as Array<Record<string, unknown>>).map((r) => ({
    id: r.id as string,
    name: r.name as string,
    criteria: (r.criteria as Record<string, unknown>) ?? {},
    createdAt: r.created_at ? String(r.created_at) : null,
  }));
  return out;
}

/** Add or remove an asset from a system bucket. */
export async function setBucket(
  db: AppDb,
  args: { userEmail: string; assetId: string; bucket: string; on: boolean },
): Promise<Organizer> {
  if (isSystemBucket(args.bucket)) {
    if (args.on) {
      await db.execute(sql`
        INSERT INTO app.user_assets (user_email, asset_id, bucket, added_at)
        VALUES (${args.userEmail}, ${args.assetId}, ${args.bucket}, now())
        ON CONFLICT (user_email, asset_id, bucket) DO UPDATE SET added_at = now()
      `);
    } else {
      await db.execute(sql`
        DELETE FROM app.user_assets
        WHERE user_email = ${args.userEmail} AND asset_id = ${args.assetId} AND bucket = ${args.bucket}
      `);
    }
  }
  return getOrganizer(db, args.userEmail);
}

/** Create a smart folder from the current search criteria. */
export async function createFolder(
  db: AppDb,
  args: { userEmail: string; name: string; criteria: Record<string, unknown> },
): Promise<Organizer> {
  const id = `folder:${globalThis.crypto?.randomUUID?.() ?? Math.random().toString(36).slice(2)}`;
  await db.execute(sql`
    INSERT INTO app.user_folders (id, user_email, name, criteria, created_at)
    VALUES (${id}, ${args.userEmail}, ${args.name}, ${JSON.stringify(args.criteria)}::jsonb, now())
  `);
  return getOrganizer(db, args.userEmail);
}

export async function deleteFolder(
  db: AppDb,
  args: { userEmail: string; id: string },
): Promise<Organizer> {
  await db.execute(sql`
    DELETE FROM app.user_folders WHERE user_email = ${args.userEmail} AND id = ${args.id}
  `);
  return getOrganizer(db, args.userEmail);
}
