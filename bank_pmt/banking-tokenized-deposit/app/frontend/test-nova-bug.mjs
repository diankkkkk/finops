import { chromium } from 'playwright';

const BUG_TEST_URL = 'http://127.0.0.1:8011/aml';

(async () => {
  const browser = await chromium.launch();
  const page = await browser.newPage();

  // Collect all console messages
  const consoleLogs = [];
  page.on('console', (msg) => {
    consoleLogs.push({
      type: msg.type(),
      text: msg.text(),
      location: msg.location(),
    });
  });

  try {
    console.log('Opening page:', BUG_TEST_URL);
    await page.goto(BUG_TEST_URL, { waitUntil: 'networkidle' });

    // Wait for the alert queue table
    await page.waitForSelector('[role="table"], table', { timeout: 5000 });
    console.log('✓ Alert queue table loaded');

    // Take initial screenshot
    await page.screenshot({ path: 'initial-state.png', fullPage: true });
    console.log('✓ Screenshot: initial-state.png');

    // Find Nova Shipping Ltd row - it should be CRITICAL (top row)
    const novaRow = await page.locator('text=Nova Shipping Ltd').first();
    if (!novaRow) {
      console.log('✗ Could not find Nova Shipping Ltd row');
      process.exit(1);
    }

    console.log('✓ Found Nova Shipping Ltd row');

    // Clear console logs before click
    consoleLogs.length = 0;

    // Click the Nova row
    console.log('Clicking Nova Shipping Ltd row...');
    await novaRow.click();

    // Wait a moment for rendering
    await page.waitForTimeout(1000);

    // Take screenshot after clicking Nova
    await page.screenshot({ path: 'after-nova-click.png', fullPage: true });
    console.log('✓ Screenshot: after-nova-click.png');

    // Check for detail panel
    const detailPanel = await page.locator('[class*="detail"], [class*="panel"], [class*="card"]').filter({ hasText: 'Critical alert' });
    const hasDetailPanel = await detailPanel.count() > 0;

    console.log('\n=== NOVA SHIPPING LTD RESULT ===');
    console.log(`Detail panel renders: ${hasDetailPanel ? 'YES' : 'NO'}`);

    // Print console errors/warnings from Nova click
    const errors = consoleLogs.filter(log => log.type === 'error' || log.type === 'warning');
    if (errors.length > 0) {
      console.log('\nConsole errors/warnings when clicking Nova:');
      errors.forEach((err) => {
        console.log(`  [${err.type}] ${err.text}`);
      });
    } else {
      console.log('No console errors/warnings');
    }

    // Now test with a different row - find first non-Nova row
    console.log('\n=== TESTING NON-NOVA ROW ===');
    const allRows = await page.locator('[role="row"], tr').all();
    let nonNovaRow = null;

    for (const row of allRows) {
      const text = await row.textContent();
      if (text && !text.includes('Nova Shipping')) {
        nonNovaRow = row;
        break;
      }
    }

    if (nonNovaRow) {
      consoleLogs.length = 0;
      const rowText = await nonNovaRow.textContent();
      console.log(`Clicking row: ${rowText.substring(0, 50)}...`);

      await nonNovaRow.click();
      await page.waitForTimeout(1000);

      await page.screenshot({ path: 'after-other-click.png', fullPage: true });
      console.log('✓ Screenshot: after-other-click.png');

      const otherDetailPanel = await page.locator('[class*="detail"], [class*="panel"], [class*="card"]').count();
      console.log(`Detail panel renders for other row: ${otherDetailPanel > 0 ? 'YES' : 'NO'}`);

      const otherErrors = consoleLogs.filter(log => log.type === 'error' || log.type === 'warning');
      if (otherErrors.length > 0) {
        console.log('Console errors/warnings for other row:');
        otherErrors.forEach((err) => {
          console.log(`  [${err.type}] ${err.text}`);
        });
      }
    }

    // Check for React error boundary
    const errorBoundary = await page.locator('text=/Error|error boundary|something went wrong/i').first();
    if (await errorBoundary.isVisible().catch(() => false)) {
      console.log('\n✗ React error boundary detected');
      console.log('Error text:', await errorBoundary.textContent());
    }

    console.log('\n✓ Test complete');
  } catch (error) {
    console.error('✗ Test failed:', error.message);
  } finally {
    await browser.close();
  }
})();
