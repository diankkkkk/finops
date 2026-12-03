import { useCallback } from 'react';
import { useNavigate } from 'react-router';
import { useAdvisor } from '../contexts/AdvisorContext';
import { resolveNavTarget } from '../roles';

/** Role-aware navigation for cross-page links.
 *
 *  Screens are shared across personas but each role sees a filtered left nav
 *  (see roles.ts). A hard-coded cross-link such as Home's "Review trust details"
 *  (→ /trust-estate) would, for a persona whose nav omits that screen, be caught
 *  by the RouteGuard in App.tsx and bounced to a blank Home — a jarring dead-end
 *  mid-demo. `roleNav` resolves the target against the active role first: allowed
 *  targets pass through unchanged; disallowed ones redirect to the role's primary
 *  detail screen (ROLE_FALLBACK_PATH) so the click always lands somewhere useful.
 *
 *  Use this for cross-screen links. Same-screen navigation (breadcrumbs, the
 *  Reports gallery → its own detail) can keep raw useNavigate. */
export function useRoleNav(): (target: string) => void {
  const navigate = useNavigate();
  const { advisor } = useAdvisor();
  return useCallback(
    (target: string) => {
      void navigate(resolveNavTarget(advisor.role, target));
    },
    [navigate, advisor.role]
  );
}
