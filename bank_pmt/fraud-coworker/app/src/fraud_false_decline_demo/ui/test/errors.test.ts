// describeApiError (lib/errors.ts): the copy for a failed request, from the server's codes and status, never its message.
import { describe, expect, it } from "vitest";

import { ApiError } from "@/lib/api";
import { APPROVAL_REASON_WORDS, describeApiError, errorText } from "@/lib/errors";
import { RunJoinError, RunStartError } from "@/lib/shell-api";

const BARE_STATUS = /HTTP \d{3}:\s*$/;
/** The copy for a failure on the page itself (not an answer from the server). */
const CLIENT_DETAIL = "Reload the page. If it recurs, the fault is in the page, not the server.";

describe("describeApiError", () => {
  it("reads an approval refusal's reason, with the check line", () => {
    const e = new ApiError(403, "", { error: "approval_denied", reason: "not_an_approver" });
    expect(describeApiError(e, "x")).toEqual({
      headline: "You are not an approver on the live record. Routing is unchanged.",
      detail: "The approval check refused it (approval_denied: not_an_approver).",
    });
  });

  it("gives every reason its copy, and an unknown reason the generic line", () => {
    for (const reason of Object.keys(APPROVAL_REASON_WORDS)) {
      expect(describeApiError(new ApiError(403, "", { error: "approval_denied", reason }), "x").headline).toBe(APPROVAL_REASON_WORDS[reason]);
    }
    // an unknown reason falls to the code's own copy, never to the text of the reason
    expect(describeApiError(new ApiError(403, "", { error: "approval_denied", reason: "a new word" }), "The approval did not go through.").headline)
      .toBe("The approval check refused it. Routing is unchanged.");
  });

  it("names the code and the status when the body has no reason, and never a bare status", () => {
    const copy = describeApiError(new ApiError(409, "", { error: "proposal_changed" }), "The approval did not go through.");
    expect(copy.headline).toBe("This proposal changed after you opened it. Reload to see the current one.");
    expect(copy.detail).toBe("The server answered 409 (proposal_changed).");
  });

  it("with no body or code, the generic headline and the status, with an empty status text", () => {
    const copy = describeApiError(new ApiError(500, "", null), "The check did not run.");
    expect(copy).toEqual({ headline: "The check did not run.", detail: "The server answered 500." });
    for (const e of [new ApiError(403, "", "forbidden"), new ApiError(403, "", { detail: "some text" })]) {
      expect(errorText(e, "The override was not recorded.")).not.toMatch(BARE_STATUS);
    }
  });

  it("a failure that never reached the server is the page's own error, and never blames the server", () => {
    const copy = describeApiError(new Error("override 403"), "The override was not recorded.");
    expect(copy).toEqual({ headline: "The override was not recorded.", detail: CLIENT_DETAIL });
    expect(errorText(new Error("HTTP 403: "), "The check did not run.")).not.toMatch(BARE_STATUS);
  });

  it("a render error (a TypeError) reads as client copy, and its message stays out of the copy", () => {
    const copy = describeApiError(new TypeError("cannot read properties of undefined"), "");
    expect(copy).toEqual({ headline: "", detail: CLIENT_DETAIL });
    expect(JSON.stringify(copy)).not.toContain("cannot read");
    expect(describeApiError(new Error("not connected"), "The reset did not start.").headline).toBe("The reset did not start.");
  });

  it("the page's own error has no em dashes", () => {
    expect(CLIENT_DETAIL).not.toMatch(/[\u2013\u2014]/);
  });

  it("the status words a screen passes come before the generic line, after the code", () => {
    const words = { 403: "Only the approvers group can reset the demo." };
    expect(describeApiError(new ApiError(403, "", { error: "approvers_only" }), "The reset did not start.", words).headline)
      .toBe("Only the approvers group can reset the demo.");
  });

  it("the caller's status words win over the shared generic copy for the same code", () => {
    const copy = describeApiError(new ApiError(503, "", { error: "not_ready" }), "The check did not run.", { 503: "Runs are not set up here." });
    expect(copy.headline).toBe("Runs are not set up here.");
  });

  it("the caller's code words win over the shared copy, and the shared copy for a generic code stays generic", () => {
    const err = new ApiError(500, "", { error: "internal_error" });
    expect(describeApiError(err, "The join did not go through.", {}, { internal_error: "The join did not go through. Try again." }).headline)
      .toBe("The join did not go through. Try again.");
    const generic = describeApiError(err, "The check did not run.").headline;
    expect(generic).toBe("The request did not go through. Try again.");
    expect(generic).not.toMatch(/join/);
  });

  it("reads the run and join error classes the same way (status, code, server message)", () => {
    expect(describeApiError(new RunStartError(409, "run_open"), "x").headline).toBe("Your run is already open.");
    expect(describeApiError(new RunJoinError(403, "odd", "the server says no"), "x").headline).toBe("the server says no");
    expect(describeApiError(new RunJoinError(403, "", null), "The join did not go through.", { 403: "Your account cannot ask." }).headline)
      .toBe("Your account cannot ask.");
  });
});
