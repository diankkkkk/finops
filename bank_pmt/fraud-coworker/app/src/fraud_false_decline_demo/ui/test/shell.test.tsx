import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { readFileSync, readdirSync } from "node:fs";
import { join, resolve } from "node:path";

import { requiredRegions, validateShellExtension } from "@databricks/fins-coworker-ui";

import { EXTENSION_BY_ID, FRAUD_EXTENSIONS, shellProblems } from "@/components/shell";
import { deriveStandup } from "@/lib/shell-api";
import type { FeedOut, ProposalsOut } from "@/lib/api";
import { SNAP, installApi, renderAt } from "./harness";

const proposals = SNAP["GET /api/proposals"].body as ProposalsOut;
const pending = proposals.proposals.find((p) => p.status === "pending_approval")!;

/** Every region element the screen mounted, as the kit contract sees it. */
function mountedExtensions() {
  return Array.from(document.querySelectorAll<HTMLElement>("[data-extension]")).map((el) => ({
    id: el.dataset.extension!,
    region: el.dataset.region,
    stage: el.dataset.stage,
  }));
}

describe("the kit's coworker shell", () => {
  beforeEach(() => {
    installApi();
  });

  it("declares one valid extension per surface and fills every required region", () => {
    expect(shellProblems()).toEqual([]);
    for (const r of requiredRegions) expect(FRAUD_EXTENSIONS.some((e) => e.region === r)).toBe(true);
  });

  it("finds a planted bad extension", () => {
    expect(shellProblems([...FRAUD_EXTENSIONS, { id: "fraud.bad", region: "sidebar" as never, stage: "intake", label: "x" }]))
      .toContain("fraud.bad: extension.region must be one of: " + requiredRegions.join(", "));
    expect(shellProblems(FRAUD_EXTENSIONS.filter((e) => e.region !== "decision-record"))).toContain("region decision-record has no extension");
  });

  it.each(["/", "/comparison", "/proposals", `/auth/${SNAP.hero_authorization_id}`])("mounts %s inside the shell, every region valid", async (path) => {
    renderAt(path);
    await screen.findByTestId("agent-dock");
    await waitFor(() => expect(mountedExtensions().length).toBeGreaterThanOrEqual(2));
    const mounted = mountedExtensions();
    expect(mounted.some((m) => m.region === "coworker-dock")).toBe(true);
    for (const m of mounted) {
      expect(EXTENSION_BY_ID[m.id], m.id).toBeDefined();
      expect(validateShellExtension(m), m.id).toEqual([]);
    }
  });
});

describe("the agent dock", () => {
  beforeEach(() => {
    try { window.localStorage.removeItem("ffd-agent-mode"); } catch { /* no storage in this runner */ }
    installApi();
  });

  it("makes the business case from the feed and the proposal, with one primary action", async () => {
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    await waitFor(() => expect(within(dock).getAllByTestId("dock-line").length).toBeGreaterThanOrEqual(4));
    const text = dock.textContent ?? "";
    expect(text).toMatch(/I'm watching the authorization feed/);
    expect(text).toContain(pending.finding.split(/(?<=\.)\s/)[0]);
    expect(text).toContain(`declines ${pending.replay.approvals_recovered.toLocaleString()} fewer good customers`);
    expect(text).toMatch(/interchange over the replay window, net of the fraud-loss change/);
    expect(text).toMatch(/Nothing changes until a person approves/);

    await userEvent.click(within(dock).getByRole("button", { name: "Review proposal" }));
    expect(await screen.findByTestId("checkpoint-card")).toBeInTheDocument();
  });

  it("in Advise mode explains without asking for an approval", async () => {
    renderAt("/");
    const dock = await screen.findByTestId("agent-dock");
    await userEvent.click(within(dock).getByRole("button", { name: "Advise" }));
    expect(dock).toHaveTextContent("Never drafts a change");
    await waitFor(() => expect(dock.textContent).toMatch(/I'm watching/));
    expect(dock.textContent).not.toMatch(/Review it and approve/);
    expect(within(dock).queryByRole("button", { name: "Review proposal" })).toBeNull();
  });

  it("says nothing it cannot source: every derived line names its source", () => {
    const feed = SNAP["GET /api/feed"].body as FeedOut;
    const s = deriveStandup(proposals, feed, (n) => `$${n.toFixed(0)}`);
    expect(s.phrasing).toBe("template");
    expect(s.lines.map((l) => l.kind)).toEqual(["watched", "hurt", "proposal", "money", "ask"]);
    for (const l of s.lines) expect(l.source.length).toBeGreaterThan(0);
    expect(s.lines[3].text).toContain(`$${pending.replay.revenue_kept.toFixed(0)}`);
  });
});

describe("the checkpoint card", () => {
  it("offers an override with a reason, because the backend records it (issue #89)", async () => {
    installApi();
    renderAt("/proposals");
    const card = await screen.findByTestId("checkpoint-card");
    expect(within(card).getByRole("button", { name: "Override with reason" })).toBeInTheDocument();
    expect(within(card).getByRole("button", { name: "Approve routing change" })).toBeInTheDocument();
  });

  it("never claims a check that did not run", async () => {
    installApi();
    renderAt("/proposals");
    const trail = await screen.findByTestId("trail");
    expect(trail.textContent).not.toMatch(/verified/);
    expect(trail.textContent).toMatch(/not checked/);
  });

  it("shows a check only when the row carries one", async () => {
    const withCheck: ProposalsOut = {
      proposals: proposals.proposals.map((p) => ({
        ...p,
        trail: p.trail.map((t, i) => ({ ...t, check: i === 0 ? { status: "passed", kind: "digest", detail: "digest recomputed" } as const : { status: "failed", kind: "digest", detail: "tampered" } as const })),
      })),
    };
    installApi({ "GET /api/proposals": { status: 200, body: withCheck } });
    renderAt("/proposals");
    const trail = await screen.findByTestId("trail");
    expect(trail.textContent).toMatch(/check passed/);
    expect(trail.textContent).toMatch(/check failed/);
  });
});

describe("no disputes vocabulary in the shell", () => {
  it("keeps the shell and the dock domain words fraud's own", () => {
    const ui = resolve(__dirname, "..");
    const files = [
      ...readdirSync(join(ui, "components/shell")).map((f) => join(ui, "components/shell", f)),
      join(ui, "components/fraud/dock.tsx"),
    ];
    for (const f of files) {
      const src = readFileSync(f, "utf8");
      expect(src, f).not.toMatch(/\b(dispute|chargeback filed|Case Agent|issuer desk|non-receipt|representment)\b/i);
    }
  });
});

describe("the identity chip answers in every state (review finding 5)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("while /api/me is pending, a skeleton holds the slot", async () => {
    installApi();
    const inner = globalThis.fetch as unknown as (input: RequestInfo | URL, init?: RequestInit) => Promise<Response>;
    vi.stubGlobal("fetch", vi.fn((input: RequestInfo | URL, init?: RequestInit) => (
      new URL(String(input), "http://localhost").pathname === "/api/me" ? new Promise<Response>(() => {}) : inner(input, init)
    )));
    const { container } = renderAt("/");
    await waitFor(() => expect(container.querySelector(".ffd-who .ffd-inline-slot")).not.toBeNull());
    expect(screen.queryByText("Identity unavailable")).toBeNull();
  });

  it("when /api/me errors, the slot says so in one neutral line, and no skeleton is left behind", async () => {
    installApi({ "GET /api/me": { status: 500, body: { error: "internal_error" } } });
    const { container } = renderAt("/");
    expect(await screen.findByText("Identity unavailable")).toBeInTheDocument();
    expect(container.querySelector(".ffd-who .ffd-inline-slot")).toBeNull();
    expect(container.querySelector(".ffd-who .ffd-idmenu")).toBeNull();
  });
});
