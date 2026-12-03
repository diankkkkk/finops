// One reading of a failed request for the screens: a headline in plain words, and one technical line. The copy comes from
// the server's fixed codes (the `error` and `reason` fields of the body) and its status, never from an error's message:
// ApiError's message is "HTTP <status>: <statusText>", and statusText is empty over HTTP/2, which is how a bare
// "HTTP 403:" reached a screen. No server text is shown unless it is a code we mapped here.
import { ApiError } from "@/lib/api";

export interface ApiErrorCopy {
  headline: string;
  detail: string;
}

/** A refused approval, by the backend's fixed reason (403 approval_denied with `reason`; router, datasource APPROVAL_REASONS). */
export const APPROVAL_REASON_WORDS: Record<string, string> = {
  not_an_approver: "You are not an approver on the live record. Routing is unchanged.",
  auditor_hat: "Your auditor hat reads this run but cannot change it. Routing is unchanged.",
  not_your_run: "Only this run's owner or a co-approver can approve here. Routing is unchanged.",
  same_person: "You proposed this change, so someone else has to approve it. Routing is unchanged.",
  expired: "This approval window has closed, so reload and approve again. Routing is unchanged.",
  stale_proposal: "This proposal no longer matches live routing. Reload to see it; routing is unchanged.",
  refused: "The approval check did not accept this approval. Routing is unchanged.",
  cross_team: "This draft spans both desks, so neither desk can approve it alone. Routing is unchanged.",
  other_team: "Another desk owns these segments, so one of its approvers approves. Routing is unchanged.",
};

/** Plain words for the backend's codes (the `error` field), wherever a screen meets them. */
export const CODE_WORDS: Record<string, string> = {
  not_eligible: "You are not eligible to join runs yet.",
  run_ended: "That run has ended. Ask its owner to start a new one.",
  run_not_found: "There is no live run with that name.",
  owner_cannot_co_approve: "You own this run, so you already approve. Pick another hat.",
  already_joined: "You already wear a hat in this run.",
  bad_run_name: "That is not a run name.",
  internal_error: "The request did not go through. Try again.",
  runs_off: "Runs are off in this app.",
  run_open: "Your run is already open.",
  join_open: "You already asked to join a run. Wait for that one to finish.",
  join_refused: "Your account cannot ask to join a run here.",
  approval_required: "The write needs an approval. Nothing was written.",
  approval_denied: "The approval check refused it. Routing is unchanged.",
  proposal_changed: "This proposal changed after you opened it. Reload to see the current one.",
  already_approved: "This change is already approved. Reload to see the current version.",
  not_found: "That is no longer here. Reload the page.",
  not_ready: "The service is not ready. Try again in a minute.",
};

/** What the technical line says: the status and the code, when the server sent them. */
function technical(status: number, code: string | null): string {
  return code ? `The server answered ${status} (${code}).` : `The server answered ${status}.`;
}

/** The detail for a failure on the page itself (a render error, a network failure, a bug): never a claim about the server. */
export const CLIENT_ERROR_DETAIL = "Reload the page. If it recurs, the fault is in the page, not the server.";

interface Read {
  status: number | null;
  code: string | null;
  reason: string | null;
  message: string | null;
}

const text = (v: unknown): string | null => (typeof v === "string" && v.trim() ? v : null);

/** The status, code, reason and the join's own refusal message, read from an ApiError body or from a run or join error
 * class (status and code fields). Anything else reads as no answer from the server. */
function read(err: unknown): Read {
  if (err instanceof ApiError) {
    const body = err.body && typeof err.body === "object" ? (err.body as Record<string, unknown>) : {};
    return { status: err.status, code: text(body.error), reason: text(body.reason), message: text(body.message) };
  }
  if (err && typeof err === "object" && typeof (err as { status?: unknown }).status === "number") {
    const e = err as { status: number; code?: unknown; serverMessage?: unknown };
    return { status: e.status, code: text(e.code), reason: null, message: text(e.serverMessage) };
  }
  return { status: null, code: null, reason: null, message: null };
}

/**
 * The copy for a failed request. Order: an approval refusal's reason; then the caller's own words for the server's code
 * (codeWords), then the caller's words for the status (statusWords); then the shared CODE_WORDS (generic copy only); then
 * the server's own refusal message; then the caller's generic line. The caller's words always win over the shared copy.
 * `what` is the generic headline, for example "The approval did not go through.".
 */
export function describeApiError(
  err: unknown,
  what: string,
  statusWords: Record<number, string> = {},
  codeWords: Record<string, string> = {},
): ApiErrorCopy {
  const r = read(err);
  // Not an answer from the server (no status): the page's own failure. Its message is for the console, never the screen.
  if (r.status === null) return { headline: what, detail: CLIENT_ERROR_DETAIL };
  if (r.reason && APPROVAL_REASON_WORDS[r.reason]) {
    return { headline: APPROVAL_REASON_WORDS[r.reason], detail: `The approval check refused it (${r.code ?? "approval_denied"}: ${r.reason}).` };
  }
  if (r.code && codeWords[r.code]) return { headline: codeWords[r.code], detail: technical(r.status, r.code) };
  if (statusWords[r.status]) return { headline: statusWords[r.status], detail: technical(r.status, r.code) };
  if (r.code && CODE_WORDS[r.code]) return { headline: CODE_WORDS[r.code], detail: technical(r.status, r.code) };
  if (r.message) return { headline: r.message, detail: technical(r.status, r.code) };
  return { headline: what, detail: technical(r.status, r.code) };
}

/** The same copy as one line of text: the headline, then the technical line. */
export function errorText(err: unknown, what: string, statusWords: Record<number, string> = {}, codeWords: Record<string, string> = {}): string {
  const copy = describeApiError(err, what, statusWords, codeWords);
  return `${copy.headline} ${copy.detail}`;
}
