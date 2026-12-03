const { test, expect } = require("@playwright/test");

const appUrl = process.env.AFC_DEMO_APP_URL;
const token = process.env.AFC_DEMO_TOKEN;
const insightsUrl = process.env.AFC_INSIGHTS_URL;

test.use({
  viewport: { width: 1920, height: 1080 },
  extraHTTPHeaders: { Authorization: `Bearer ${token}` },
});

async function openMonitoringCase(page) {
  await expect(page.getByRole("heading", { name: "Alerts requiring review." })).toBeVisible();
  await expect(page.locator("#monitoring-queue")).not.toContainText("Walter");
  await page.locator("#queue-rows tr.active-case").click();
}

test("monitoring reveals the cross-entity alert inside the onboarding app", async ({ page }) => {
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(`${appUrl.replace(/\/$/, "")}/monitoring/`);
  await openMonitoringCase(page);
  await expect(page.getByText("WHY ALERT MON-2026-24176 FIRED", { exact: true })).toBeVisible();
  await expect(page.locator(".account-grid")).toContainText("HIGHEST SCORE / THRESHOLD");
  await expect(page.locator(".account-grid").getByText("BELOW THRESHOLD", { exact: true })).toHaveCount(2);
  await expect(page.locator(".account-grid").getByText("NEAR THRESHOLD", { exact: true })).toHaveCount(1);
  await expect(page.locator(".case-meta")).toContainText("Alert 1 of 47");
  await expect(page.locator(".case-meta")).toContainText("SAR clock");
  await expect(page.locator(".case-meta")).toContainText("Day 4 of 30");
  await expect(page.locator(".profile-mismatch")).toContainText("$412,000");
  await expect(page.locator(".profile-mismatch")).toContainText("749%");
  await expect(page.locator(".account-grid")).not.toContainText("Ice Station Zebra Associates");
  await expect(page.locator(".account-grid .account")).toHaveCount(3);
  const accountGridLayout = await page.locator(".account-grid").evaluate((grid) => ({
    gridWidth: grid.getBoundingClientRect().width,
    canvasWidth: document.querySelector("main").getBoundingClientRect().width,
  }));
  expect(accountGridLayout.gridWidth).toBeGreaterThan(accountGridLayout.canvasWidth - 80);
  await expect(page.locator(".account-grid")).toContainText("Blue Sky Trust");
  await expect(page.locator(".account-grid")).toContainText("14 Mar 2009");
  await expect(page.locator(".account-grid")).toContainText("05 Feb 2026");
  await expect(page.locator(".account-grid")).toContainText("26 May 2026");
  await expect(page.locator(".external-summary")).toContainText("Passed through 98.7%");
  await expect(page.locator("#cash-txns tbody tr")).toHaveCount(23);
  await expect(page.locator("#graph")).toContainText("$13,548/wk");
  await expect(page.locator(".reason-tag")).toHaveCount(3);
  await expect(page.locator(".review-period")).toContainText("23");
  await expect(page.locator(".review-period")).toContainText("within 4% below $10,000");
  await expect(page.locator(".bridge-card")).toContainText("BUS-2207");
  await expect(page.locator(".bridge-card")).toContainText("BUS-0417");
  await expect(page.locator(".external-summary")).toContainText("GOODMAN, Saul");
  await expect(page.locator(".external-summary")).toContainText("Incorporated 4 May 2026");
  await expect(page.locator(".external-summary")).toContainText("112 days before first credit");
  await expect(page.locator(".model-governance")).toContainText("TM-014 · mapped typology TYP-042");
  await expect(page.locator(".bridge-card")).toContainText("BUS-0417 ↔ PERS-8841 ↔ BUS-2207");
  await expect(page.locator(".bridge-card")).not.toContainText("also present on");
  await expect(page.locator(".bridge-card")).not.toContainText("Beneficial owner");
  await expect(page.locator(".flow-node")).toHaveCount(3);
  await expect(page.locator(".flow-edge")).toHaveCount(3);
  await page.locator(".flow-hit").first().click();
  await expect(page.locator(".payment-scroll tbody tr")).toHaveCount(38);
  await expect(page.locator("#flow-detail")).toContainText("All 38 payments in this flow.");
  await expect(page.locator(".decision-actions button")).toHaveCount(5);
  await expect(page.locator(".decision-actions")).not.toContainText("SAR referral");
  expect(pageErrors).toEqual([]);
  await page.screenshot({ path: "/tmp/afc-monitoring-relationship.png", fullPage: true });
});

test("Insights routes to the native AI/BI dashboard and hides the legacy view", async ({ page }) => {
  await page.goto(appUrl);
  await expect(page.locator("#insights-nav")).toBeHidden();
  const link = page.locator("#insights-2-nav");
  await expect(link).toHaveText("Insights");
  await expect(link).toBeVisible();
  await link.click();
  await expect(page.locator("#insights-2-screen")).toHaveClass(/active/);
  await expect(page.locator("#insights-2-app")).toHaveAttribute("src", "/insights-2");
  const response = await page.request.get(`${appUrl.replace(/\/$/, "")}/insights-2`, {
    maxRedirects: 0,
  });
  expect(response.status()).toBe(307);
  expect(response.headers().location).toContain("/embed/dashboardsv3/");
  expect(response.headers().location).toContain("?o=");
  expect(response.headers().location).toMatch(/^https:\/\//);
});

test("native Insights dashboard renders every page without visualization failures", async ({ page }) => {
  test.setTimeout(120000);
  await page.goto(insightsUrl);
  const dashboard = page;
  await expect(dashboard.getByText("Operations", { exact: true }).first()).toBeVisible({ timeout: 60000 });
  for (const tab of ["Operations", "MLRO", "Audit"]) {
    await dashboard.getByText(tab, { exact: true }).first().click();
    await expect(dashboard.getByText("Unable to render visualization.")).toHaveCount(0, { timeout: 60000 });
    await expect(dashboard.getByText("No data")).toHaveCount(0);
    await expect(dashboard.getByText("Organisation", { exact: true }).first()).toBeVisible();
    await expect(dashboard.getByText("Regulatory", { exact: true }).first()).toBeVisible();
    await expect(dashboard.getByText("Time", { exact: true }).first()).toBeVisible();
    await expect(dashboard.getByText("Product / channel", { exact: true }).first()).toBeVisible();
    await expect(dashboard.getByText("Customer risk", { exact: true }).first()).toBeVisible();
    await expect(dashboard.getByText("Typology", { exact: true }).first()).toBeVisible();
    await expect(dashboard.getByText("Case stage", { exact: true }).first()).toBeVisible();
    await page.screenshot({ path: `/tmp/afc-insights-${tab.toLowerCase()}.png`, fullPage: true });
  }
});

test("monitoring first draft makes no API calls", async ({ page }) => {
  const apiRequests = [];
  page.on("request", (request) => {
    if (request.url().includes("/monitoring/api/")) apiRequests.push(request.url());
  });
  await page.goto(`${appUrl.replace(/\/$/, "")}/monitoring/`);
  await openMonitoringCase(page);
  await page.locator(".flow-hit").first().click();
  await page.locator("#analyst-note").fill("Relationship activity requires enhanced review.");
  await page.getByRole("button", { name: "Escalate to L2" }).click();
  await expect(page.locator("#decision-status")).toHaveText("Escalated to L2 Investigation / EDD");
  await expect(page.locator("#decision-status")).not.toContainText("Mock action");
  await expect(page.locator("#investigation-handoff")).toContainText("MON-2026-24176 → CASE-2026-04417");
  expect(apiRequests).toEqual([]);
});

test("monitoring escalation opens its mapped investigation in the suite", async ({ page }) => {
  await page.goto(appUrl);
  await page.getByText("Monitoring", { exact: true }).click();
  const monitoring = page.frameLocator("#monitoring-app");
  await monitoring.locator("#queue-rows tr.active-case").click();
  await monitoring.locator("#analyst-note").fill("Relationship activity requires enhanced review.");
  await monitoring.getByRole("button", { name: "Escalate to L2" }).click();
  await expect(monitoring.locator("#investigation-handoff")).toContainText("MON-2026-24176 → CASE-2026-04417");
  await monitoring.getByRole("button", { name: "Open investigation →" }).click();
  await expect(page.locator("#investigations-nav")).toHaveClass(/active/);
  await expect(page.locator('[data-lifecycle-stage="investigate"]')).toHaveClass(/current/);
});

test("monitoring requires a rationale and records a local audit action", async ({ page }) => {
  await page.goto(`${appUrl.replace(/\/$/, "")}/monitoring/`);
  await openMonitoringCase(page);
  await page.getByRole("button", { name: "Escalate to L2" }).click();
  await expect(page.locator("#decision-status")).toContainText("rationale is required");
  await page.locator("#analyst-note").fill("Verified circular movement across controlled entities.");
  await page.getByRole("button", { name: "Escalate to L2" }).click();
  await expect(page.locator("#audit-log .new")).toContainText("Escalated to L2 Investigation / EDD");
});

test("Investigations uses the suite banner and Bart's latest case workbench", async ({ page }) => {
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(appUrl);
  const onboardingBanner = await page.locator("#suite-lifecycle").evaluate((element) => ({
    height: element.getBoundingClientRect().height,
    stageFont: getComputedStyle(element.querySelector(".lifecycle-stage.current span")).font,
  }));
  await page.getByText("Investigations", { exact: true }).click();
  await expect(page.locator("#suite-lifecycle")).toBeVisible();
  const investigationBanner = await page.locator("#suite-lifecycle").evaluate((element) => ({
    height: element.getBoundingClientRect().height,
    stageFont: getComputedStyle(element.querySelector(".lifecycle-stage.current span")).font,
  }));
  expect(investigationBanner).toEqual(onboardingBanner);
  await expect(page.locator("#suite-lifecycle .lifecycle-subject")).toHaveCount(0);
  await expect(page.locator("#suite-lifecycle .lifecycle-day")).toHaveCount(0);
  await expect(page.locator('[data-lifecycle-stage="investigate"]')).toHaveClass(/current/);
  const investigation = page.frameLocator("#investigations-app");
  await expect(investigation.locator(".app-top")).toBeHidden();
  await expect(investigation.locator(".rail")).toBeHidden();
  await expect(investigation.getByRole("heading", { name: "Your backlog." })).toBeVisible();
  await investigation.locator('#wl-rows tr[data-cid="CASE-2026-04417"]').click();
  await expect(investigation.locator("#subject-banner")).toContainText("Walter Hartwell White");
  await expect(investigation.locator("#subject-banner .sb-acct")).toHaveCount(3);
  await expect(investigation.locator("#checks-grid .chk")).toHaveCount(10);
  await expect(investigation.getByRole("button", { name: "Decision trace" })).toHaveCount(0);
  await expect(investigation.locator("#risk-card")).toContainText("Calculated during investigation");
  await expect(investigation.locator("#risk-inherent-row")).toBeHidden();
  await expect(investigation.locator("#risk-controls-row")).toBeHidden();
  const runStatusBox = await investigation.locator("#run-chip").boundingBox();
  const runButtonBox = await investigation.locator("#run-btn").boundingBox();
  expect(Math.abs(runStatusBox.y - runButtonBox.y)).toBeLessThan(8);
  expect(runStatusBox.x).toBeLessThan(runButtonBox.x);
  expect(pageErrors).toEqual([]);
  await page.screenshot({ path: "/tmp/afc-investigations-latest.png", fullPage: true });
});

test("personal journey is the only journey visible before narrative advance", async ({ page }) => {
  await page.goto(appUrl);
  await page.evaluate(() => localStorage.removeItem("afcDemoRun"));
  await page.reload();
  await expect(page.locator('#customer-view [data-lane="personal"]')).toBeVisible();
  await expect(page.locator('#operations-view [data-lane="personal"]')).toBeVisible();
  await expect(page.locator('#customer-view [data-lane="business"]')).toBeHidden();
  await expect(page.locator('#customer-view [data-lane="charity"]')).toBeHidden();
  await expect(page.locator(".narrative-rail")).toHaveAttribute("data-active-lane", "personal");
  await page.screenshot({
    path: "/tmp/afc-application-forms.png",
    fullPage: true,
  });
});

test("an operator can cancel a stuck onboarding run and immediately start over", async ({ page }) => {
  await page.goto(appUrl);
  await page.evaluate(() => localStorage.removeItem("afcDemoRun"));
  await page.reload();
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.getByRole("button", { name: "Cancel run", exact: true })).toBeEnabled({ timeout: 30000 });
  await page.getByRole("button", { name: "Cancel run", exact: true }).click();
  await expect(page.getByRole("button", { name: "Start over", exact: true })).toBeEnabled({ timeout: 30000 });
  await expect(page.locator("#run-message")).toContainText("Onboarding cancelled");
});

test("Agent Ledger opens Cases directly without nested navigation", async ({
  page,
}) => {
  await page.goto(appUrl);
  await page.getByRole("link", { name: "Agent Ledger" }).click();
  const ledger = page.frameLocator("#ledger-app");
  await expect(
    ledger.getByText("Every agent decision, traced and shelved.", { exact: true }),
  ).toHaveCount(0);
  await expect(ledger.getByRole("button", { name: "Ask Genie" })).toBeVisible();
  await expect(ledger.getByText("Investigate with Genie", { exact: true })).toBeHidden();
  await expect(ledger.getByText("Settings", { exact: true })).toBeHidden();
  await expect(ledger.getByText("Cases", { exact: true })).toBeHidden();
  await page.screenshot({ path: "/tmp/afc-ledger-cases-direct.png", fullPage: true });
});

test("hosted modules fill the suite canvas without page-level horizontal overflow", async ({ page }) => {
  await page.goto(appUrl);
  for (const [nav, frameSelector, contentSelector] of [
    ["Monitoring", "#monitoring-app", ".monitoring-queue"],
    ["Investigations", "#investigations-app", "#view-worklist"],
    ["Disclosure", "#investigations-app", ".wrap"],
    ["Agent Ledger", "#ledger-app", "main > div"],
  ]) {
    await page.getByText(nav, { exact: true }).click();
    const frame = page.frameLocator(frameSelector);
    await expect(frame.locator(contentSelector).first()).toBeVisible();
    const layout = await frame.locator("body").evaluate((body, selector) => {
      const content = document.querySelector(selector);
      return {
        viewport: document.documentElement.clientWidth,
        scroll: document.documentElement.scrollWidth,
        contentWidth: content?.getBoundingClientRect().width || 0,
      };
    }, contentSelector);
    expect(layout.scroll).toBeLessThanOrEqual(layout.viewport + 1);
    expect(layout.contentWidth).toBeGreaterThan(layout.viewport - 80);
  }
});

test("Disclosure is a fully static presentation flow", async ({ page }) => {
  const reportingRequests = [];
  page.on("request", (request) => {
    if (request.url().includes("/api/reporting/")) reportingRequests.push(request.url());
  });
  await page.goto(appUrl);
  await page.getByRole("link", { name: "Disclosure", exact: true }).click();
  const module = page.frameLocator("#investigations-app");
  await expect(module.locator("#rep-chain-status")).toHaveText("AWAITING QA REVIEW");
  const sar = module.locator(".sar-paper");
  await expect(sar).toContainText("MON-2026-24176");
  await expect(sar).toContainText("PERS-8841 · BUS-2207 · BUS-0417");
  await expect(sar).toContainText("20 May–24 Aug 2026");
  await expect(sar).toContainText("$361,774 circular transfers");
  await expect(sar).toContainText("$184,470 cash deposits");
  await expect(sar).toContainText("$546,244 reported activity");
  await expect(sar).toContainText("96 transfers totalling $361,774");
  await expect(sar).toContainText("NPO-0417 · Blue Sky Trust · no contributing activity");
  await expect(sar).not.toContainText("Twenty-three were within 4%");
  await expect(sar).not.toContainText("$1,247,830");
  await expect(module.locator(".rep-step")).toHaveCount(2);
  await expect(module.locator(".rep-connector")).toHaveCount(1);
  const initialDiagram = await module.locator("#rep-swimlane svg").evaluate((svg) => ({
    height: svg.viewBox.baseVal.height,
    nodeHeights: [...svg.querySelectorAll(".rep-step rect")].map((node) => Number(node.getAttribute("height"))),
    connectorPaths: [...svg.querySelectorAll(".rep-connector")].map((path) => path.getAttribute("d")),
  }));
  expect(initialDiagram.height).toBeLessThanOrEqual(190);
  expect(initialDiagram.nodeHeights.every((height) => height <= 28)).toBe(true);
  expect(initialDiagram.connectorPaths.every((path) => !/[CQ]/.test(path))).toBe(true);
  const documentWidth = await sar.evaluate((element) => element.getBoundingClientRect().width);
  expect(documentWidth).toBeLessThanOrEqual(1121);
  await expect(module.locator("#rep-external-event")).toBeHidden();
  await expect(module.locator("#rep-letter-card")).toBeHidden();
  await expect(module.getByText("Law-enforcement instruction", { exact: true })).toBeHidden();
  await expect(module.getByText("NOT RECEIVED", { exact: true })).toBeHidden();
  await expect(module.locator("#rep-open-outcome")).toBeHidden();
  await module.locator("#rep-committee-btn").click();
  await expect(module.locator("#rep-chain-status")).toHaveText("AWAITING COMMITTEE");
  await expect(module.locator("#rep-letter-card")).toBeHidden();
  await module.locator("#rep-committee-btn").click();
  await expect(module.locator("#rep-chain-status")).toHaveText("APPROVED TO FILE");
  await expect(module.locator("#rep-letter-card")).toBeHidden();
  await module.locator("#rep-committee-btn").click();
  await expect(module.locator("#rep-chain-status")).toHaveText("SAR FILED · EXIT IN PROGRESS");
  await expect(module.locator("#rep-stg-file")).toHaveClass(/now/);
  await expect(module.locator("#rep-stg-exit")).not.toHaveClass(/now/);
  await expect(module.locator(".rep-step")).toHaveCount(5);
  await expect(module.locator(".rep-step.awaiting")).toContainText("Exit relationship");
  await expect(module.locator("#rep-committee-btn")).toBeHidden();
  await expect(module.locator("#rep-external-event")).toBeHidden();
  await expect(module.locator("#rep-letter-card")).toBeHidden();
  await expect(module.getByRole("button", { name: "Receive DEA letter" })).toHaveCount(0);
  await expect(module.locator("#rep-chain-status")).toHaveText("KEEP-OPEN RECEIVED", { timeout: 4000 });
  await expect(module.locator("#rep-letter-card")).toBeVisible();
  await expect(module.locator("#rep-external-event")).toContainText("Arrived while the approved customer-exit process was in progress");
  await expect(module.locator(".rep-step.complete").nth(4)).toContainText("Keep-open letter");
  await module.locator("#rep-committee-btn").click();
  await expect(module.locator("#rep-chain-status")).toHaveText("EXIT HALTED");
  await expect(module.locator("#rep-stg-file")).toHaveClass(/done/);
  await expect(module.locator("#rep-stg-file")).not.toHaveClass(/now/);
  await expect(module.locator("#rep-stg-exit")).toHaveClass(/now/);
  await expect(module.locator("#rep-open-outcome")).toContainText("ACCOUNT RELATIONSHIP REMAINS OPEN");
  await expect(module.locator("#rep-open-outcome")).toContainText("EDD PENDING");
  await expect(module.locator("#rep-open-outcome")).toContainText("WATCHLIST PENDING");
  await module.locator("#rep-committee-btn").click();
  await expect(module.locator("#rep-chain-status")).toHaveText("ONGOING EDD · WATCHLISTED");
  await expect(module.locator(".rep-step.complete")).toHaveCount(7);
  await expect(module.locator("#rep-letter")).toContainText("Hank Schrader");
  await expect(module.locator("#rep-letter")).toContainText("NM-26-0819");
  await expect(module.locator("#rep-letter")).toContainText("4 December 2026");
  await expect(module.locator("#rep-letter")).toContainText("The decision whether to maintain an account remains with the bank");
  await expect(module.locator("#rep-exit")).toHaveText("HALTED");
  await expect(module.locator("#rep-account")).toHaveText("OPEN");
  await expect(module.locator("#rep-edd")).toHaveText("CONTINUAL");
  await expect(module.locator("#rep-open-outcome")).toContainText("ACCOUNT RELATIONSHIP REMAINS OPEN");
  await expect(module.locator("#rep-open-outcome")).toContainText("CONTINUAL EDD");
  await expect(module.locator("#rep-open-outcome")).toContainText("WATCHLISTED");
  expect(reportingRequests).toEqual([]);
});

test("approved investigation explicitly prepares the SAR and opens Disclosure", async ({ page }) => {
  await page.goto(`${appUrl.replace(/\/$/, "")}/investigations/?embedded=0`);
  await page.evaluate(() => {
    document.getElementById("view-worklist").style.display = "none";
    document.getElementById("view-case").style.display = "";
    renderDecision({ details: { recommendation: "file_sar" } });
  });
  await expect(page.getByRole("button", { name: /Prepare SAR/ })).toBeVisible();
  await page.getByRole("button", { name: /Prepare SAR/ }).click();
  await expect(page.locator("#mod-reporting")).toBeVisible();
  await expect(page.locator("#rep-chain-status")).toHaveText("AWAITING QA REVIEW");
  await expect(page.locator(".sar-paper")).toBeVisible();
});

test("Genie answers render safe readable formatting", async ({ page }) => {
  await page.goto(`${appUrl.replace(/\/$/, "")}/investigations/?embedded=1`);
  const rendered = await page.evaluate(() => renderGenieAnswer({
    text: "**Recommendation:** file SAR\n\n- Review the linked payments\n- Confirm `CASE-2026-04417`",
  }));
  const host = page.locator("#genie-log");
  await host.evaluate((element, html) => { element.innerHTML = html; }, rendered);
  await expect(host.locator("strong")).toHaveText("Recommendation:");
  await expect(host.locator("li")).toHaveCount(2);
  await expect(host.locator("code")).toHaveText("CASE-2026-04417");
  await expect(host).not.toContainText("**");
});

test("suite lifecycle is onboarding-only and pending modules stay in place", async ({ page }) => {
  await page.goto(appUrl);
  await expect(page.locator("#suite-lifecycle")).toBeVisible();
  const appLocation = page.url();
  await page.getByRole("link", { name: "Screening", exact: true }).click();
  expect(page.url()).toBe(appLocation);
  await page.getByText("Risk Model", { exact: true }).click();
  await expect(page.locator("#suite-lifecycle")).toBeHidden();
  await page.getByText("Agent Ledger", { exact: true }).click();
  await expect(page.locator("#suite-lifecycle")).toBeHidden();
  await page.getByText("Onboarding & KYC", { exact: true }).click();
  await expect(page.locator("#suite-lifecycle")).toBeVisible();
});

test("Risk Model case list searches the Lakebase read model", async ({ page }) => {
  await page.goto(appUrl);
  await page.getByText("Risk Model", { exact: true }).click();
  const search = page.getByLabel("Search risk cases");
  await expect(page.locator("#risk-case-list .risk-case-item")).toHaveCount(24, { timeout: 60000 });
  for (const [term, expected] of [
    ["Walter White", "Walter Hartwell White"],
    ["A1A", "A1A Car Wash LLC"],
    ["http://www.savewalterwhite.com/", "Blue Sky Trust Inc."],
    ["Ice Station", "Ice Station Zebra Associates"],
    ["BUS-0417", "Ice Station Zebra Associates"],
  ]) {
    await search.fill(term);
    await expect(page.locator("#risk-case-list")).toContainText(expected, { timeout: 30000 });
  }
});

test("Risk Model detail follows the selected case", async ({ page }) => {
  await page.goto(appUrl);
  await page.getByText("Risk Model", { exact: true }).click();
  await expect(page.locator("#risk-case-list .risk-case-item")).toHaveCount(24, { timeout: 60000 });
  for (const [caseName, profileId] of [
    ["Elena Marlowe", "SYN-PROFILE-001"],
    ["Cedar Finch Logistics LLC", "SYN-PROFILE-008"],
    ["Blue Sky Trust Inc.", null],
    ["Ice Station Zebra Associates", "STATIC-PROFILE-BUS-0417"],
  ]) {
    await page.getByRole("button", { name: new RegExp(caseName) }).click();
    await expect(page.locator("#risk-selected-case h2")).toHaveText(caseName);
    await expect(page.locator("#risk-explanation h2")).toHaveText(caseName);
    if (profileId) await expect(page.locator("#risk-explanation")).toContainText(profileId);
    if (caseName === "Ice Station Zebra Associates") {
      await expect(page.locator("#risk-rows")).toContainText("1.42");
      await expect(page.locator("#risk-rows").getByText("LOW", { exact: true })).toBeVisible();
    }
  }
  await page.screenshot({ path: "/tmp/afc-risk-case-switch.png", fullPage: true });
});

test("Agent Ledger correlates full session IDs and renders its decision graph", async ({ page }) => {
  const runId = process.env.AFC_DEMO_LEDGER_RUN_ID;
  const sessionIds = (process.env.AFC_DEMO_LEDGER_SESSION_IDS || "").split(",").filter(Boolean);
  test.skip(!runId || sessionIds.length !== 3, "A completed three-lane Ledger run is required");
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(appUrl);
  await page.getByRole("link", { name: "Agent Ledger" }).click();
  const ledger = page.frameLocator("#ledger-app");
  await expect(ledger.getByText("Every agent decision, traced and shelved.", { exact: true })).toBeVisible();
  for (const sessionId of sessionIds) {
    await expect(ledger.getByText(sessionId, { exact: true })).toBeVisible();
  }
  await expect(ledger.getByText(runId, { exact: true })).toHaveCount(3);
  await page.screenshot({ path: "/tmp/afc-ledger-correlated-cases.png", fullPage: true });
  await ledger.getByText(sessionIds[1], { exact: true }).click();
  await expect(ledger.getByRole("heading", { name: `Trace for ${sessionIds[1]}`, exact: true })).toBeVisible();
  await expect(ledger.getByText(`Run ${runId}`, { exact: true })).toBeVisible();
  await ledger.getByText("Decision Graph", { exact: true }).click();
  await page.waitForTimeout(3000);
  await expect(ledger.getByText("Something went wrong!", { exact: true })).toHaveCount(0);
  expect(pageErrors).toEqual([]);
  const expectedNodeCount = Number(process.env.AFC_DEMO_LEDGER_NODE_COUNT);
  expect(Number.isInteger(expectedNodeCount) && expectedNodeCount > 0).toBe(true);
  await expect(ledger.locator(".react-flow__node")).toHaveCount(expectedNodeCount);
  await ledger.locator(".react-flow__node").last().click();
  const evidenceQuotes = ledger.locator("blockquote");
  if (await evidenceQuotes.count()) {
    const overflow = await evidenceQuotes.evaluateAll((quotes) =>
      quotes.filter((quote) => quote.scrollWidth > quote.clientWidth + 1).length,
    );
    expect(overflow).toBe(0);
  }
  await page.screenshot({ path: "/tmp/afc-ledger-correlated-graph.png", fullPage: true });
});

test("onboarding advances sequentially while both projections remain visible", async ({
  page,
}) => {
  test.setTimeout(300000);
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  await page.goto(appUrl);
  await expect(page.getByText("NARRATIVE TIMELINE", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Run", exact: true }).click();
  await expect(page.locator('#customer-view [data-lane="personal"] .lane-status')).toHaveText(/Starting|In progress/);
  await expect(page.locator('#customer-view [data-lane="business"]')).toBeHidden();
  await expect(page.locator("#run-message")).toContainText("Live execution");
  await page.waitForTimeout(3000);
  await page.screenshot({
    path: "/tmp/afc-customer-progress.png",
    fullPage: true,
  });

  await expect(page.locator(".mobile-chat .chat-msg")).not.toHaveCount(0);
  await expect(page.locator(".mobile-chat .chat-msg").first()).toContainText(
    "Meridian’s onboarding assistant",
  );
  await expect(page.getByText("Proof of address uploaded", { exact: true })).toBeVisible({ timeout: 120000 });
  await page.getByRole("button", { name: /Fast forward to Day 34/ }).click();
  await expect(page.locator(".narrative-rail")).toHaveAttribute("data-active-lane", "business");
  await expect(page.locator('#customer-view [data-lane="business"]')).toBeVisible();
  await expect(page.locator('#operations-view [data-lane="business"]')).toBeVisible();
  await expect(page.locator(".email-preview")).toBeVisible();
  await expect(page.locator(".email-preview .email-message")).toHaveCount(2, { timeout: 120000 });
  await expect(page.locator(".business .gmail-attachments span")).toHaveCount(3);
  await expect(page.locator(".business .web-form")).toBeVisible();

  await page.waitForTimeout(1000);
  const titles = await page
    .locator("#operations-view .step strong")
    .allTextContents();
  expect(new Set(titles).size).toBe(titles.length);
  await page.screenshot({
    path: "/tmp/afc-operations-progress.png",
    fullPage: true,
  });

  await page.getByRole("button", { name: /Fast forward to Day 75/ }).click();
  await expect(page.locator(".narrative-rail")).toHaveAttribute("data-active-lane", "charity");
  await expect(page.locator('#customer-view [data-lane="charity"]')).toBeVisible();
  await expect(page.locator('#operations-view [data-lane="charity"]')).toBeVisible();
  await page.screenshot({
    path: "/tmp/afc-charity-progress.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "Cancel run", exact: true }).click();
  await expect(page.getByRole("button", { name: "Start over", exact: true })).toBeEnabled();
  expect(pageErrors).toEqual([]);
});

test("restored run renders the complete verification conversation", async ({
  page,
}) => {
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  const runId = process.env.AFC_DEMO_RUN_ID;
  test.skip(!runId, "A completed or in-progress run ID is required");
  await page.addInitScript(
    (id) => localStorage.setItem("afcDemoRun", id),
    runId,
  );
  await page.goto(appUrl);
  await expect(page.getByRole("button", { name: "Start over" })).toBeEnabled();
  await expect(page.locator(".transcript .turn")).toHaveCount(19);
  await expect(page.locator(".charity .charity-web")).toBeVisible();
  await expect(page.locator(".charity .charity-call")).toBeVisible();
  await expect(page.locator(".business .browser-content")).not.toContainText("account is ready");
  await expect(page.locator(".charity .charity-web")).not.toContainText("account is ready");
  await expect(page.locator(".call-foot")).toContainText("live speech recognition");
  await expect(page.locator(".business .email-preview .email-message")).toHaveCount(2);
  const laneTimes = await page
    .locator('[data-metric="elapsed"]')
    .allTextContents();
  expect(laneTimes.every((value) => value !== "—")).toBe(true);
  await page.screenshot({ path: "/tmp/afc-customer-call.png", fullPage: true });
  await expect(
    page.getByText(/Served endpoint afc-demo-risk-engine/).first(),
  ).toBeVisible();
  await expect(page.locator(".risk-result").first()).toContainText("TOTAL");
  const personalEvidence = page.locator('#operations-view [data-lane="personal"] .step-evidence').first();
  await expect(personalEvidence).toContainText("New Mexico driver licence");
  await expect(page.locator('img[alt="New Mexico driver licence"]').first()).toHaveAttribute(
    "src", "/api/evidence/member_identity",
  );
  await expect(personalEvidence).toBeVisible();
  await page.screenshot({
    path: "/tmp/afc-operations-complete.png",
    fullPage: true,
  });
  expect(pageErrors).toEqual([]);
});

test("charity call is transcribed live before downstream onboarding continues", async ({ page }) => {
  test.setTimeout(900000);
  await page.goto(appUrl);
  await page.evaluate(() => localStorage.removeItem("afcDemoRun"));
  await page.reload();
  await page.getByRole("button", { name: /Run|Start over/ }).click();
  await page.getByRole("button", { name: /Fast forward to Day 34/ }).click();
  await page.getByRole("button", { name: /Fast forward to Day 75/ }).click();
  await expect(page.locator(".start-call"))
    .toContainText(/Starting call|Call in progress/, { timeout: 180000 });
  await expect(page.getByRole("button", { name: "Mute" }))
    .toBeVisible({ timeout: 180000 });
  await expect(page.locator(".call-state")).toContainText(/Listening|Transcribing/, { timeout: 15000 });
  const analyseCallStep = page.locator('#operations-view [data-lane="charity"] .step-group').filter({
    has: page.getByText("Analyse verification call", { exact: true }),
  });
  await expect(analyseCallStep.locator(".call-guidance")).toBeVisible();
  await expect(page.locator('#operations-view [data-lane="charity"] > .call-guidance')).toHaveCount(0);
  await expect(analyseCallStep).not.toContainText("Updating from live transcript");
  await expect(page.locator(".transcript .turn")).not.toHaveCount(0, { timeout: 60000 });
  await expect(page.locator(".transcript")).toContainText("Meridian");
  await expect(page.locator(".transcript")).toContainText("Walter White", { timeout: 60000 });
  await expect(page.locator(".charity-web")).not.toContainText("REPRESENTATIVE:");
  await expect(page.locator(".charity-web")).not.toContainText("WALTER:");
  const playbackTime = await page.locator(".call-audio").evaluate((audio) => Number(audio.dataset.playbackSeconds));
  await page.waitForTimeout(15000);
  const laterPlaybackTime = await page.locator(".call-audio").evaluate((audio) => Number(audio.dataset.playbackSeconds));
  expect(laterPlaybackTime).toBeGreaterThan(playbackTime + 10);
  await page.getByRole("button", { name: "Mute" }).click();
  expect(await page.locator(".call-audio").evaluate((audio) => audio.muted)).toBe(true);
  await page.getByRole("button", { name: "Unmute" }).click();
  await expect(
    page.locator('#customer-view [data-lane="charity"] .customer-feed'),
  ).not.toContainText("Call transcription updated");
  await expect(page.locator(".start-call")).toHaveText("Call complete", { timeout: 240000 });
  await expect(page.getByText("Non-profit account opened", { exact: true })).toBeVisible({ timeout: 180000 });
  await expect(page.getByRole("button", { name: "Start over" })).toBeEnabled({ timeout: 180000 });
  const personalEvidence = page.locator('#operations-view [data-lane="personal"] .step-evidence').first();
  await expect(personalEvidence).toContainText("New Mexico driver licence");
  await expect(page.locator('img[alt="New Mexico driver licence"]').first()).toHaveAttribute(
    "src", "/api/evidence/member_identity",
  );
  await page.screenshot({ path: "/tmp/afc-live-charity-transcription.png", fullPage: true });
});

test("terminal run freezes elapsed time and enables rerun", async ({
  page,
}) => {
  const runId = process.env.AFC_DEMO_RUN_ID;
  test.skip(!runId, "A terminal run ID is required");
  await page.addInitScript(
    (id) => localStorage.setItem("afcDemoRun", id),
    runId,
  );
  await page.goto(appUrl);
  await expect(page.getByRole("button", { name: "Start over" })).toBeEnabled();
  await expect(page.locator("#run-message")).toContainText(
    /Agent Ledger (continues offline|ready)/,
  );
  const elapsed = await page.locator("#elapsed").textContent();
  await page.waitForTimeout(500);
  await expect(page.locator("#elapsed")).toHaveText(elapsed);
  await page.screenshot({
    path: "/tmp/afc-customer-terminal.png",
    fullPage: true,
  });
});
