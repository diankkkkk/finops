import { test } from '@playwright/test';

test('Capture All Screens', async ({ page }) => {
  console.log('Capturing all screens...\n');

  // HOME
  console.log('1. HOME');
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-01-home-desktop.png', fullPage: true });
  
  // HOME dark mode
  const darkToggle = await page.locator('[aria-label*="theme"]').first();
  if (await darkToggle.isVisible()) {
    await darkToggle.click();
    await page.waitForTimeout(300);
    await page.screenshot({ path: '/tmp/final-02-home-darkmode.png', fullPage: true });
  }

  // RESEARCH
  console.log('2. RESEARCH');
  await page.goto('/research');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-03-research-full.png', fullPage: true });
  
  // RESEARCH - check memo dialog
  const memoBtn = await page.locator('button:has-text("memo")').first();
  if (await memoBtn.isVisible()) {
    await memoBtn.click();
    await page.waitForTimeout(1000);
    await page.screenshot({ path: '/tmp/final-04-research-memo-dialog.png', fullPage: true });
    await page.keyboard.press('Escape');
    await page.waitForTimeout(300);
  }

  // SENTINEL
  console.log('3. SENTINEL');
  await page.goto('/sentinel');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-05-sentinel-full.png', fullPage: true });

  // SENTINEL - PM vs Compliance
  const complianceBtn = await page.locator('button:has-text("Compliance")').first();
  if (await complianceBtn.isVisible()) {
    await complianceBtn.click();
    await page.waitForTimeout(1000);
    await page.screenshot({ path: '/tmp/final-06-sentinel-compliance.png', fullPage: true });
  }

  // ALTSIG
  console.log('4. ALTSIG');
  await page.goto('/altsig');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-07-altsig-full.png', fullPage: true });

  // CONSTRUCTION
  console.log('5. CONSTRUCTION');
  await page.goto('/construction');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-08-construction-full.png', fullPage: true });

  // MOBILE - HOME
  console.log('6. MOBILE');
  await page.setViewportSize({ width: 375, height: 667 });
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-09-mobile-home.png', fullPage: true });

  // MOBILE - RESEARCH
  await page.goto('/research');
  await page.waitForLoadState('networkidle');
  await page.screenshot({ path: '/tmp/final-10-mobile-research.png', fullPage: true });

  console.log('\nAll screens captured to /tmp/final-*.png');
});
