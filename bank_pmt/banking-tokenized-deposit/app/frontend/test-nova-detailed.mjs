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
    });
  });

  try {
    console.log('Opening page:', BUG_TEST_URL);
    await page.goto(BUG_TEST_URL, { waitUntil: 'networkidle' });

    // Wait for the alert queue table
    await page.waitForSelector('[role="table"], table', { timeout: 5000 });
    console.log('✓ Alert queue table loaded\n');

    // Click Nova Shipping Ltd
    const novaRow = await page.locator('text=Nova Shipping Ltd').first();
    console.log('>>> CLICKING NOVA SHIPPING LTD');
    await novaRow.click();
    await page.waitForTimeout(500);

    // Get the displayed customer name in the detail panel
    const novaDetailTitle = await page.locator('text=Critical alert — Nova Shipping Ltd').first();
    const novaDetailVisible = await novaDetailTitle.isVisible().catch(() => false);

    console.log(`(a) Nova's detail renders: ${novaDetailVisible ? 'YES' : 'NO'}`);

    // Capture console errors
    const novaErrors = consoleLogs.filter(log => log.type === 'error');
    if (novaErrors.length > 0) {
      console.log(`(b) Console errors when clicking Nova:`);
      novaErrors.forEach(err => console.log(`    [ERROR] ${err.text}`));
    } else {
      console.log(`(b) Console errors: NONE`);
    }

    // Take screenshot
    await page.screenshot({ path: 'nova-detail.png', fullPage: true });

    // Now find and click a different row
    console.log('\n>>> CLICKING DIFFERENT ROW');
    const allRows = await page.locator('[role="row"], tr').all();
    let otherRow = null;
    let otherCustomerName = null;

    for (const row of allRows) {
      const text = await row.textContent();
      if (text && !text.includes('Nova Shipping') && text.includes('Corp')) {
        otherRow = row;
        // Extract customer name from row
        const cells = await row.locator('td, [role="cell"]').all();
        if (cells.length > 1) {
          otherCustomerName = await cells[1].textContent();
        }
        break;
      }
    }

    if (otherRow && otherCustomerName) {
      consoleLogs.length = 0; // Reset console logs
      console.log(`Clicking: ${otherCustomerName.trim()}`);

      await otherRow.click();
      await page.waitForTimeout(500);

      // Check what detail is now displayed
      const otherDetailTitle = await page.locator(`text=Critical alert — ${otherCustomerName.trim()}`).first();
      const otherDetailVisible = await otherDetailTitle.isVisible().catch(() => false);

      if (otherDetailVisible) {
        console.log(`(c) Non-Nova row's detail renders: YES (${otherCustomerName.trim()})`);
      } else {
        // Check if Nova detail is still showing
        const stillNovaDetail = await page.locator('text=Critical alert — Nova Shipping Ltd').first();
        const stillNovaVisible = await stillNovaDetail.isVisible().catch(() => false);

        if (stillNovaVisible) {
          console.log(`(c) Non-Nova row's detail renders: NO (still showing Nova detail - BUG!)`);
        } else {
          console.log(`(c) Non-Nova row's detail renders: UNCLEAR`);
        }
      }

      // Capture console errors for other row click
      const otherErrors = consoleLogs.filter(log => log.type === 'error');
      if (otherErrors.length > 0) {
        console.log(`Other row errors:`);
        otherErrors.forEach(err => console.log(`    [ERROR] ${err.text}`));
      }

      await page.screenshot({ path: 'other-detail.png', fullPage: true });
    }

    // Check for error boundary text
    const errorText = await page.locator('text=/Error|error boundary|something went wrong/i').first();
    const errorVisible = await errorText.isVisible().catch(() => false);

    if (errorVisible) {
      console.log(`\n(d) React error boundary: YES`);
      console.log(`    Text: ${await errorText.textContent()}`);
    } else {
      console.log(`\n(d) React error boundary: NO`);
    }

    console.log('\n✓ Test complete');
  } catch (error) {
    console.error('✗ Test failed:', error.message);
  } finally {
    await browser.close();
  }
})();
