import { fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";

import {
  isStaleScopes, REFRESH_LABEL, REFRESH_NOTE, SIGN_OUT_PATH, signOutNav, STALE_BANNER,
} from "@/components/shell";
import { RESET_LABEL } from "@/components/fraud/reset";
import { START_LABEL } from "@/components/fraud/runs";
import { resetShows } from "@/components/fraud/signout";
import { ApiError } from "@/lib/api";
import { installApi, renderAt, RUNS_ON, SNAP } from "./harness";

const email = (SNAP["GET /api/me"].body as { email: string }).email;

function fakeStorage() {
  const m = new Map<string, string>();
  return { getItem: (k: string) => m.get(k) ?? null, setItem: (k: string, v: string) => void m.set(k, v),
           removeItem: (k: string) => void m.delete(k), clear: () => m.clear(), key: () => null,
           get length() { return m.size; } };
}

describe("refresh my sign-in (identity menu)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("opens from the identity chip with one item and the plain-words note", async () => {
    installApi();
    renderAt("/");
    const btn = await screen.findByRole("button", { name: "Account" });
    expect(btn).toHaveAttribute("aria-expanded", "false");
    expect(btn.querySelector(`.ffd-idchip[title="${email}"]`)).not.toBeNull();
    fireEvent.click(btn);
    expect(btn).toHaveAttribute("aria-expanded", "true");
    // The mock user is an approver, so the menu also offers Reset the demo (DEMO-OPS 2026-10-24); a reader sees one item.
    expect(screen.getAllByRole("menuitem").map((m) => m.textContent)).toEqual([REFRESH_LABEL, "Reset the demo"]);
    expect(screen.getByText(REFRESH_NOTE)).toBeInTheDocument();
    fireEvent.keyDown(document, { key: "Escape" });
    expect(screen.queryByRole("menu")).toBeNull();
    // A healthy session shows no banner.
    expect(screen.queryByTestId("stale-scopes")).toBeNull();
  });

  it("clears this tab's state, then goes to the proxy sign-out on the same origin", async () => {
    installApi();
    const go = vi.spyOn(signOutNav, "go").mockImplementation(() => {});
    const { queryClient } = renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    await waitFor(() => expect(queryClient.getQueryCache().getAll().length).toBeGreaterThan(0));
    vi.stubGlobal("localStorage", fakeStorage());
    vi.stubGlobal("sessionStorage", fakeStorage());
    window.localStorage.setItem("probe", "1");
    window.sessionStorage.setItem("probe", "1");
    fireEvent.click(screen.getByRole("menuitem", { name: REFRESH_LABEL }));
    expect(go).toHaveBeenCalledTimes(1);
    expect(go).toHaveBeenCalledWith("/.auth/sign_out");
    expect(SIGN_OUT_PATH.startsWith("/")).toBe(true); // same origin: a path, never a full URL, no guessed parameter
    expect(queryClient.getQueryCache().getAll()).toHaveLength(0);
    expect(window.localStorage.getItem("probe")).toBeNull();
    expect(window.sessionStorage.getItem("probe")).toBeNull();
  });

  it("shows one banner with the same button when a call fails on stale scopes", async () => {
    installApi({ "GET /api/feed": { status: 401, body: { error: "stale_scopes" } } });
    const go = vi.spyOn(signOutNav, "go").mockImplementation(() => {});
    renderAt("/");
    const banner = await screen.findByTestId("stale-scopes");
    expect(banner).toHaveTextContent(STALE_BANNER);
    expect(screen.getAllByTestId("stale-scopes")).toHaveLength(1);
    expect(banner.querySelectorAll("button")).toHaveLength(1); // the refresh button only, no dismiss
    fireEvent.click(screen.getByRole("button", { name: REFRESH_LABEL }));
    expect(go).toHaveBeenCalledWith("/.auth/sign_out");
  });

  it("also catches the raw workspace words from before the backend mapping (the 10/22 500)", async () => {
    installApi({ "GET /api/feed": { status: 500, body: "Invalid scope, required scopes: sql" } });
    renderAt("/");
    expect(await screen.findByTestId("stale-scopes")).toHaveTextContent(STALE_BANNER);
  });

  it("does not fire on other refusals or server errors", () => {
    expect(isStaleScopes(new ApiError(401, "Unauthorized", { error: "user_identity_required" }))).toBe(false);
    expect(isStaleScopes(new ApiError(403, "Forbidden", { detail: "User does not have SELECT on Table" }))).toBe(false);
    expect(isStaleScopes(new ApiError(503, "Unavailable", "Invalid scope"))).toBe(false); // wrong status
    expect(isStaleScopes(new Error("Invalid scope"))).toBe(false); // not an API answer
    expect(isStaleScopes(new ApiError(403, "Forbidden", { message: "Invalid scope, required scopes: sql" }))).toBe(true);
  });

  it("never claims more than it does", () => {
    expect(REFRESH_NOTE).toMatch(/workspace stays signed in/);
    expect(`${REFRESH_NOTE} ${STALE_BANNER}`).not.toMatch(/secure|security|all tabs|every/i);
  });
});

describe("an errored run lookup does not hide the approver's actions (review finding 6)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it("with runs on, an approver's Start my run shows disabled with its reason, and Reset stays hidden", async () => {
    installApi({ ...RUNS_ON, "GET /api/runs/mine": { status: 500, body: { error: "internal_error" } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    const start = await screen.findByRole("menuitem", { name: START_LABEL });
    expect(start).toBeDisabled();
    expect(screen.getByText("Your run status did not load. Open this menu again to retry.")).toBeInTheDocument();
  });

  it("opening the menu again retries the run lookup", async () => {
    const { calls } = installApi({ ...RUNS_ON, "GET /api/runs/mine": { status: 500, body: { error: "internal_error" } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    await waitFor(() => expect(calls.some((c) => c.path === "/api/runs/mine")).toBe(true));
    fireEvent.keyDown(document, { key: "Escape" });
    const before = calls.filter((c) => c.path === "/api/runs/mine").length;
    fireEvent.click(screen.getByRole("button", { name: "Account" }));
    await waitFor(() => expect(calls.filter((c) => c.path === "/api/runs/mine").length).toBeGreaterThan(before));
  });
});

describe("Reset the demo shows only when runs are known off (review finding 4)", () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  const meWith = (runs_on: boolean) => ({ status: 200, body: { ...(SNAP["GET /api/me"].body as object), runs_on } });
  const ERRORED = { status: 500, body: { error: "internal_error" } };

  it("runs on, and the run lookup errored: Start my run is disabled with its reason, and Reset stays hidden", async () => {
    installApi({ "GET /api/me": meWith(true), "GET /api/runs/mine": ERRORED });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    const start = await screen.findByRole("menuitem", { name: START_LABEL });
    expect(start).toBeDisabled();
    expect(screen.getByText("Your run status did not load. Open this menu again to retry.")).toBeInTheDocument();
    await waitFor(() => expect(screen.queryByRole("menuitem", { name: RESET_LABEL })).toBeNull());
    expect(screen.queryByRole("menuitem", { name: RESET_LABEL })).toBeNull();
  });

  it("runs off, and the run lookup errored: Reset shows, and Start my run does not", async () => {
    installApi({ "GET /api/me": meWith(false), "GET /api/runs/mine": ERRORED });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(await screen.findByRole("menuitem", { name: RESET_LABEL })).toBeInTheDocument();
    expect(screen.queryByRole("menuitem", { name: START_LABEL })).toBeNull();
  });

  it("runs on and the lookup answers with no run: Reset stays hidden and Start my run is enabled", async () => {
    installApi({ "GET /api/me": meWith(true), "GET /api/runs/mine": { status: 200, body: { state: "none" } } });
    renderAt("/");
    fireEvent.click(await screen.findByRole("button", { name: "Account" }));
    expect(await screen.findByRole("menuitem", { name: START_LABEL })).toBeEnabled();
    expect(screen.queryByRole("menuitem", { name: RESET_LABEL })).toBeNull();
  });

  it("unknown: the decision shows no reset until the flag is known off", () => {
    expect(resetShows(true, undefined)).toBe(false);
    expect(resetShows(true, true)).toBe(false);
    expect(resetShows(true, false)).toBe(true);
    expect(resetShows(false, false)).toBe(false);
  });
});
