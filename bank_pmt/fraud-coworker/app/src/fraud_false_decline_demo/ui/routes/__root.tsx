import { QueryClient, useQueryClient } from "@tanstack/react-query";
import { createRootRouteWithContext, Outlet, useNavigate, useRouterState } from "@tanstack/react-router";

import { useEffect } from "react";

import { useMe } from "@/lib/api";
import { FraudDock } from "@/components/fraud/dock";
import { deskOf, isAuditor } from "@/components/fraud/auditor";
import { isApprover } from "@/components/fraud/reset";
import { InlineSlot, PresenceChip } from "@/components/fraud/parts";
import { useFirstDataWaiting, useShellBusy, useStagedStatus } from "@/components/fraud/staged";
import { RevealProvider, RevealToggle } from "@/components/fraud/reveal";
import { IdentityMenu } from "@/components/fraud/signout";
import { RunChip } from "@/components/fraud/runs";
import { AppShell, PageBar, StagedStatus, StaleScopesBanner } from "@/components/shell";
import { DatabricksMark } from "@databricks/fins-coworker-ui/components";
import type { ShellNavItem } from "@/components/shell";
import { wakeOnArrival } from "@/lib/shell-api";
import selector from "@/lib/selector";

export const Route = createRootRouteWithContext<{
  queryClient: QueryClient;
}>()({
  component: Shell,
});

const NAV = [
  { to: "/", label: "Feed" },
  { to: "/comparison", label: "Comparison" },
  { to: "/proposals", label: "Proposals" },
] as const;

/** "mock data" only when the backend says so; live mode shows no chip (no hard-coded mode claim). While /api/me answers,
 *  a skeleton holds the chip's place, so the nav does not move when the answer lands. */
function useDataModeChip() {
  const { data, isPending } = useMe(selector());
  if (isPending) return <InlineSlot width={72} label="Checking the data mode" />;
  return data?.data_mode === "mock" ? (
    <span className="ffd-mode dc-mono" title="Recorded fixtures, not the live workspace">
      mock data
    </span>
  ) : null;
}

/** The identity slot. */
function Who() {
  const { data, isPending, isError } = useMe(selector());
  // The slot is reserved at the chip's size, so the name lands without moving the nav. A skeleton only while the first
  // answer is pending; an errored read says so in one line (review finding 5), never a skeleton that stays.
  return (
    <span className="ffd-who">
      {data ? (
        <IdentityMenu canReset={isApprover(data)}>
          <PresenceChip name={data.email} runAs={deskOf(data)} present={{ fleet: true, you: true, auditor: isAuditor(data) }} />
        </IdentityMenu>
      ) : isError ? (
        <span className="ffd-quiet">Identity unavailable</span>
      ) : isPending ? (
        <InlineSlot width={168} label="Loading your identity" />
      ) : null}
    </span>
  );
}

/** Every screen renders inside the kit's coworker shell, with the agent in the dock (gate 3 CS-2). */
function Shell() {
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const path = useRouterState({ select: (s) => s.location.pathname });
  const chip = useDataModeChip();
  // Wake on arrival: before the page's queries queue behind the cold warehouse and project (once per page load).
  useEffect(() => { wakeOnArrival(); }, []);
  const first = useFirstDataWaiting(); // computed once: the page bar and the cold-start status both read it
  const staged = useStagedStatus(first);
  const busy = useShellBusy(first.waiting);
  const nav: ShellNavItem[] = NAV.map((n) => ({
    label: n.label,
    href: n.to,
    active: n.to === "/" ? path === "/" : path.startsWith(n.to),
    onClick: ((e?: { preventDefault?: () => void }) => {
      e?.preventDefault?.();
      navigate({ to: n.to });
    }) as () => void,
  }));
  return (
    <RevealProvider>
      {/* The shell is inside the kit's .dc-root scope, so every loading element here takes the theme tokens and the type. */}
      <div className="dc-root ffd-shell">
        <PageBar active={busy} progress={staged.progress} />
        <StaleScopesBanner queryClient={queryClient} className="ffd-stale" buttonClassName="ffd-stale-btn" />
        <AppShell
          brand="False-decline desk"
          brandMark={<DatabricksMark size={22} />}
          chip={chip}
          nav={nav}
          controls={
            <>
              {/* A zero-width slot in the top bar: the status overflows leftward, so no top-bar item moves. */}
              <span className="ffd-staged-slot">
                <StagedStatus stages={staged.stages} visible={staged.visible} onRetry={staged.retry} />
              </span>
              <RevealToggle />
              <RunChip />
            </>
          }
          identity={<Who />}
          dock={<FraudDock />}
        >
          <Outlet />
        </AppShell>
      </div>
    </RevealProvider>
  );
}
