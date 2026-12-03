/**
 * Right-side drawer for one finding. Three tabs:
 *   - Finding     — summary, handoff divergence, root-cause bullets, evidence
 *   - Remediation — the 3 ranked paths + (after commit) tasks/escalation/briefing
 *   - Activity    — merged timeline of decisions, escalations, task creations
 *
 * Auto-refreshes on dataMutated so the agent's commit_remediation writes land
 * live while the drawer is open.
 */
import { useEffect, useState } from 'react';
import { Activity } from 'lucide-react';
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetHeader,
  SheetTitle,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@databricks/appkit-ui/react';
import { fetchFinding } from '@/lib/findings';
import { dataMutated } from '@/lib/events';
import { SeverityBadge, FindingStatusBadge } from '@/shared/badges';
import type { FindingDetail } from '@/shared/types';

import { FindingTab } from './tabs/FindingTab';
import { RemediationTab } from './tabs/RemediationTab';
import { ActivityTab } from './tabs/ActivityTab';
import { titleCase } from '@/lib/titleCase';

type Props = {
  id: string | null;
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export function FindingDrawer({ id, open, onOpenChange }: Props) {
  const [detail, setDetail] = useState<FindingDetail | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!id) {
      setDetail(null);
      return;
    }
    setLoading(true);
    setError(null);
    fetchFinding(id)
      .then(setDetail)
      .catch((e) => setError((e as Error).message))
      .finally(() => setLoading(false));
    const unsub = dataMutated.subscribe(() => {
      if (id) void fetchFinding(id).then(setDetail).catch(() => {});
    });
    return unsub;
  }, [id]);

  const activityCount =
    (detail?.decisionLog.length ?? 0) +
    (detail?.escalations.length ?? 0) +
    (detail?.tasks.length ?? 0);

  return (
    // Non-modal so the chat dock (opened by the Remediation actions) sits on
    // top and stays clickable; clicks inside the dock don't close the drawer.
    <Sheet open={open} onOpenChange={onOpenChange} modal={false}>
      <SheetContent
        onInteractOutside={(e) => {
          if ((e.target as Element | null)?.closest?.('[data-chat-dock]')) e.preventDefault();
        }}
        side="right"
        className="!w-full sm:!w-[60vw] sm:!max-w-[60vw] lg:!w-[680px] lg:!max-w-[680px] p-0 flex flex-col"
      >
        {!detail && loading && (
          <div className="p-8 text-muted-foreground">Loading…</div>
        )}
        {error && (
          <div className="p-8 space-y-3">
            <SheetTitle className="text-lg">Couldn&apos;t load this finding</SheetTitle>
            <div className="text-sm text-destructive">{error}</div>
            <button
              onClick={() => {
                if (!id) return;
                setError(null);
                setLoading(true);
                fetchFinding(id)
                  .then(setDetail)
                  .catch((e) => setError((e as Error).message))
                  .finally(() => setLoading(false));
              }}
              className="px-3 py-1.5 rounded-lg border border-border text-xs font-medium hover:border-foreground/40"
            >
              Retry
            </button>
          </div>
        )}
        {detail && (
          <>
            <SheetHeader className="px-8 pt-8 pb-4 border-b border-border">
              <div className="flex items-center gap-3 flex-wrap">
                <SeverityBadge severity={detail.severity} />
                <FindingStatusBadge status={detail.status} />
                <span className="text-xs text-muted-foreground">{detail.domain}</span>
              </div>
              <SheetTitle className="display text-2xl leading-snug">
                {titleCase(detail.title)}
              </SheetTitle>
              <SheetDescription className="flex items-center gap-2 flex-wrap">
                <span className="text-muted-foreground">
                  {detail.clientsAffected.join(' · ') || 'Portfolio'}
                </span>
                {detail.creditsExposedUsd > 0 && (
                  <>
                    <span className="text-muted-foreground">·</span>
                    <span className="font-mono text-foreground">
                      $
                      {Number(detail.creditsExposedUsd).toLocaleString(undefined, {
                        maximumFractionDigits: 0,
                      })}{' '}
                      exposed
                    </span>
                  </>
                )}
              </SheetDescription>
            </SheetHeader>
            <Tabs defaultValue="finding" className="flex-1 flex flex-col min-h-0">
              <TabsList className="mx-8 mt-4 w-fit">
                <TabsTrigger value="finding">Finding</TabsTrigger>
                <TabsTrigger value="remediation">
                  Remediation ({detail.paths.length})
                </TabsTrigger>
                <TabsTrigger value="activity">
                  <Activity className="size-3.5 mr-1" />
                  Activity{activityCount > 0 && ` (${activityCount})`}
                </TabsTrigger>
              </TabsList>
              <TabsContent value="finding" className="flex-1 overflow-y-auto px-8 py-6">
                <FindingTab detail={detail} />
              </TabsContent>
              <TabsContent value="remediation" className="flex-1 overflow-y-auto px-8 py-6">
                <RemediationTab detail={detail} />
              </TabsContent>
              <TabsContent value="activity" className="flex-1 overflow-y-auto px-8 py-6">
                <ActivityTab detail={detail} />
              </TabsContent>
            </Tabs>
          </>
        )}
      </SheetContent>
    </Sheet>
  );
}
