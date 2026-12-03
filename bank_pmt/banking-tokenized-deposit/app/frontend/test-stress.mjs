import { chromium } from 'playwright';

const BUG_TEST_URL = 'http://127.0.0.1:8011/aml';

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();

  const consoleLogs = [];
  page.on('console', (msg) => {
    if (msg.type() === 'error') {
      consoleLogs.push({
        type: msg.type(),
        text: msg.text(),
        location: msg.location(),
      });
    }
  });

  page.on('pageerror', (error) => {
    consoleLogs.push({
      type: 'error',
      text: error.message,
      stack: error.stack,
    });
  });

  try {
    console.log('Opening page:', BUG_TEST_URL);
    await page.goto(BUG_TEST_URL, { waitUntil: 'networkidle' });

    await page.waitForSelector('[role="table"], table', { timeout: 5000 });
    console.log('✓ Page loaded\n');

    // Get all alert rows
    const allRows = await page.locator('table tbody tr').all();
    console.log(`✓ Found ${allRows.length} alert rows`);

    // Rapidly click through rows
    console.log('\n>>> STRESS TEST: Rapid row clicking (3x each)');

    for (let round = 0; round < 3; round++) {
      console.log(`\nRound ${round + 1}:`);
      for (let i = 0; i < Math.min(5, allRows.length); i++) {
        const row = allRows[i];
        const customerCell = await row.locator('td').nth(1);
        const customerName = await customerCell.textContent();

        await row.click();
        await page.waitForTimeout(300); // Quick delay between clicks

        // Check if detail panel is showing correct customer
        const detailTitle = await page.locator(`text=Critical alert — ${customerName?.trim()}`).first();
        const isVisible = await detailTitle.isVisible().catch(() => false);

        if (isVisible) {
          process.stdout.write('✓');
        } else {
          process.stdout.write('✗');
        }

        // Check console
        if (consoleLogs.length > 0) {
          process.stdout.write(`(E:${consoleLogs.length})`);
        }
      }
    }

    console.log('\n\n>>> FINAL RESULT');
    if (consoleLogs.length === 0) {
      console.log('✓ NO CONSOLE ERRORS during stress test');
    } else {
      console.log(`✗ ${consoleLogs.length} CONSOLE ERRORS detected:`);
      consoleLogs.slice(0, 3).forEach(log => {
        console.log(`  [${log.type}] ${log.text?.substring(0, 100)}`);
      });
      if (consoleLogs.length > 3) {
        console.log(`  ... and ${consoleLogs.length - 3} more`);
      }
    }

    await page.screenshot({ path: 'stress-test-final.png', fullPage: true });
    console.log('✓ Screenshot: stress-test-final.png');

  } catch (error) {
    console.error('✗ Test failed:', error.message);
  } finally {
    await browser.close();
  }
})();
