/**
 * Discover · People & Experts — the feature's own API client (additive).
 * Talks only to the new /api/discover/* routes; never touches Content's queries.
 */
import { okOrThrow } from '@/lib/api';

export type PersonItem = {
  id: string;
  name: string;
  title: string;
  office: string;
  region: string;
  practices: string[];
  industries: string[];
  skills: string[];
  connection: { type: string; engagement?: string | null; viaName?: string | null };
  metrics: { authored: number; reused: number; engagements: number; assetsUsed: number; lastActive: string };
  why: { topics: string[]; workedWith: string | null; citedAssetIds: string[] };
  topAssets: Array<{ id: string; title: string; reuse: number }>;
  availability: string;
  actions: { message: boolean; intro: boolean };
};
export type Facets = Record<string, Record<string, number>>;
export type PeopleResult = { total: number; items: PersonItem[]; facets: Facets };
export type Recommended = { region: string; industries: string[]; practices: string[] };

export type QueryParams = {
  region: string[];
  industry: string[];
  practice: string[];
  connection: string[];
  q: string;
  sort: string;
  scope?: 'network' | 'firm';
  limit?: number;
};

function qs(p: QueryParams): string {
  const s = new URLSearchParams();
  p.region.forEach((v) => s.append('region', v));
  p.industry.forEach((v) => s.append('industry', v));
  p.practice.forEach((v) => s.append('practice', v));
  p.connection.forEach((v) => s.append('connection', v));
  if (p.q) s.set('q', p.q);
  if (p.sort) s.set('sort', p.sort);
  if (p.scope) s.set('scope', p.scope);
  s.set('limit', String(p.limit ?? 60));
  return s.toString();
}

export async function fetchRecommended(): Promise<Recommended> {
  return (await okOrThrow(await fetch('/api/discover/recommended'), 'recommended')).json();
}
export async function fetchExpertsView(p: QueryParams): Promise<PeopleResult> {
  return (await okOrThrow(await fetch(`/api/discover/experts?${qs(p)}`), 'experts')).json();
}
export async function fetchPeopleView(p: QueryParams): Promise<PeopleResult> {
  return (await okOrThrow(await fetch(`/api/discover/people?${qs(p)}`), 'people')).json();
}
export async function sendMessage(id: string): Promise<void> {
  await okOrThrow(await fetch(`/api/discover/people/${id}/message`, { method: 'POST' }), 'message');
}
export async function requestIntro(id: string): Promise<void> {
  await okOrThrow(await fetch(`/api/discover/people/${id}/intro-request`, { method: 'POST' }), 'intro');
}
