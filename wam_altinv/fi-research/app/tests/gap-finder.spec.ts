import { test } from '@playwright/test';

test('Gap Finder - Detailed Issues', async ({ page }) => {
  const findings: string[] = [];

  console.log('\n\n========== FI RESEARCH INTELLIGENCE - GAP REPORT ==========\n');

  // ===== RESEARCH ACCELERATOR =====
  console.log('TESTING: Research Accelerator');
  await page.goto('/research');
  await page.waitForLoadState('networkidle');

  // Check if table has scrollable columns
  const table = await page.locator('table').first();
  if (await table.isVisible()) {
    const width = await table.evaluate(el => el.scrollWidth);
    findings.push(`RESEARCH: Table has scrollWidth=${width}px (check if content overflows)`);
  }

  // Look for FM column mention in headers
  const headerText = await page.locator('[role="columnheader"]').allInnerTexts();
  console.log(`  Headers: ${headerText.join(', ')}`);
  findings.push(`RESEARCH: Columns are [${headerText.join(', ')}]`);

  // Check "Start memo" - does it lead anywhere real?
  const memoBtn = await page.locator('button:has-text("memo"), button:has-text("Memo")').first();
  if (await memoBtn.isVisible()) {
    await memoBtn.click();
    await page.waitForTimeout(1000);
    const dialog = await page.locator('[role="dialog"]').first();
    const buttons = await dialog.locator('button').allInnerTexts();
    console.log(`  Memo dialog buttons: ${buttons.join(', ')}`);
    
    // Check if "Open full memo" leads anywhere
    const openBtn = await dialog.locator('button:has-text("Open full memo")').first();
    if (await openBtn.isVisible()) {
      findings.push(`RESEARCH: "Start memo" → "Open full memo" button exists (does it navigate?)`);
    }
    
    // Close
    await page.locator('button:has-text("Close")').first().click();
    await page.waitForTimeout(500);
  }

  // ===== STRATEGY SENTINEL =====
  console.log('\nTESTING: Strategy Sentinel');
  await page.goto('/sentinel');
  await page.waitForLoadState('networkidle');

  // Check the 5 strategy cards - are they clickable?
  const cardButtons = await page.locator('[role="button"]').filter({ hasText: /Strategy|RED/ }).all();
  console.log(`  Found ${cardButtons.length} card-like buttons`);

  if (cardButtons.length > 0) {
    const firstCard = cardButtons[0];
    const cardText = await firstCard.innerText();
    console.log(`  First card: "${cardText.substring(0, 40)}"`);
    
    const isClickable = await firstCard.isEnabled();
    const cursor = await firstCard.evaluate(el => window.getComputedStyle(el).cursor);
    console.log(`  Clickable=${isClickable}, cursor=${cursor}`);
    
    if (cursor === 'pointer') {
      const stateBefore = await page.content();
      await firstCard.click();
      await page.waitForTimeout(800);
      const stateAfter = await page.content();
      
      if (stateBefore === stateAfter) {
        findings.push(`⚠️ SENTINEL: Strategy cards appear to be INERT (click changes nothing)`);
      }
    }
  }

  // Check cascade cascade output section
  const cascadeBtn = await page.locator('button').filter({ hasText: /cascade/i }).first();
  if (await cascadeBtn.isVisible()) {
    const cascadeParent = cascadeBtn.locator('..');
    const hasSiblingOutput = await cascadeParent.locator('~ [class*="result"], ~ [class*="output"]').isVisible().catch(() => false);
    
    if (!hasSiblingOutput) {
      findings.push(`⚠️ SENTINEL: Cascade button exists but no visible output/results section found after button`);
    }
  }

  // Check PM/Compliance toggle - is it wired?
  const toggleSection = await page.locator('[class*="toggle"], [class*="view"]').first();
  const toggleBtns = await page.locator('button:has-text("PM"), button:has-text("Compliance")').all();
  console.log(`  PM/Compliance toggles: ${toggleBtns.length} buttons`);

  if (toggleBtns.length === 2) {
    const stateBefore = await page.content();
    await toggleBtns[1].click(); // Click Compliance
    await page.waitForTimeout(1000);
    const stateAfter = await page.content();
    
    if (stateBefore === stateAfter) {
      findings.push(`⚠️ SENTINEL: PM/Compliance toggle button exists but appears to be INERT`);
    } else {
      console.log('  ✓ PM/Compliance toggle changes page content');
    }

    // Toggle back
    await toggleBtns[0].click();
  }

  // Check supervisor chat - test more carefully
  const chatBox = await page.locator('textarea, input[placeholder*="ask"], input[placeholder*="message"]').first();
  if (await chatBox.isVisible()) {
    console.log('  ✓ Chat input found');
    
    // Clear and type
    await chatBox.fill('');
    await chatBox.type('What is the main risk?');
    
    // Look for send button
    const sendBtn = await page.locator('button:has-text("Send"), button[aria-label*="send"]').first();
    if (await sendBtn.isVisible()) {
      console.log('  ✓ Send button found');
      const isSendEnabled = !await sendBtn.isDisabled();
      console.log(`  Send button enabled: ${isSendEnabled}`);
      
      if (isSendEnabled) {
        // Don't actually send (may wait 120s) - just note that it's ready
        findings.push(`SENTINEL: Supervisor chat appears functional (send button enabled)`);
      }
    } else {
      findings.push(`⚠️ SENTINEL: Chat input found but no Send button visible`);
    }
  } else {
    findings.push(`⚠️ SENTINEL: No supervisor chat input found on page`);
  }

  // Check audit trail
  const auditText = await page.locator('body').innerText();
  if (!auditText.toLowerCase().includes('audit') && !auditText.includes('history')) {
    findings.push(`⚠️ SENTINEL: No visible audit trail / history section`);
  }

  // ===== ALT SIGNAL ENGINE =====
  console.log('\nTESTING: Alternative Signal Engine');
  await page.goto('/altsig');
  await page.waitForLoadState('networkidle');

  // Look for experiment grid/table structure
  const expTable = await page.locator('table').first();
  const hasTable = await expTable.isVisible();
  console.log(`  Experiment grid visible: ${hasTable}`);

  if (!hasTable) {
    // Maybe it's a different component
    const divTables = await page.locator('[role="grid"], [class*="table"]').count();
    console.log(`  Alternative grid containers: ${divTables}`);
    findings.push(`ALTSIG: No standard HTML table found (using alternative grid component)`);
  }

  // Check research memory search
  const searchInputs = await page.locator('input[type="text"]').all();
  console.log(`  Text inputs available: ${searchInputs.length}`);

  const researchLabel = await page.locator('body').innerText().then(t => t.includes('research memory'));
  console.log(`  "Research Memory" text visible: ${researchLabel}`);

  if (!researchLabel) {
    findings.push(`⚠️ ALTSIG: "Research Memory" section not clearly labeled or visible`);
  }

  // Check for charts/visualizations
  const chartCanvases = await page.locator('canvas').count();
  const chartSVGs = await page.locator('svg[role="img"]').count();
  console.log(`  Charts: ${chartCanvases} canvas, ${chartSVGs} SVG`);

  // ===== PORTFOLIO CONSTRUCTION =====
  console.log('\nTESTING: Portfolio Construction');
  await page.goto('/construction');
  await page.waitForLoadState('networkidle');

  // Check stepper visibility
  const steps = await page.locator('[class*="step"], li[aria-label*="step"]').allInnerTexts().catch(() => []);
  console.log(`  Step labels: ${steps.slice(0, 5).join(' → ')}`);

  if (steps.length === 0) {
    findings.push(`⚠️ CONSTRUCTION: Stepper steps not found or not labeled`);
  }

  // Check ESG controls
  const esgCheckbox = await page.locator('input[type="checkbox"]').first();
  if (await esgCheckbox.isVisible()) {
    console.log('  ✓ ESG checkbox found');
    
    const checked = await esgCheckbox.isChecked();
    console.log(`  Initial state: ${checked ? 'checked' : 'unchecked'}`);
  } else {
    findings.push(`⚠️ CONSTRUCTION: ESG toggle control not found`);
  }

  // Check one-pager panel
  const onePagerPanel = await page.locator('[class*="pager"], [class*="summary"], [class*="document"]').first();
  if (await onePagerPanel.isVisible()) {
    const panelText = await onePagerPanel.innerText();
    console.log(`  ✓ One-pager panel visible (${panelText.length} chars)`);
  } else {
    findings.push(`⚠️ CONSTRUCTION: One-pager panel not visible`);
  }

  // Check Download/Export buttons
  const actionBtns = await page.locator('button:has-text("Download"), button:has-text("PDF"), button:has-text("Export"), button:has-text("Send"), button:has-text("CRM")').all();
  console.log(`  Action buttons found: ${actionBtns.length}`);

  if (actionBtns.length === 0) {
    findings.push(`⚠️ CONSTRUCTION: No Download PDF or Send to CRM buttons found`);
  } else {
    // Test if they're functional or just cosmetic
    const btnTexts = await actionBtns.map(btn => btn.innerText());
    console.log(`  Button labels: ${btnTexts.join(', ')}`);
    findings.push(`CONSTRUCTION: Found ${actionBtns.length} action buttons`);
  }

  // ===== CROSS-CUTTING ISSUES =====
  console.log('\nTESTING: Cross-cutting Issues');

  // Check for dead/disabled buttons globally
  const allPages = [
    { url: '/', name: 'HOME' },
    { url: '/research', name: 'RESEARCH' },
    { url: '/sentinel', name: 'SENTINEL' },
    { url: '/altsig', name: 'ALTSIG' },
    { url: '/construction', name: 'CONSTRUCTION' }
  ];

  for (const { url, name } of allPages) {
    await page.goto(url);
    await page.waitForLoadState('networkidle');
    
    const btns = await page.locator('button').all();
    let disabledCount = 0;
    
    for (const btn of btns) {
      if (await btn.isDisabled()) {
        disabledCount++;
      }
    }
    
    console.log(`  ${name}: ${btns.length} buttons, ${disabledCount} disabled`);
    
    if (disabledCount > btns.length * 0.3) {
      findings.push(`⚠️ ${name}: High number of disabled buttons (${disabledCount}/${btns.length})`);
    }
  }

  // Check mobile responsiveness - do cards stack properly?
  await page.goto('/');
  await page.setViewportSize({ width: 375, height: 667 });
  await page.reload({ waitUntil: 'networkidle' });
  
  const cards = await page.locator('[class*="card"]').all();
  const firstCardWidth = await cards[0].evaluate(el => el.offsetWidth).catch(() => 0);
  const viewportWidth = 375;
  
  if (firstCardWidth > viewportWidth * 0.9) {
    findings.push(`⚠️ MOBILE: Cards not responsive - width ${firstCardWidth}px on ${viewportWidth}px viewport`);
  } else {
    console.log(`  ✓ Mobile: Cards are responsive`);
  }

  // Reset viewport
  await page.setViewportSize({ width: 1280, height: 720 });

  // Check DEMO badge
  await page.goto('/');
  const demoBadge = await page.locator('[class*="demo"], [class*="DEMO"]').first();
  const hasDemoBadge = await demoBadge.isVisible().catch(() => false);
  
  if (!hasDemoBadge) {
    findings.push(`⚠️ BRANDING: DEMO badge not clearly visible on header`);
  } else {
    console.log('  ✓ DEMO badge visible');
  }

  // ===== FINAL REPORT =====
  console.log('\n\n========== FINDINGS SUMMARY ==========\n');
  findings.forEach(f => console.log(`  ${f}`));
  console.log('\n');
});
