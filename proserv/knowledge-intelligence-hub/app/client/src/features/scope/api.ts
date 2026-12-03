/**
 * Client API for the derived Discover scopes (flag scope_logic_v2).
 * Mirrors app/server/routes/scope.ts. Non-admin responses carry no numeric
 * edge/score — only a `strength` word on each why entry.
 */
import { okOrThrow } from '@/lib/api';

export type ScopeName = 'narrow' | 'recommended' | 'broaden';
export type Dim = 'region' | 'industry' | 'practice';

export interface WhyEntry {
  value: string;
  kind?: 'graph' | 'companion' | 'pinned';
  pinned?: boolean;
  strength: 'very close' | 'close' | 'related';
}
export interface ScopeView {
  regions: string[];
  industries: string[];
  practices: string[];
  subIndustries: string[];
  available: boolean;
  count: number;
  why: { regions?: WhyEntry[]; industries?: WhyEntry[]; practices?: WhyEntry[]; subIndustries?: string };
}
export interface ScopesResponse {
  anchor: { region: string; practice: string; industry: string; subIndustries: string[] };
  defaultScope: ScopeName;
  customized: boolean;
  warnings: string[];
  scopes: Record<ScopeName, ScopeView>;
}

export interface OverridesPayload {
  pins?: Partial<Record<'regions' | 'industries' | 'practices', string[]>>;
  hides?: Partial<Record<'regions' | 'industries' | 'practices', string[]>>;
  excludedEngagements?: string[];
  defaultScope?: ScopeName | null;
}

export async function fetchScopes(): Promise<ScopesResponse> {
  const res = await okOrThrow(await fetch('/api/discover/scopes'), '/api/discover/scopes');
  return res.json();
}

export async function fetchOverrides(): Promise<OverridesPayload> {
  const res = await okOrThrow(await fetch('/api/discover/scopes/overrides'), 'GET overrides');
  return res.json();
}

/** Save overrides; the server returns the freshly derived scopes. */
export async function saveOverrides(ov: OverridesPayload): Promise<ScopesResponse> {
  const res = await okOrThrow(
    await fetch('/api/discover/scopes/overrides', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(ov),
    }),
    'PUT overrides',
  );
  return res.json();
}

export async function resetOverrides(): Promise<ScopesResponse> {
  const res = await okOrThrow(await fetch('/api/discover/scopes/overrides', { method: 'DELETE' }), 'DELETE overrides');
  return res.json();
}

export async function savePrimary(p: {
  primaryRegion?: string | null; primaryPractice?: string | null; primaryIndustry?: string | null;
  locks?: Partial<Record<Dim, boolean>>;
}): Promise<ScopesResponse> {
  const res = await okOrThrow(
    await fetch('/api/profile/primary', {
      method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(p),
    }),
    'PUT primary',
  );
  return res.json();
}

export async function logFeedback(f: { dimension: Dim; value: string; anchorValue?: string; action: 'pin' | 'unpin' | 'hide' | 'unhide' | 'not_relevant' }): Promise<void> {
  try {
    await fetch('/api/discover/scopes/feedback', {
      method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(f),
    });
  } catch { /* best-effort implicit signal */ }
}

// ── Admin Configure (admin-only; server enforces the gate) ─────────────────
export type EdgeTriple = [string, string, number];
export interface ScopeConfigShape {
  weights?: { graph: number; signal: number };
  threshold?: { region: number; industry: number; practice: number };
  caps?: {
    recommended?: { extraRegions: number; extraIndustries: number; extraPractices: number; companionPractices: number };
    broaden?: { extraRegions: number; extraIndustries: number; extraPractices: number };
  };
  companion?: { practice: number };
  statusWeight?: { active: number; recent: number; past: number };
  profileBonus?: number;
  narrowSubCap?: number;
  maxPins?: number;
  relaxSteps?: number[];
}
export interface ScopeVersion {
  version: number; status: string;
  config: ScopeConfigShape; edges: Partial<Record<Dim, EdgeTriple[]>>;
  createdBy: string | null; createdAt: string; publishedAt: string | null; note: string | null;
}
export interface PreviewImpact {
  usersAffected: number; sampleSize: number;
  personas: Array<{
    name?: string; changed: boolean;
    before: { recommended: ScopeView; broaden: ScopeView } | Record<string, { regions: string[]; industries: string[]; practices: string[] }>;
    after: { recommended: ScopeView; broaden: ScopeView } | Record<string, { regions: string[]; industries: string[]; practices: string[] }>;
  }>;
}

const getJSON = async (url: string) => (await okOrThrow(await fetch(url), url)).json();
const sendJSON = async (url: string, method: string, body?: unknown) =>
  (await okOrThrow(await fetch(url, { method, headers: { 'Content-Type': 'application/json' }, body: body == null ? undefined : JSON.stringify(body) }), `${method} ${url}`)).json();

export const fetchScopeConfig = (): Promise<{ published: ScopeVersion | null; draft: ScopeVersion | null }> => getJSON('/api/admin/scope-config');
export const saveScopeDraft = (d: { config: ScopeConfigShape; edges: Partial<Record<Dim, EdgeTriple[]>>; note?: string | null }): Promise<ScopeVersion> => sendJSON('/api/admin/scope-config/draft', 'PUT', d);
export const discardScopeDraft = (): Promise<{ ok: boolean }> => sendJSON('/api/admin/scope-config/draft', 'DELETE');
export const previewScopeImpact = (d: { config: ScopeConfigShape; edges: Partial<Record<Dim, EdgeTriple[]>> }): Promise<PreviewImpact> => sendJSON('/api/admin/scope-config/preview', 'POST', d);
export const publishScopeConfig = (note: string): Promise<ScopeVersion> => sendJSON('/api/admin/scope-config/publish', 'POST', { note });
export const rollbackScopeConfig = (version: number): Promise<ScopeVersion> => sendJSON('/api/admin/scope-config/rollback', 'POST', { version });
export const fetchScopeVersions = (): Promise<ScopeVersion[]> => getJSON('/api/admin/scope-config/versions');
export const fetchScopeAudit = (): Promise<Array<{ id: number; actor: string | null; action: string; version: number | null; createdAt: string }>> => getJSON('/api/admin/scope-config/audit');
export const fetchScopeSuggestions = (): Promise<Array<{ id: number; dimension: string; nodeA: string; nodeB: string; currentWeight: number; proposedWeight: number; supportUsers: number }>> => getJSON('/api/admin/scope-config/suggestions');
export const decideScopeSuggestion = (id: number, decision: 'accept' | 'reject'): Promise<{ ok: boolean }> => sendJSON(`/api/admin/scope-config/suggestions/${id}/${decision}`, 'POST');
