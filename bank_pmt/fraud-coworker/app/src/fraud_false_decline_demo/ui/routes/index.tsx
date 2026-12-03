import { useQueryClient } from "@tanstack/react-query";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Button } from "@/components/shell";
import { useState } from "react";

import { BusyLine, DecisionPill, InlineSlot, ScreenHead } from "@/components/fraud/parts";
import { FeedSkeleton, Waiting } from "@/components/fraud/skeletons";
import { Revealed, Source } from "@/components/fraud/reveal";
import type { AuthorizationOut, FeedOut } from "@/lib/api";
import { getFeedKey, getFeedSummaryKey, useGetFeed, useGetFeedSummary, useStartFeed, useStopFeed } from "@/lib/api";
import { describeApiError } from "@/lib/errors";
import { DONE_LABEL, INTERCHANGE_NOTE, SOURCE_LABEL, isFalseDecline, money, normalizeFeed, scoreOf, scoreText, segmentShort, timeOf } from "@/lib/contract";
import { Region } from "@/components/shell";
import { WaitingOnYou } from "@/components/fraud/queue";

export const Route = createFileRoute("/")({
  component: FeedScreen,
});

const LIMIT = 60;
const ROW_H = 38;

function FeedScreen() {
  const [truth, setTruth] = useState(false);
  const qc = useQueryClient();
  const navigate = useNavigate();
  const feed = useGetFeed({
    params: { limit: LIMIT },
    query: {
      select: (r) => normalizeFeed(r.data),
      refetchInterval: (q) => (q.state.data?.data.streaming ? 1000 : false),
      placeholderData: (prev) => prev,
    },
  });
  const onDone = () => {
    qc.invalidateQueries({ queryKey: getFeedKey({ limit: LIMIT }) });
    qc.invalidateQueries({ queryKey: getFeedSummaryKey({ limit: LIMIT }) });
  };
  const start = useStartFeed({ mutation: { onSuccess: onDone } });
  const stop = useStopFeed({ mutation: { onSuccess: onDone } });
  const data = feed.data;
  const streaming = !!data?.streaming;

  return (
    <Region id="fraud.feed" className="ffd-page">
      <WaitingOnYou />
      <ScreenHead
        eyebrow="Authorization feed"
        title="Latest authorizations"
        sub={
          <>
            Scored live on replayed traffic.
            <span className="ffd-quiet ffd-feed-basis" data-testid="feed-basis">
              {" "}Time-ordered replay with more declines than the test window. Rates use the full window.
            </span>
            <Revealed>
              <span className="ffd-quiet"> Newest first, with the decision and the source that made it.</span>
            </Revealed>
          </>
        }
        aside={
          <>
            <Button tone="secondary" onClick={() => setTruth((t) => !t)} aria-pressed={truth} data-testid="truth-toggle">
              {truth ? "Hide ground truth" : "Show ground truth"}
            </Button>
            <Button tone="primary" disabled={!data} busy={start.isPending || stop.isPending}
                    busyLabel={streaming ? "Pausing..." : "Starting..."} onClick={() => (streaming ? stop.mutate() : start.mutate())} data-testid="feed-primary">
              {streaming ? "Pause the feed" : "Start the feed"}
            </Button>
            {start.isPending ? <BusyLine>Starting the feed. Authorizations arrive about one a second.</BusyLine> : null}
            {stop.isPending ? <BusyLine>Pausing the feed. The rows already on screen stay.</BusyLine> : null}
          </>
        }
      />
      <FeedSummary data={data} truth={truth} />
      <div className="ffd-card ffd-feed" style={{ minHeight: ROW_H * 8 }}>
        {feed.isError ? (
          <div role="alert" className="ffd-loadfail">The feed did not load. <span className="dc-mono">{describeApiError(feed.error, "").detail}</span></div>
        ) : !data ? (
          <Waiting><FeedSkeleton /></Waiting>
        ) : (
          <FeedTable items={data.items} truth={truth} onOpen={(id) => navigate({ to: "/auth/$authorizationId", params: { authorizationId: String(id) } })} />
        )}
      </div>
    </Region>
  );
}

function FeedSummary({ data, truth }: { data?: FeedOut; truth: boolean }) {
  // The ground-truth line is counted by the server over the same latest rows (NFR-7), and fetched only while shown.
  const summary = useGetFeedSummary({
    params: { limit: LIMIT },
    query: {
      enabled: truth,
      select: (r) => r.data,
      refetchInterval: data?.streaming ? 1000 : false,
      placeholderData: (prev) => prev,
    },
  });
  const s = summary.data;
  return (
    <div className="ffd-summary" aria-live="polite">
      <span>
        {data ? <span className="dc-mono">{data.cursor.toLocaleString("en-US")}</span> : <InlineSlot width={64} label="Counting the authorizations" />} authorizations so far
        {data ? <> under {data.run_id ? "your run's " : ""}routing version <span className="dc-mono">{data.routing_version}</span></> : null}
      </span>
      <span className="ffd-summary-truth" data-on={truth || undefined} data-testid="feed-summary-truth">
        {truth && s ? (
          <>
            <span className="dc-mono">{s.declined_good}</span> good {s.declined_good === 1 ? "customer" : "customers"} declined in view, with{" "}
            <span className="dc-mono">{money(s.interchange_lost, "USD")}</span>{" "}
            of interchange lost, summed across currencies. {INTERCHANGE_NOTE}
          </>
        ) : truth ? (
          " "
        ) : (
          <>Ground truth hidden.<Revealed> The host sees the scores only at swipe time.</Revealed></>
        )}
      </span>
      <Source source="Model Serving" object="fraud_scoring_service (champion)" asset={{ kind: "endpoint" }}
              detail="Every row is one call to the scoring endpoint: four scores, the reasons and the routed recommendation." />
      <Source source="Lakebase" object="features.card_features · routing.segment_routing_active" asset={{ kind: "lakebase" }}
              detail="The endpoint reads the card's features and the segment's active routing row from Lakebase in one hop." />
    </div>
  );
}

/** The injector sends the same authorization twice (before and after an approval). Repeats are counted
 * from the oldest row, so a row keeps its key as new rows arrive on top. */
function rowKeys(items: AuthorizationOut[]): string[] {
  const seen = new Map<number, number>();
  const keys = new Array<string>(items.length);
  for (let i = items.length - 1; i >= 0; i--) {
    const id = items[i].request.authorization_id;
    const n = seen.get(id) ?? 0;
    seen.set(id, n + 1);
    keys[i] = n ? `${id}:${n}` : String(id);
  }
  return keys;
}

function FeedTable({ items, truth, onOpen }: { items: AuthorizationOut[]; truth: boolean; onOpen: (id: number) => void }) {
  // The one row worth checking: the newest declined good customer in the hero cohort.
  const flagged = truth ? items.find((a) => isFalseDecline(a) && a.context.is_hero_cohort)?.request.authorization_id : undefined;
  // With ground truth off, the newest declined hero-cohort row is still marked (navy, not amber) for beat 1.
  const marked = items.find((a) => a.context.is_hero_cohort && a.response.recommendation === "decline")?.request.authorization_id;
  const keys = rowKeys(items);
  return (
    <table className="ffd-table" data-testid="feed-table">
      <thead>
        <tr>
          <th>Received (UTC)</th>
          <th>Authorization</th>
          <th>Segment</th>
          <th className="ffd-num">Amount</th>
          <th className="ffd-num">Network score</th>
          <th>Decided by</th>
          <th>Decision</th>
          <th>{truth ? "Ground truth" : ""}</th>
        </tr>
      </thead>
      <tbody>
        {items.map((a, i) => {
          const r = a.response;
          const id = a.request.authorization_id;
          const falseDecline = truth && isFalseDecline(a);
          return (
            <tr key={keys[i]} style={{ height: ROW_H }} onClick={() => onOpen(id)} className="ffd-row"
                data-flag={id === flagged ? "check" : undefined} data-cohort={id === marked ? "declined" : undefined} data-testid={`feed-row-${id}`}>
              <td className="dc-mono" title={`Requested ${timeOf(a.request.request_timestamp)} UTC`}>{timeOf(a.context.received_at ?? a.request.request_timestamp)}</td>
              <td className="dc-mono">
                <a href={`/auth/${id}`} onClick={(e) => { e.preventDefault(); onOpen(id); }}>{id}</a>
              </td>
              <td title={r.segment_code}>{segmentShort(r.segment_code)}</td>
              <td className="ffd-num dc-mono">{money(a.request.amount_requested, a.request.currency_code)}</td>
              <td className="ffd-num dc-mono">{scoreText(scoreOf(r, "network_di")?.score ?? 0)}</td>
              <td>{SOURCE_LABEL[r.deciding_source]}<Revealed>, <span className="ffd-quiet">routing v{r.routing_version}</span></Revealed></td>
              <td><DecisionPill label={DONE_LABEL[r.recommendation]} routine /></td>
              <td className="ffd-truth">
                {truth ? (falseDecline ? "Good customer, declined" : a.context.is_fraud ? "Fraud" : "Good") : null}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
