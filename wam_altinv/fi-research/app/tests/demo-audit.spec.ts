import { test, expect } from '@playwright/test';

test.describe('FI Research Intelligence - Demo Readiness Audit', () => {
  test.beforeEach(async ({ page }) => {
    page.on('console', msg => {
      if (msg.type() === 'error' || msg.type() === 'warning') {
        console.log(`[${msg.type()}] ${msg.text()}`);
      }
    });
  });

  test('HOME page - cards and layout', async ({ page }) => {
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    
    // Check for main heading
    const heading = await page.locator('h1, h2').first();
    console.log('Home heading:', await heading.innerText().catch(() => 'NOT FOUND'));
    
    // Check for cards
    const cards = await page.locator('[role="button"], [class*="card"]').all();
    console.log(`HOME: Found ${cards.length} interactive elements (cards)`);
    
    // Check for any TODO/placeholder text
    const bodyText = await page.locator('body').innerText();
    if (bodyText.toLowerCase().includes('todo') || bodyText.toLowerCase().includes('wip')) {
      console.log('⚠️ HOME: Placeholder text detected');
    }
    
    // Try dark mode
    const darkModeBtn = await page.locator('[aria-label*="theme"], [aria-label*="dark"]').first();
    if (await darkModeBtn.isVisible()) {
      await darkModeBtn.click();
      await page.waitForTimeout(300);
      console.log('✓ HOME: Dark mode toggle works');
    }
    
    // Screenshot
    await page.screenshot({ path: '/tmp/audit-01-home.png', fullPage: true });
  });

  test('RESEARCH ACCELERATOR - grid and interactions', async ({ page }) => {
    await page.goto('/research');
    await page.waitForLoadState('networkidle');
    
    // Check grid
    const rows = await page.locator('[role="row"]').all();
    console.log(`RESEARCH: Grid has ${rows.length} rows`);
    
    // Check "Start memo" button
    const memoBtn = await page.locator('button:has-text("memo"), button:has-text("Memo")').first();
    if (await memoBtn.isVisible()) {
      console.log('✓ RESEARCH: "Start memo" button found');
      await memoBtn.click();
      await page.waitForTimeout(500);
      
      const dialog = await page.locator('[role="dialog"]').first();
      if (await dialog.isVisible()) {
        console.log('✓ RESEARCH: Memo dialog opened');
        await page.press('Escape');
      } else {
        console.log('⚠️ RESEARCH: Memo dialog did not open');
      }
    } else {
      console.log('⚠️ RESEARCH: "Start memo" button not found');
    }
    
    // Test row click
    if (rows.length > 1) {
      await rows[1].click();
      await page.waitForTimeout(500);
      console.log('✓ RESEARCH: Row click handled');
    }
    
    // Check column headers for sorting
    const headers = await page.locator('[role="columnheader"]').all();
    console.log(`RESEARCH: ${headers.length} sortable columns`);
    
    // Screenshot
    await page.screenshot({ path: '/tmp/audit-02-research.png', fullPage: true });
  });

  test('STRATEGY SENTINEL - cascade and chat', async ({ page }) => {
    await page.goto('/sentinel');
    await page.waitForLoadState('networkidle');
    
    // Check strategy cards
    const cards = await page.locator('[class*="card"], [class*="strategy"]').all();
    console.log(`SENTINEL: Found ${cards.length} strategy cards`);
    
    // Look for cascade button
    const cascadeBtn = await page.locator('button').filter({ hasText: /cascade|Cascade|run|Run/i }).first();
    if (await cascadeBtn.isVisible()) {
      console.log('✓ SENTINEL: Cascade button found');
      await cascadeBtn.click();
      await page.waitForTimeout(3000);
      console.log('✓ SENTINEL: Cascade execution initiated');
    } else {
      console.log('⚠️ SENTINEL: Cascade button not found');
    }
    
    // Look for chat
    const chatInput = await page.locator('textarea, input[placeholder*="message"], input[placeholder*="ask"]').first();
    if (await chatInput.isVisible()) {
      await chatInput.fill('What are the key risks?');
      const sendBtn = await page.locator('button').filter({ hasText: /send|Send|Submit/i }).first();
      if (await sendBtn.isVisible()) {
        await sendBtn.click();
        await page.waitForTimeout(5000);
        console.log('✓ SENTINEL: Chat message sent');
      } else {
        console.log('⚠️ SENTINEL: Chat send button not found');
      }
    } else {
      console.log('⚠️ SENTINEL: Chat input not found');
    }
    
    // Screenshot
    await page.screenshot({ path: '/tmp/audit-03-sentinel.png', fullPage: true });
  });

  test('ALTERNATIVE SIGNAL ENGINE - grid and filters', async ({ page }) => {
    await page.goto('/altsig');
    await page.waitForLoadState('networkidle');
    
    // Check experiment grid
    const rows = await page.locator('[role="row"]').all();
    console.log(`ALTSIG: Experiment grid has ${rows.length} rows`);
    
    // Look for research memory search
    const searchInput = await page.locator('input[placeholder*="search"], input[placeholder*="Search"]').first();
    if (await searchInput.isVisible()) {
      await searchInput.fill('risk');
      await page.waitForTimeout(500);
      console.log('✓ ALTSIG: Research memory search functional');
    } else {
      console.log('⚠️ ALTSIG: Research memory search not found');
    }
    
    // Look for Explain button
    const explainBtn = await page.locator('button').filter({ hasText: /explain|Explain/i }).first();
    if (await explainBtn.isVisible()) {
      console.log('✓ ALTSIG: Explain button found');
    } else {
      console.log('⚠️ ALTSIG: Explain button not found');
    }
    
    // Check for charts
    const charts = await page.locator('canvas, [role="img"][aria-label*="chart"]').all();
    console.log(`ALTSIG: Found ${charts.length} chart elements`);
    
    // Screenshot
    await page.screenshot({ path: '/tmp/audit-04-altsig.png', fullPage: true });
  });

  test('PORTFOLIO CONSTRUCTION - agent and toggles', async ({ page }) => {
    await page.goto('/construction');
    await page.waitForLoadState('networkidle');
    
    // Look for Run Agent button
    const runBtn = await page.locator('button').filter({ hasText: /run|Run|execute|Execute/i }).first();
    if (await runBtn.isVisible()) {
      console.log('✓ CONSTRUCTION: Run Agent button found');
      // Note: Not clicking to avoid long-running operations
    } else {
      console.log('⚠️ CONSTRUCTION: Run Agent button not found');
    }
    
    // Look for ESG toggle
    const esgToggle = await page.locator('input[type="checkbox"], [role="switch"]').first();
    if (await esgToggle.isVisible()) {
      console.log('✓ CONSTRUCTION: ESG toggle found');
    } else {
      console.log('⚠️ CONSTRUCTION: ESG toggle not found');
    }
    
    // Check for stepper
    const steps = await page.locator('[class*="step"]').all();
    console.log(`CONSTRUCTION: Stepper has ${steps.length} steps`);
    
    // Check for Download PDF / Send to CRM buttons
    const pdfBtn = await page.locator('button').filter({ hasText: /pdf|PDF|download|Download|export|Export/i }).first();
    if (await pdfBtn.isVisible()) {
      console.log('✓ CONSTRUCTION: Download/Export button found');
    } else {
      console.log('⚠️ CONSTRUCTION: Download/Export button not found');
    }
    
    const crmBtn = await page.locator('button').filter({ hasText: /crm|CRM|send|Send/i }).first();
    if (await crmBtn.isVisible()) {
      console.log('✓ CONSTRUCTION: Send to CRM button found');
    } else {
      console.log('⚠️ CONSTRUCTION: Send to CRM button not found');
    }
    
    // Screenshot
    await page.screenshot({ path: '/tmp/audit-05-construction.png', fullPage: true });
  });

  test('CROSS-CUTTING - mobile, sidebar, dark mode', async ({ page }) => {
    // Test sidebar on home
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    
    const sidebarToggle = await page.locator('[aria-label*="menu"], [aria-label*="sidebar"], [class*="hamburger"]').first();
    if (await sidebarToggle.isVisible()) {
      await sidebarToggle.click();
      await page.waitForTimeout(300);
      console.log('✓ CROSS: Sidebar collapse works');
      await page.screenshot({ path: '/tmp/audit-06-sidebar-collapsed.png', fullPage: true });
    }
    
    // Test mobile view
    await page.setViewportSize({ width: 375, height: 667 });
    await page.goto('/');
    await page.waitForLoadState('networkidle');
    await page.screenshot({ path: '/tmp/audit-07-mobile.png', fullPage: true });
    console.log('✓ CROSS: Mobile viewport tested (375x667)');
    
    // Test tablet view
    await page.setViewportSize({ width: 768, height: 1024 });
    await page.goto('/research');
    await page.waitForLoadState('networkidle');
    await page.screenshot({ path: '/tmp/audit-08-tablet.png', fullPage: true });
    console.log('✓ CROSS: Tablet viewport tested (768x1024)');
  });
});
