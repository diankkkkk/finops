import { AuthorizationSkeleton, Waiting } from "@/components/fraud/skeletons";
import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { Button } from "@/components/shell";
import { Suspense } from "react";

import { AskPanel } from "@/components/fraud/ask";
import { NotePanel } from "@/components/fraud/note";
import { DecisionPill, InlineSlot, LoadBoundary, Rail, ScreenHead, SimulatedBadge } from "@/components/fraud/parts";
import { ExternalSource, RecordSource, ReplaySource, Revealed, Source } from "@/components/fraud/reveal";
import type { AuthorizationOut, CasesOut } from "@/lib/api";
import { useGetAuthorizationSuspense, useGetCases, useGetCasesSuspense } from "@/lib/api";
import {
  AGAINST_V1,
  EXTERNAL_FIGURE,
  MCC_GROUP_LABEL,
  cited,
  SCRIPT_SOURCE_LABEL,
  SOURCE_ORDER,
  localTime,
  money,
  normalizeAuth,
  pct,
  featureLabel,
  featureObject,
  featureSourceText,
  featureValue,
  plainReason,
  reasonLabel,
  recommend,
  cohortLabel,
  segmentLabel,
  sentence,
  ruleText,
  scoreOf,
  scoreText,
  SCORE_SCALE_NOTE,
  sinceYear,
} from "@/lib/contract";
import selector from "@/lib/selector";
import { Region } from "@/components/shell";

export const Route = createFileRoute("/auth/$authorizationId")({
  component: DetailScreen,
});

function DetailScreen() {
  const { authorizationId } = Route.useParams();
  const id = Number(authorizationId);
  // A 404 on the authorization is a state, not a failure: the outer boundary shows it. The body sits under its own
  // boundary, so a failed cases read (its own 404) never reads as "not found" for the authorization.
  const notFound = <NotFound id={authorizationId} />;
  return (
    <Region id="fraud.authorization-detail" className="ffd-page">
      {Number.isSafeInteger(id) && id > 0 ? (
        <LoadBoundary what="authorization" notFound={notFound}>
          <Suspense fallback={<Waiting><AuthorizationSkeleton /></Waiting>}>
            <Detail id={id} />
          </Suspense>
        </LoadBoundary>
      ) : (
        <div className="ffd-card ffd-loadfail" role="status" data-testid="not-found">{notFound}</div>
      )}
      <AskPanel />
    </Region>
  );
}

function NotFound({ id }: { id: string }) {
  const navigate = useNavigate();
  return (
    <>
      <p>No authorization with id <span className="dc-mono">{id}</span>.</p>
      <Button tone="tertiary" onClick={() => navigate({ to: "/" })}>Back to the feed</Button>
    </>
  );
}

const DONE: Record<string, string> = { approve: "Approved", decline: "Declined", review: "Sent to review" };

function Detail({ id }: { id: number }) {
  const { data: a } = useGetAuthorizationSuspense({ params: { authorization_id: id }, query: { select: (r) => normalizeAuth(r.data) } });
  return (
    <LoadBoundary what="authorization detail">
      <DetailBody a={a} />
    </LoadBoundary>
  );
}

/** The segment's T4 rows. Read on their own, once the segment is known, so the cases row waits for them and the rest of
 *  the page does not (certify 2: the authorization shows while the cases read is still in flight). */
function useSegmentCases(a: AuthorizationOut): CasesOut {
  return useGetCasesSuspense({ params: { segment_code: a.response.segment_code }, ...selector<CasesOut>() }).data;
}

function DetailBody({ a }: { a: AuthorizationOut }) {
  const navigate = useNavigate();
  const r = a.response;
  const inhouse = scoreOf(r, "issuer_inhouse")!;
  const inhouseCall = recommend(inhouse.score, r.decline_threshold, r.review_threshold);
  const verb = inhouseCall === "decline" ? "decline" : "approve";
  const disagree = inhouseCall !== r.recommendation;
  // The same rules the decision line names (GAPS 2026-10-24 P1-5): a network decision with rules fired is the network
  // score plus static rules, as the feed words it.
  const ruled = r.deciding_source !== "issuer_inhouse" && a.context.rules_fired.length > 0;
  // The cited figure is quoted only where the card shows it (a declined good customer), so its tag shows there too.
  const declinedGood = a.context.auth_status === "declined" && !a.context.is_fraud;
  const deciding = r.deciding_source === "issuer_inhouse" ? "issuer model"
    : ruled ? `network score plus ${a.context.rules_fired.length === 1 ? "a static rule" : "static rules"}` : "network score";

  return (
    <>
      <ScreenHead
        eyebrow="Authorization detail"
        title={`Authorization ${a.request.authorization_id}`}
        sub={<>{sentence(segmentLabel(r.segment_code))}<Revealed><span className="dc-mono"> · {r.segment_code} · routing version {r.routing_version}</span></Revealed></>}
        aside={<DecisionPill label={DONE[r.recommendation]} />}
      />
      <article className="ffd-card ffd-case" data-testid="case-card">
        <p className="dc-ckpt-verdict ffd-verdict">
          {DONE[r.recommendation]} on the {deciding}.
          {disagree ? <>{" "}<span className="dc-ckpt-qual">The issuer model would have {inhouseCall === "decline" ? "declined" : "approved"}.</span></> : null}
        </p>
        <Rail rows={[
          {
            label: "The authorization",
            children: <Who a={a} />,
            source: <FeatureSource featureSource={r.feature_source}
                            detail={`${featureSourceText(r.feature_source)} Account tier and tenure come from the card's feature row.`} />,
          },
          {
            label: "The decision",
            check: disagree,
            children: <Decision a={a} />,
            source: r.feature_source === "replay"
              ? <ReplaySource text="Routing from the replay," object="routing.segment_routing_active"
                              detail="The routing row this authorization was decided under, as the replay recorded it: which source decides, and its thresholds." />
              : <Source source="Lakebase" object="routing.segment_routing_active" asset={{ kind: "lakebase" }}
                        detail="The active routing row for this segment: which source decides, and its thresholds. Read in the same hop as the features." />,
          },
          {
            label: "What it cost",
            children: <Cost a={a} />,
            source: (
              <>
                <RecordSource text="Outcome label" object="fraud.authorization_labels" asset={{ kind: "table", name: "fraud.authorization_labels" }}
                        detail="Whether this was a good customer comes from the labeled outcome. Simulator labels in this build." />
                {declinedGood ? <ExternalSource citation={EXTERNAL_FIGURE.anotherCard.source}
                        detail="A published figure, quoted with its source. It is a constant in this build: no table is read for it and the demo computes none of it." /> : null}
              </>
            ),
          },
          {
            label: "The scores",
            children: <Scores a={a} />,
            source: (
              <>
                <Source source="Model Serving" object="fraud_scoring_service (champion)" asset={{ kind: "endpoint" }}
                        detail={`One call returns all four scores, the reasons and the recommendation, in ${r.timing_ms.server_total.toFixed(1)} ms.`} />
                <FeatureSource featureSource={r.feature_source}
                        detail={`${featureSourceText(r.feature_source)} Read in the same call (${r.timing_ms.feature_lookup.toFixed(1)} ms).`} />
              </>
            ),
          },
          {
            label: `Why ${verb}`,
            children: <Reasons a={a} verb={verb} />,
            source: <Source source="Model Serving" object="TreeSHAP, in the scoring call" asset={{ kind: "endpoint" }}
                            detail="The top five contributions to the issuer model's score, computed in the same call that scored it." />,
          },
          {
            label: "Cases like it",
            children: (
              <LoadBoundary what="cases">
                <Suspense fallback={<InlineSlot width={260} label="Reading the cases like it" />}>
                  <Cases a={a} />
                </Suspense>
              </LoadBoundary>
            ),
            source: <CasesSource a={a} />,
          },
        ]} />
        <div className="ffd-actions">
          <Button tone="primary" onClick={() => navigate({ to: "/comparison", search: { segment: r.segment_code } })} data-testid="detail-primary">
            Compare this segment across sources
          </Button>
          <Button tone="tertiary" onClick={() => navigate({ to: "/" })}>Back to the feed</Button>
        </div>
        <Revealed>
          <p className="ffd-prov" data-testid="provenance">
            Served in <span className="dc-mono">{r.timing_ms.server_total.toFixed(1)} ms</span> (feature lookup{" "}
            <span className="dc-mono">{r.timing_ms.feature_lookup.toFixed(1)}</span>, model <span className="dc-mono">{r.timing_ms.model.toFixed(1)}</span>,
            routing <span className="dc-mono">{r.timing_ms.routing.toFixed(1)}</span>). Feature source <span className="dc-mono">{r.feature_source}</span>,{" "}
            model version <span className="dc-mono">{r.model_version}</span>, feature hash <span className="dc-mono">{r.feature_set_hash}</span>.
          </p>
        </Revealed>
      </article>
      <NotePanel id={a.request.authorization_id} recommendation={r.recommendation} />
    </>
  );
}

/** The features' tag. A replayed authorization was scored on the replay's record, so it never reads "live from Lakebase" (GAPS 2026-10-24 P1-4). */
function FeatureSource({ featureSource, detail }: { featureSource: string; detail: string }) {
  if (featureSource === "replay") return <ReplaySource object={featureObject(featureSource)} detail={detail} />;
  return <Source source="Lakebase" object={featureObject(featureSource)} asset={{ kind: "lakebase" }} detail={detail} />;
}

function Who({ a }: { a: AuthorizationOut }) {
  const q = a.request;
  const c = a.context;
  const parts = [
    c.cardholder_name ?? `Account ${q.cardholder_account_id}`,
    `cardholder since ${sinceYear(q.request_timestamp, c.tenure_days)}`,
    c.account_tier,
    c.merchant_name ? `${c.merchant_name}, ${c.merchant_city}` : `${MCC_GROUP_LABEL[a.response.segment_code.slice(-3)]} merchant, MCC ${q.merchant_category_code}`,
  ];
  const at = c.merchant_city ? `${localTime(q.request_timestamp, c.merchant_utc_offset_min)} local` : `${localTime(q.request_timestamp, 0)} UTC`;
  return (
    <span data-testid="who">
      {parts.join(" · ")} · <span className="dc-mono">{money(q.amount_requested, q.currency_code, 2, "code")}</span> · {at}
    </span>
  );
}

function Decision({ a }: { a: AuthorizationOut }) {
  const resp = a.response;
  const rec = resp.recommendation;
  const byInhouse = resp.deciding_source === "issuer_inhouse";
  const s = scoreOf(resp, byInhouse ? "issuer_inhouse" : "network_di")!;
  const who = `${byInhouse ? "Issuer model" : "Network score"} ${scoreText(s.score)}`;
  const rules = a.context.rules_fired.length ? ` plus ${ruleText(a.context.rules_fired)}` : "";
  const line = rec === "decline" ? `crossed the decline threshold of ${scoreText(resp.decline_threshold)}`
    : rec === "review" ? `crossed the review threshold of ${scoreText(resp.review_threshold)}`
      : `stayed under the review threshold of ${scoreText(resp.review_threshold)}`;
  return <>{DONE[rec]}. {who}{rules} {line}.</>;
}

function Cost({ a }: { a: AuthorizationOut }) {
  const { is_fraud } = a.context;
  const declined = a.context.auth_status === "declined";
  if (declined && !is_fraud) {
    return <>A good customer, declined{a.request.is_cross_border ? " abroad" : ""}. <span data-testid="external-figure">{cited(EXTERNAL_FIGURE.anotherCard)}</span></>;
  }
  if (declined) return <>Nothing. Fraud stopped before it posted.</>;
  if (is_fraud) return <>A fraud let through: <span className="dc-mono">{money(a.request.amount_requested, a.request.currency_code, 2, "code")}</span> at risk.</>;
  return <>Nothing. A good customer, served.</>;
}

function Scores({ a }: { a: AuthorizationOut }) {
  const resp = a.response;
  const deciding = resp.deciding_source === "network_di_rules" ? "network_di" : resp.deciding_source;
  return (
    <>
      <div className="ffd-scores" data-testid="scores">
        {SOURCE_ORDER.map((src) => {
          const s = scoreOf(resp, src)!;
          return (
            <div className="ffd-score" key={src} data-source={src} data-deciding={src === deciding || undefined}>
              <div className="ffd-score-head">
                <span>{SCRIPT_SOURCE_LABEL[src]}</span>
                {s.simulated ? <SimulatedBadge /> : null}
              </div>
              <div className="ffd-score-n dc-mono">{scoreText(s.score)}</div>
              <div className="ffd-score-meta">
                {s.score_band} band<Revealed>, {reasonLabel(src, s.reason_code)}<span className="dc-mono"> · {s.reason_code}</span></Revealed>
              </div>
              {src === deciding ? <div className="ffd-score-meta ffd-score-deciding">Decides this segment</div> : null}
            </div>
          );
        })}
      </div>
      <p className="ffd-quiet" data-testid="score-scale">{SCORE_SCALE_NOTE}</p>
    </>
  );
}

function Reasons({ a, verb }: { a: AuthorizationOut; verb: string }) {
  const resp = a.response;
  const max = Math.max(...resp.inhouse_reasons.map((x) => Math.abs(x.contribution)), 0.01);
  // The plain-words lines follow the model's call: the reasons pulling the same way, strongest first.
  const pulling = resp.inhouse_reasons.filter((x) => (x.direction === "lowers_risk") === (verb === "approve")).slice(0, 3);
  return (
    <>
      <p className="ffd-plain" data-testid="plain-reasons">
        {pulling.map((x) => plainReason(x.feature, x.value, x.direction)).join(" ")}
      </p>
      <ol className="ffd-reasons" data-testid="reasons">
        {resp.inhouse_reasons.map((x) => (
          <li key={x.feature} className="ffd-reason">
            <span className="ffd-reason-f">{featureLabel(x.feature)}<Revealed><span className="dc-mono"> {x.feature}</span></Revealed></span>
            <span className="ffd-reason-v">{featureValue(x.feature, x.value, a.request.currency_code)}</span>
            <span className="ffd-reason-bar" aria-hidden="true">
              <span style={{ width: `${(Math.abs(x.contribution) / max) * 100}%` }} data-dir={x.direction} />
            </span>
            <span className="ffd-reason-d">{x.direction === "lowers_risk" ? "lowers risk" : "raises risk"}<Revealed><span className="dc-mono"> {x.contribution.toFixed(2)}</span></Revealed></span>
          </li>
        ))}
      </ol>
    </>
  );
}

/** The source chip reads the same rows as the row's text (one request: the same key). It does not suspend or throw: a failed
 *  read shows once, in the row's own boundary, and the chip simply waits. */
function CasesSource({ a }: { a: AuthorizationOut }) {
  const cases = useGetCases({ params: { segment_code: a.response.segment_code }, query: { select: (r) => r.data } }).data;
  if (!cases) return null;
  return (
    <RecordSource text="Offline evaluation" object="fraud_ops.t4_offline_result" asset={{ kind: "table", name: "fraud_ops.t4_offline_result" }}
                  detail={`The T4 test-window segment rows, run ${cases.t4_run_id}: routing version 1 against the issuer model at the T4 run's threshold, chosen on validation, on the same labeled outcomes.${cases.source === "mock fixture" ? " Mock fixture in this build." : ""}`} />
  );
}

function Cases({ a }: { a: AuthorizationOut }) {
  const c = useSegmentCases(a);
  // The backend pools the T4 rows (one segment, or the routing cohort for a hero segment); every figure here is a field.
  const who = c.segment_codes.length > 1 ? `${cohortLabel(c.segment_codes)}, all card tiers` : segmentLabel(a.response.segment_code);
  return (
    <span data-testid="cases" data-source={c.source}>
      {sentence(c.window)}, {who}, {AGAINST_V1}: the network score declined {pct(c.fdr_baseline)} of good customers. The issuer model, at a decline
      threshold of <span className="dc-mono" data-testid="cases-threshold">{scoreText(c.t_star)}</span>, would have declined{" "}
      {pct(c.fdr_inhouse)}. Fraud caught: network {pct(c.catch_baseline)}, issuer model {pct(c.catch_inhouse)}.
      {c.source === "mock fixture" ? <>{" "}<span className="ffd-mode dc-mono" data-testid="cases-mock">mock numbers</span></> : null}
    </span>
  );
}
