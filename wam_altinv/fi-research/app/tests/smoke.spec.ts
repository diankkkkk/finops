import { test, expect } from '@playwright/test';
import { writeFileSync, mkdirSync } from 'node:fs';
import { join } from 'node:path';

// FI Research Intelligence — smoke test over the home + 4 screens.
const SCREENS = [
  { path: '/', heading: 'Fixed Income Research Intelligence' },
  { path: '/research', heading: 'Research Accelerator' },
  { path: '/sentinel', heading: 'Strategy Sentinel' },
  { path: '/altsig', heading: 'Alternative Signal Engine' },
  { path: '/construction', heading: 'Portfolio Construction Agent' },
];

let testArtifactsDir: string;
let consoleLogs: string[] = [];
let consoleErrors: string[] = [];
let pageErrors: string[] = [];
let failedRequests: string[] = [];

test('smoke test - home page loads with use-case cards', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Fixed Income Research Intelligence' })).toBeVisible();
  for (const name of ['Research Accelerator', 'Strategy Sentinel', 'Alternative Signal Engine', 'Portfolio Construction Agent']) {
    await expect(page.getByRole('heading', { name }).first()).toBeVisible();
  }
});

for (const s of SCREENS.slice(1)) {
  test(`smoke test - ${s.heading} page loads`, async ({ page }) => {
    await page.goto(s.path);
    await expect(page.getByRole('heading', { name: s.heading }).first()).toBeVisible();
  });
}

// ── Lifecycle hooks (capture console/page errors + screenshots) ──────────────

test.beforeEach(async ({ page }) => {
  consoleLogs = [];
  consoleErrors = [];
  pageErrors = [];
  failedRequests = [];

  testArtifactsDir = join(process.cwd(), '.smoke-test');
  mkdirSync(testArtifactsDir, { recursive: true });

  page.on('console', (msg) => {
    const type = msg.type();
    const text = msg.text();
    if (!text.trim() || /^%[osd]$/.test(text.trim())) return;
    const location = msg.location();
    const locationStr = location.url ? ` at ${location.url}:${location.lineNumber}:${location.columnNumber}` : '';
    consoleLogs.push(`[${type}] ${text}${locationStr}`);
    if (type === 'error') consoleErrors.push(`${text}${locationStr}`);
  });

  page.on('pageerror', (error) => {
    pageErrors.push(`Page error: ${error.message}\nStack: ${error.stack || 'No stack trace available'}`);
  });

  page.on('requestfailed', (request) => {
    failedRequests.push(`Failed request: ${request.url()} - ${request.failure()?.errorText}`);
  });
});

test.afterEach(async ({ page }, testInfo) => {
  const testName = testInfo.title.replace(/ /g, '-').toLowerCase();
  const screenshotPath = join(testArtifactsDir, `${testName}-app-screenshot.png`);
  await page.screenshot({ path: screenshotPath, fullPage: true });

  const logsPath = join(testArtifactsDir, `${testName}-console-logs.txt`);
  writeFileSync(
    logsPath,
    [
      '=== Console Logs ===',
      ...consoleLogs,
      '\n=== Console Errors ===',
      ...consoleErrors,
      '\n=== Page Errors ===',
      ...pageErrors,
      '\n=== Failed Requests ===',
      ...failedRequests,
    ].join('\n'),
    'utf-8',
  );

  await page.close();
});
