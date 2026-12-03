/**
 * Scope logic v2 — persistence + the per-user input builder.
 *
 * The pure engine lives in lib/scope/scopeLogic.ts. This module:
 *   1. stores/reads a user's overrides (pins/hides/excluded/default scope),
 *      confirmed primary + locks, and append-only feedback;
 *   2. maps the Salesforce profile/engagements (whose vocab differs — e.g.
 *      geography 'EMEA', practice 'Strategy', status active|past, no
 *      sub-industry) into the engine's taxonomy node names;
 *   3. runs buildScopes and shapes the API response (non-admins never see the
 *      numeric edge/score — only a `strength` word).
 */
import { sql } from 'drizzle-orm';
import type { AppDb } from '../index.js';
import { getSfProfile, getSfEngagements } from './govern.js';
import { getPublishedConfig } from './scopeConfig.js';
import {
  buildScopes, REGIONS, INDUSTRIES, PRACTICES, R,
  type Profile, type OverridesInput, type Dim, type ScopeName, type Candidate, type Scope,
} from '../../lib/scope/scopeLogic.js';

// ---- SF vocab → engine node names ----------------------------------------
export function toRegion(v: string | null | undefined): string | undefined {
  if (!v) return undefined;
  if (REGIONS.includes(v)) return v;
  const s = v.toLowerCase();
  if (s.includes('eema') || s.includes('eastern europe') || s.includes('middle east')) return R.EEMA;
  if (s === 'emea' || s.includes('europe')) return 'Europe';
  if (s.includes('latin') || s === 'latam') return 'Latin America';
  if (s.includes('greater china') || s === 'china') return 'Greater China';
  if (s.includes('north america') || s === 'na' || s.includes('americas')) return 'North America';
  if (s.includes('apac') || s.includes('asia') || s.includes('pacific')) return 'APAC';
  return undefined;
}
export function toPractice(v: string | null | undefined): string | undefined {
  if (!v) return undefined;
  if (PRACTICES.includes(v)) return v;
  const s = v.toLowerCase();
  if (s.includes('m&a') || s.includes('corporate finance') || s.includes('deal')) return 'M&A / Corporate Finance';
  if (s.includes('strategy')) return 'Corporate Strategy';
  if (s.includes('operation')) return 'Operations';
  if (s.includes('tech') || s.includes('digital')) return 'Technology / Digital';
  if (s.includes('organization') || s.includes('people') || s.includes('talent') || s.includes('hr')) return 'Organization / People';
  if (s.includes('marketing') || s.includes('sales') || s.includes('commercial')) return 'Marketing & Sales / Commercial';
  if (s.includes('risk') || s.includes('compliance')) return 'Risk & Compliance';
  if (s.includes('sustainab') || s.includes('esg')) return 'Sustainability / ESG';
  if (s.includes('public') || s.includes('government')) return 'Public Sector / Government';
  return undefined;
}
export function toIndustry(v: string | null | undefined): string | undefined {
  if (!v) return undefined;
  if (INDUSTRIES.includes(v)) return v;
  const s = v.toLowerCase();
  return INDUSTRIES.find((i) => i.toLowerCase() === s)
    ?? INDUSTRIES.find((i) => s.includes(i.toLowerCase().split(' ')[0]) && i.toLowerCase().split(' ')[0].length > 3);
}

// ---- Stored overrides / profile / feedback --------------------------------
type StrArr = string[];
export interface StoredOverrides {
  pins: { regions?: StrArr; industries?: StrArr; practices?: StrArr };
  hides: { regions?: StrArr; industries?: StrArr; practices?: StrArr };
  excludedEngagements: StrArr;
  defaultScope: ScopeName | null;
  hasAny: boolean;
}
export async function getStoredOverrides(db: AppDb, email: string): Promise<StoredOverrides> {
  const res = await db.execute(sql`
    SELECT pins_json, hides_json, excluded_engagements, default_scope
    FROM app.user_scope_overrides WHERE user_email = ${email} LIMIT 1
  `);
  const r = res.rows[0] as Record<string, unknown> | undefined;
  const pins = (r?.pins_json as StoredOverrides['pins']) ?? {};
  const hides = (r?.hides_json as StoredOverrides['hides']) ?? {};
  const excluded = (r?.excluded_engagements as StrArr) ?? [];
  const defaultScope = (r?.default_scope as ScopeName) ?? null;
  const hasAny = !!(
    (pins.regions?.length || pins.industries?.length || pins.practices?.length)
    || (hides.regions?.length || hides.industries?.length || hides.practices?.length)
    || excluded.length || defaultScope
  );
  return { pins, hides, excludedEngagements: excluded, defaultScope, hasAny };
}
export async function saveOverrides(db: AppDb, email: string, ov: Partial<StoredOverrides>): Promise<void> {
  await db.execute(sql`
    INSERT INTO app.user_scope_overrides (user_email, pins_json, hides_json, excluded_engagements, default_scope, updated_at)
    VALUES (${email}, ${JSON.stringify(ov.pins ?? {})}::jsonb, ${JSON.stringify(ov.hides ?? {})}::jsonb,
            ${JSON.stringify(ov.excludedEngagements ?? [])}::jsonb, ${ov.defaultScope ?? null}, now())
    ON CONFLICT (user_email) DO UPDATE SET
      pins_json = EXCLUDED.pins_json, hides_json = EXCLUDED.hides_json,
      excluded_engagements = EXCLUDED.excluded_engagements, default_scope = EXCLUDED.default_scope, updated_at = now()
  `);
}
export async function deleteOverrides(db: AppDb, email: string): Promise<void> {
  await db.execute(sql`DELETE FROM app.user_scope_overrides WHERE user_email = ${email}`);
}

export interface StoredScopeProfile {
  primaryRegion: string | null; primaryPractice: string | null; primaryIndustry: string | null;
  locks: Partial<Record<Dim, boolean>>;
}
export async function getStoredProfile(db: AppDb, email: string): Promise<StoredScopeProfile | null> {
  const res = await db.execute(sql`
    SELECT primary_region, primary_practice, primary_industry, locks_json
    FROM app.user_scope_profile WHERE user_email = ${email} LIMIT 1
  `);
  const r = res.rows[0] as Record<string, unknown> | undefined;
  if (!r) return null;
  return {
    primaryRegion: (r.primary_region as string) ?? null,
    primaryPractice: (r.primary_practice as string) ?? null,
    primaryIndustry: (r.primary_industry as string) ?? null,
    locks: (r.locks_json as Partial<Record<Dim, boolean>>) ?? {},
  };
}
export async function saveProfilePrimary(db: AppDb, email: string, p: StoredScopeProfile): Promise<void> {
  await db.execute(sql`
    INSERT INTO app.user_scope_profile (user_email, primary_region, primary_practice, primary_industry, locks_json, updated_at)
    VALUES (${email}, ${p.primaryRegion}, ${p.primaryPractice}, ${p.primaryIndustry}, ${JSON.stringify(p.locks ?? {})}::jsonb, now())
    ON CONFLICT (user_email) DO UPDATE SET
      primary_region = EXCLUDED.primary_region, primary_practice = EXCLUDED.primary_practice,
      primary_industry = EXCLUDED.primary_industry, locks_json = EXCLUDED.locks_json, updated_at = now()
  `);
}

export async function logScopeFeedback(
  db: AppDb, email: string,
  f: { dimension: string; value: string; anchorValue?: string | null; action: string },
): Promise<void> {
  await db.execute(sql`
    INSERT INTO app.scope_feedback (user_email, dimension, value, anchor_value, action)
    VALUES (${email}, ${f.dimension}, ${f.value}, ${f.anchorValue ?? null}, ${f.action})
  `);
}

// ---- Build the engine Profile from the user's real data -------------------
export async function buildEngineProfile(db: AppDb, email: string): Promise<Profile> {
  const [sf, engs, stored, prof] = await Promise.all([
    getSfProfile(db, email), getSfEngagements(db, email),
    getStoredOverrides(db, email), getStoredProfile(db, email),
  ]);

  const primary = {
    region: prof?.primaryRegion ?? toRegion(sf?.geography),
    practice: prof?.primaryPractice ?? toPractice(sf?.practice),
    // SF profile carries no industry — a confirmed value wins, else engagements drive the anchor.
    industry: prof?.primaryIndustry ?? undefined,
  };

  const engagements = engs.map((e) => ({
    id: e.engagementId,
    name: e.name,
    status: e.status === 'active' ? 'active' : 'past', // SF has no 'recent'; derive later from close_date
    region: toRegion(e.geography),
    practice: toPractice(e.practice),
    industry: toIndustry(e.industry),
  })).filter((e) => e.region || e.practice || e.industry);

  const overrides: OverridesInput = {
    pins: stored.pins, hides: stored.hides,
    excludedEngagements: stored.excludedEngagements,
    defaultScope: stored.defaultScope ?? undefined,
  };

  return { primary, engagements, locks: prof?.locks ?? {}, overrides };
}

// ---- Shape the API response (non-admin strips edge/score) -----------------
function strengthWord(edge: number): 'very close' | 'close' | 'related' {
  if (edge >= 0.80) return 'very close';
  if (edge >= 0.55) return 'close';
  return 'related';
}
interface PublicWhyEntry { value: string; kind?: string; pinned?: boolean; strength: string; edge?: number; signal?: number; score?: number }
function shapeWhy(why: Record<string, unknown> | undefined, isAdmin: boolean) {
  const out: Record<string, PublicWhyEntry[] | string> = {};
  if (!why) return out;
  for (const [dim, v] of Object.entries(why)) {
    if (Array.isArray(v)) {
      out[dim] = (v as Candidate[]).map((c) => {
        const base: PublicWhyEntry = { value: c.value, kind: c.kind, pinned: c.pinned, strength: strengthWord(c.edge ?? 0) };
        return isAdmin ? { ...base, edge: c.edge, signal: c.signal, score: c.score } : base;
      });
    } else {
      out[dim] = v as string;
    }
  }
  return out;
}
function shapeScope(s: Scope, isAdmin: boolean) {
  return {
    regions: s.regions, industries: s.industries, practices: s.practices, subIndustries: s.subIndustries,
    available: s.available, count: s.count ?? 0, why: shapeWhy(s.why, isAdmin),
  };
}

export async function deriveUserScopes(db: AppDb, email: string, isAdmin = false) {
  const profile = await buildEngineProfile(db, email);
  const stored = await getStoredOverrides(db, email);
  // Use the admin-published config/graphs when present; else the baked defaults.
  const pub = await getPublishedConfig(db);
  const out = buildScopes(profile, pub?.config, pub?.graphs);
  return {
    anchor: out.anchor,
    defaultScope: stored.defaultScope ?? 'recommended',
    customized: stored.hasAny,
    warnings: out.warnings,
    scopes: {
      narrow: shapeScope(out.scopes.narrow, isAdmin),
      recommended: shapeScope(out.scopes.recommended, isAdmin),
      broaden: shapeScope(out.scopes.broaden, isAdmin),
    },
  };
}
