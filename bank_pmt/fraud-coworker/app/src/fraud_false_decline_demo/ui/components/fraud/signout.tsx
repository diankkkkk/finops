import { useQueryClient } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useEffect, useRef, useState } from "react";

import { RESET_LABEL, RESET_NOTE, ResetDialog, ResetProgress, ResetWatcher } from "@/components/fraud/reset";
import { CopyJoinLinkItem, JOIN_LABEL, JOIN_RUN_REQUEST, JoinRunPanel, runFromSearch, StartRunItem, useRunsLookupErrored, useRunsOn } from "@/components/fraud/runs";
import { BudgetAdminPanel } from "@/components/fraud/budget-admin";
import { useBudget } from "@/components/fraud/spend";
import { REFRESH_NOTE, RefreshSignInButton } from "@/components/shell";
import { useAssets } from "@/lib/api";

// Refresh my sign-in (the stale-scope banner, the refresh action, the sign-out path and the scope test) is the kit's
// domain-free feature (kit issue #88): StaleScopesBanner, RefreshSignInButton, refreshSignIn and isStaleScopes come
// from the shell seam. This file keeps the fraud identity menu: refresh my sign-in, then Budgets and Reset for approvers.

/** Reset the demo is the global reset, for runs known OFF only. It reads the setting (/api/me runs_on), never the run lookup,
 * so an errored lookup cannot bring it back with runs on (review finding 4). Unknown shows nothing. */
export function resetShows(approver: boolean, runsOn: boolean | undefined): boolean {
  return approver && runsOn === false;
}

/** Start my run: approvers, with runs on. With runs on and the lookup errored it stays, disabled with its reason (StartRunItem),
 * so an errored lookup never hides an action that is valid. */
export function startShows(approver: boolean, runsOn: boolean | undefined): boolean {
  return approver && runsOn === true;
}

/** The identity chip as a menu button: refresh my sign-in, and for approvers Reset the demo (DEMO-OPS 2026-10-24). */
export function IdentityMenu({ children, canReset: approver = false }: { children: ReactNode; canReset?: boolean }) {
  // Per-presenter runs on (docs/PER-PRESENTER-RUNS-PLAN.md): approvers get Start my run, and the global Reset leaves.
  // The reset waits for the setting, so an approver with runs on never sends the reset's status call at load (CERTIFY 1,
  // 2026-11-06). The setting is /api/me's; the run lookup only decides what the approver's own run shows.
  const runsOn = useRunsOn();
  const runsErrored = useRunsLookupErrored();
  const canReset = resetShows(approver, runsOn);
  const [open, setOpen] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [budgetsOpen, setBudgetsOpen] = useState(false);
  const [joinOpen, setJoinOpen] = useState(false);
  const [assetsOpen, setAssetsOpen] = useState(false);
  // The Databricks pages the demo runs on (live only; empty on mock data). The same cached map the source chips read.
  const { data: served } = useAssets();
  const assetLinks = served?.data.links ?? [];
  const fromLink = runFromSearch(window.location.search) ?? "";
  useEffect(() => { if (runsOn && fromLink) setJoinOpen(true); }, [runsOn, fromLink]);
  // A screen's Join a run (the live-record steer) opens this dialog, the same one as the menu's item.
  useEffect(() => {
    const open = () => setJoinOpen(true);
    window.addEventListener(JOIN_RUN_REQUEST, open);
    return () => window.removeEventListener(JOIN_RUN_REQUEST, open);
  }, []);
  const budget = useBudget();
  const queryClient = useQueryClient();
  const ref = useRef<HTMLSpanElement>(null);
  // Opening the menu after a failed run lookup asks for it again.
  useEffect(() => {
    if (open && runsErrored) void queryClient.invalidateQueries({ queryKey: ["/api/runs/mine"] });
  }, [open, runsErrored, queryClient]);

  useEffect(() => {
    if (!open) return;
    const onDown = (e: MouseEvent) => {
      if (ref.current && !ref.current.contains(e.target as Node)) setOpen(false);
    };
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <>
      <span className="ffd-idmenu" ref={ref}>
        <button type="button" className="ffd-idmenu-btn" aria-haspopup="menu" aria-expanded={open}
                aria-label="Account" onClick={() => setOpen((o) => !o)}>
          {children}
        </button>
        {open ? (
          <span className="ffd-idmenu-pop" role="menu">
            <RefreshSignInButton queryClient={queryClient} className="ffd-idmenu-item" role="menuitem" />
            <span className="ffd-idmenu-note">{REFRESH_NOTE}</span>
            {budget?.is_approver ? (
              <button type="button" role="menuitem" className="ffd-idmenu-item"
                      onClick={() => { setOpen(false); setBudgetsOpen(true); }}>
                Budgets (admin)
              </button>
            ) : null}
            {startShows(approver, runsOn) ? <StartRunItem onDone={() => setOpen(false)} /> : null}
            {runsOn ? (
              <>
                <button type="button" role="menuitem" className="ffd-idmenu-item"
                        onClick={() => { setOpen(false); setJoinOpen(true); }}>{JOIN_LABEL}</button>
                <CopyJoinLinkItem />
              </>
            ) : null}
            {assetLinks.length > 0 ? (
              <>
                <button type="button" role="menuitem" className="ffd-idmenu-item" aria-expanded={assetsOpen}
                        onClick={() => setAssetsOpen((o) => !o)}>
                  Databricks assets
                </button>
                {assetsOpen ? (
                  <span className="ffd-idmenu-list">
                    {assetLinks.map((link) => (
                      <a key={link.url} href={link.url} target="_blank" rel="noopener noreferrer" role="menuitem"
                         className="ffd-idmenu-item" onClick={() => setOpen(false)}>
                        {link.label}
                      </a>
                    ))}
                  </span>
                ) : null}
              </>
            ) : null}
            {canReset ? (
              <>
                <button type="button" role="menuitem" className="ffd-idmenu-item"
                        onClick={() => { setOpen(false); setConfirming(true); }}>
                  {RESET_LABEL}
                </button>
                <span className="ffd-idmenu-note">{RESET_NOTE}</span>
                <ResetProgress />
              </>
            ) : null}
          </span>
        ) : null}
      </span>
      <BudgetAdminPanel open={budgetsOpen} onClose={() => setBudgetsOpen(false)} />
      <JoinRunPanel open={joinOpen} onClose={() => setJoinOpen(false)} initial={fromLink} />
      {canReset ? (
        <>
          <ResetWatcher />
          <ResetDialog open={confirming} onClose={() => setConfirming(false)} onStarted={() => setOpen(true)} />
        </>
      ) : null}
    </>
  );
}
