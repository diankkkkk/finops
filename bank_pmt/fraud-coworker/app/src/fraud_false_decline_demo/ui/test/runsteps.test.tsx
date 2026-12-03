import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";

import { SNAP, installApi, renderAt } from "./harness";

const runId = (SNAP["GET /api/agent/runs/latest"].body as { run_id: number }).run_id;
const running = SNAP["GET /api/agent/runs/steps running"];
const done = SNAP["GET /api/agent/runs/steps done"];
const stepsKey = `GET /api/agent/runs/${runId}/steps`;

describe("the agent's run, step by step", () => {
  it("shows the run's own steps in the kit LiveTrace once it finishes", async () => {
    installApi({ [stepsKey]: done });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("run-now"));
    const steps = await screen.findByTestId("run-steps");
    expect(steps.closest("[data-extension]")).toHaveAttribute("data-region", "case-workspace");
    expect(steps).toHaveAttribute("data-waiting", "false");
    expect(steps).toHaveTextContent("Read the segment results");
    expect(steps).toHaveTextContent("Every step comes from the run's output");
    expect(steps.querySelectorAll('[data-phase="done"]').length).toBeGreaterThan(0);
  });

  it("says plainly that the steps arrive when the run ends, instead of guessing", async () => {
    installApi({ [stepsKey]: running });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("run-now"));
    const steps = await screen.findByTestId("run-steps");
    expect(steps).toHaveAttribute("data-waiting", "true");
    expect(steps).toHaveTextContent("Steps appear when the run finishes");
    expect(steps.querySelectorAll('[data-phase="done"]').length).toBe(0);
  });

  it("shows a halt when the run stopped, with routing unchanged", async () => {
    const halted = { status: 200, body: { ...(running.body as object), halted: true, state: "failed", halt_reason: "The model call failed." } };
    installApi({ [stepsKey]: halted });
    renderAt("/proposals");
    await userEvent.click(await screen.findByTestId("run-now"));
    const steps = await screen.findByTestId("run-steps");
    expect(within(steps).getByText(/The model call failed\. Nothing was proposed and routing is unchanged\./)).toBeInTheDocument();
  });
});
