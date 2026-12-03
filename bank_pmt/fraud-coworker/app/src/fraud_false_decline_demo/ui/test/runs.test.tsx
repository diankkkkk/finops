// Per-presenter runs, dark-launched: nothing shows while the routes answer runs_off; the banner names the run's state.
import { describe, expect, it } from "vitest";

import { CLOSED_RUN, coApprovalLine, joinFailure, joinLine, joinLink, runFromSearch, runLine, startFailure } from "@/components/fraud/runs";
import { RunJoinError, RunStartError } from "@/lib/shell-api";

const run = (state: string, extra: Record<string, unknown> = {}) =>
  ({ state, run_id: "r1", run_name: "run-1711f4ac", presenter: "p@x", lakebase_branch: null, started_at: null, expires_at: "2026-11-03T22:00:00Z",
     message: null, ...extra }) as never;

describe("run banner", () => {
  it("says nothing while runs are off or before a run", () => {
    expect(runLine("off")).toBeNull();
    expect(runLine(undefined)).toBeNull();
    expect(runLine(run("none"))).toBeNull();
  });
  it("names each state in plain words", () => {
    expect(runLine(run("queued"))).toMatch(/Starting your run/);
    expect(runLine(run("started"))).toMatch(/^Your run run-1711f4ac\. Ends \d{1,2}:\d{2} [AP]M\.$/);
    expect(runLine(run("refused", { message: "20 runs are in use" }))).toBe("Your run did not start: 20 runs are in use");
    expect(runLine(run("ended"))).toMatch(/^Your run ended \d{1,2}:\d{2} [AP]M\.$/);
  });
  it("words the backend's refusals", () => {
    expect(startFailure(new RunStartError(409, "run_open"))).toBe("Your run is already open.");
    expect(startFailure(new Error("x"))).toBe("Your run did not start.");
  });
});

const join = (state: string, extra: Record<string, unknown> = {}) =>
  ({ state, run_name: "run-1711f4ac", hat: "auditor", expires_at: "2026-11-05T20:00:00Z", message: null, ...extra }) as never;

describe("join a run", () => {
  it("reads a run name from a join link and nothing else", () => {
    expect(runFromSearch("?run=run-1711f4ac")).toBe("run-1711f4ac");
    expect(runFromSearch("?run=RUN-1711F4AC&x=1")).toBe("run-1711f4ac");
    expect(runFromSearch("?run=run-1711f4")).toBeNull();
    expect(runFromSearch("")).toBeNull();
  });
  it("builds the link the owner copies", () => {
    expect(joinLink("run-1711f4ac", "https://app.example")).toBe("https://app.example/?run=run-1711f4ac");
  });
  it("names the join's state in plain words", () => {
    expect(joinLine("off")).toBeNull();
    expect(joinLine(join("none"))).toBeNull();
    expect(joinLine(join("queued"))).toBe("Joining run-1711f4ac as auditor. This can take a few minutes.");
    expect(joinLine(join("joined"))).toMatch(/^You are in run-1711f4ac as auditor until \d{1,2}:\d{2} [AP]M\.$/);
    expect(joinLine(join("refused", { message: "no live run is named run-1711f4ac" }))).toBe(
      "You did not join run-1711f4ac: no live run is named run-1711f4ac");
    expect(joinLine(join("ended"))).toMatch(/^run-1711f4ac ended \d{1,2}:\d{2} [AP]M\.$/);
  });
  it("words the backend's refusals", () => {
    expect(joinFailure(new RunJoinError(400, "bad_run_name"))).toBe(CLOSED_RUN);
    expect(joinFailure(new RunJoinError(404, "run_not_found"))).toBe(CLOSED_RUN);
    expect(joinFailure(new RunJoinError(409, "run_ended"))).toBe(CLOSED_RUN);
    expect(joinFailure(new RunJoinError(403, "not_eligible"))).toBe("You are not eligible to join runs yet.");
    expect(joinFailure(new RunJoinError(403, "owner_cannot_co_approve"))).toBe("You own this run, so you already approve. Pick another hat.");
    expect(joinFailure(new RunJoinError(403, "odd", "the server says no"))).toBe("Your account cannot ask to join a run here.");
    expect(joinFailure(new RunJoinError(418, "odd", "the server says no"))).toBe("the server says no");
    expect(joinFailure(new RunJoinError(503, ""))).toMatch(/^Runs are not set up/);
    expect(joinFailure(new RunJoinError(409, "join_open"))).toBe("You already asked to join a run. Wait for that one to finish.");
    expect(joinFailure(new Error("x"))).toBe("The join did not go through.");
  });
  it("says a change waits for its second approval, and only then", () => {
    expect(coApprovalLine(null)).toBeNull();
    expect(coApprovalLine({ needed: 1, approved_by: ["a@x"], expires_at: "2026-11-05T18:05:00Z" })).toBeNull();
    expect(coApprovalLine({ needed: 2, approved_by: ["a@x"], expires_at: "2026-11-05T18:05:00Z" })).toMatch(
      /^Approved by a@x\. This run has a co-approver, so a second person must approve before routing changes\. The first approval counts until .+\.$/);
  });
  it("words a refused join by its code, then the server message", () => {
    expect(joinLine(join("refused", { code: "run_ended", message: "x" }))).toBe(CLOSED_RUN);
    expect(joinLine(join("refused", { code: "run_not_found" }))).toBe(CLOSED_RUN);
    expect(joinLine(join("refused", { code: "already_joined" }))).toBe("You did not join run-1711f4ac: You already wear a hat in this run.");
    expect(joinLine(join("refused", { code: "unknown", message: "server words" }))).toBe("You did not join run-1711f4ac: server words");
  });
});
