/**
 * Discover feedback: per-user, per-asset ratings + flags captured in the
 * Discover open-document view.
 *
 *  - relevance / applicability : 1–5 star feedback on how useful the tool's
 *    recommendation was (feedback on the TOOL, not the asset's own quality).
 *  - flagged + reason/note      : user flags an asset as out-of-date or
 *    inaccurate for a curator to review.
 *
 * One row per (asset, user); re-submitting upserts. See migrate.ts for the
 * app.asset_feedback DDL.
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';

export type AssetFeedback = {
  relevance: number | null;
  applicability: number | null;
  flagged: boolean;
  flagReason: string | null;
  flagNote: string | null;
};

const EMPTY: AssetFeedback = {
  relevance: null,
  applicability: null,
  flagged: false,
  flagReason: null,
  flagNote: null,
};

function rowToFeedback(r: Record<string, unknown> | undefined): AssetFeedback {
  if (!r) return { ...EMPTY };
  return {
    relevance: r.relevance == null ? null : Number(r.relevance),
    applicability: r.applicability == null ? null : Number(r.applicability),
    flagged: r.flagged === true,
    flagReason: (r.flag_reason as string) ?? null,
    flagNote: (r.flag_note as string) ?? null,
  };
}

/** The current user's feedback for one asset (empty if none yet). */
export async function getAssetFeedback(
  db: AppDb,
  assetId: string,
  userEmail: string,
): Promise<AssetFeedback> {
  const res = await db.execute(sql`
    SELECT relevance, applicability, flagged, flag_reason, flag_note
    FROM app.asset_feedback
    WHERE asset_id = ${assetId} AND user_email = ${userEmail}
    LIMIT 1
  `);
  return rowToFeedback((res.rows as Record<string, unknown>[])[0]);
}

/** Upsert the 1–5 relevance/applicability ratings (tool-quality feedback). */
export async function saveAssetRating(
  db: AppDb,
  args: { assetId: string; userEmail: string; relevance?: number | null; applicability?: number | null },
): Promise<AssetFeedback> {
  const clamp = (n: number | null | undefined) =>
    n == null ? null : Math.max(1, Math.min(5, Math.round(n)));
  const rel = clamp(args.relevance);
  const app_ = clamp(args.applicability);
  await db.execute(sql`
    INSERT INTO app.asset_feedback (asset_id, user_email, relevance, applicability, updated_at)
    VALUES (${args.assetId}, ${args.userEmail}, ${rel}, ${app_}, now())
    ON CONFLICT (asset_id, user_email) DO UPDATE SET
      relevance     = COALESCE(EXCLUDED.relevance, app.asset_feedback.relevance),
      applicability = COALESCE(EXCLUDED.applicability, app.asset_feedback.applicability),
      updated_at    = now()
  `);
  return getAssetFeedback(db, args.assetId, args.userEmail);
}

/** Upsert a flag (or clear it) on an asset the user thinks is stale/inaccurate. */
export async function saveAssetFlag(
  db: AppDb,
  args: { assetId: string; userEmail: string; flagged: boolean; reason?: string | null; note?: string | null },
): Promise<AssetFeedback> {
  await db.execute(sql`
    INSERT INTO app.asset_feedback (asset_id, user_email, flagged, flag_reason, flag_note, updated_at)
    VALUES (${args.assetId}, ${args.userEmail}, ${args.flagged}, ${args.reason ?? null}, ${args.note ?? null}, now())
    ON CONFLICT (asset_id, user_email) DO UPDATE SET
      flagged     = EXCLUDED.flagged,
      flag_reason = EXCLUDED.flag_reason,
      flag_note   = EXCLUDED.flag_note,
      updated_at  = now()
  `);
  return getAssetFeedback(db, args.assetId, args.userEmail);
}
