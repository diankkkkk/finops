import type { Request, Response, NextFunction } from 'express';
import { getCurrentUserEmail } from './user.js';

/**
 * Platform-admin gate for the Configure mode. For the demo the admin is a
 * generic persona, so an EMPTY allowlist means "every signed-in user is an
 * admin". Populate `scopeAdminEmails` in app.json (or swap this for a
 * Databricks group-membership check) to lock it down later — the one chokepoint
 * is here, so nothing else needs rewiring.
 */
export function makeIsScopeAdmin(adminEmails: string[] | undefined): (req: Request) => boolean {
  const allow = new Set((adminEmails ?? []).map((e) => e.toLowerCase()));
  return (req: Request): boolean => {
    if (allow.size === 0) return true; // demo: admin is a generic persona
    return allow.has((getCurrentUserEmail(req) || '').toLowerCase());
  };
}

/** Express middleware: 403 unless the caller passes the admin gate. */
export function requireAdmin(isAdmin: (req: Request) => boolean) {
  return (req: Request, res: Response, next: NextFunction): void => {
    if (isAdmin(req)) { next(); return; }
    res.status(403).json({ error: 'Admin access required.' });
  };
}
