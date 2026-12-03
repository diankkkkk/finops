import { test, expect } from '@playwright/test';

test.describe('FI Research Intelligence - Deep Audit', () => {
  test('Research Accelerator - detailed checks', async ({ page }) => {
    await page.goto('/research');
    await page.waitForLoadState('networkidle');
    
    // Get page content to understand structure
    const pageContent = await page.content();
    
    // Check if grid is actually rendering data
    const tableText = await page.locator('body').innerText();
    console.log('\n=== RESEARCH ACCELERATOR STRUCTURE ===');
    
    // Look for actual data in rows
    const cells = await page.locator('td, [role="cell"]').count();
    console.log(`Grid cells found: ${cells}`);
    
    // Check if rows have data
    const rowsWithContent = await page.locator('tr, [role="row"]').all();
    for (let i = 0; i < Math.min(rowsWithContent.length, 3); i++) {
      const content = await rowsWithContent[i].innerText();
      if (content.trim()) {
        console.log(`Row ${i}: ${content.substring(0, 80).replace(/\n/g, ' ')}`);
      }
    }
    
    // Check document popover
    const docLink = await page.locator('[class*="citation"], [class*="document"], a[title*="document"]').first();
    if (await docLink.isVisible()) {
      console.log('✓ Found document/citation link');
      await docLink.hover();
      await page.waitForTimeout(500);
      const popover = await page.locator('[role="tooltip"], [class*="popover"]').first();
      if (await popover.isVisible()) {
        console.log('✓ Document popover appeared on hover');
      }
    }
    
    // Check the "Start memo" flow more carefully
    const memoBtn = await page.locator('button:has-text("memo"), button:has-text("Memo")').first();
    if (await memoBtn.isVisible()) {
      await memoBtn.click();
      await page.waitForTimeout(1000);
      
      // Check what's in the dialog
      const dialog = await page.locator('[role="dialog"]').first();
      if (await dialog.isVisible()) {
        const dialogText = await dialog.innerText();
        console.log('Dialog content:', dialogText.substring(0, 150));
        
        // Look for inputs/forms
        const formInputs = await dialog.locator('input, textarea, select').count();
        console.log(`Dialog has ${formInputs} form inputs`);
        
        // Look for action buttons
        const dialogBtns = await dialog.locator('button').all();
        console.log(`Dialog has ${dialogBtns.length} buttons`);
        for (let btn of dialogBtns) {
          const btnText = await btn.innerText();
          console.log(`  - Button: "${btnText}"`);
        }
      }
      
      // Close dialog
      await page.locator('[role="dialog"] button[aria-label*="close"], [role="dialog"] button[aria-label*="Close"]').first().click().catch(() => {
        page.press('Escape');
      });
      await page.waitForTimeout(500);
    }
    
    // Look for FM (Facility Manager?) column
    const allHeaders = await page.locator('[role="columnheader"]').allInnerTexts();
    console.log('Column headers:', allHeaders);
  });

  test('Strategy Sentinel - detailed checks', async ({ page }) => {
    await page.goto('/sentinel');
    await page.waitForLoadState('networkidle');
    
    console.log('\n=== STRATEGY SENTINEL STRUCTURE ===');
    
    // Check the 5 strategy cards
    const strategyCards = await page.locator('[class*="card"], [class*="strategy"]').all();
    console.log(`Found ${strategyCards.length} cards total`);
    
    // Check card contents and colors
    let redCards = 0, greenCards = 0, otherCards = 0;
    for (let i = 0; i < Math.min(strategyCards.length, 10); i++) {
      const card = strategyCards[i];
      const text = await card.innerText().catch(() => '');
      const style = await card.getAttribute('class');
      
      if (text.includes('RED') || style?.includes('red')) {
        redCards++;
      } else if (text.includes('GREEN') || style?.includes('green')) {
        greenCards++;
      } else {
        otherCards++;
      }
      
      if (i < 5) {
        console.log(`Card ${i}: ${text.substring(0, 50).replace(/\n/g, ' ')}`);
      }
    }
    console.log(`Card breakdown: RED=${redCards}, GREEN=${greenCards}, OTHER=${otherCards}`);
    
    // Check if non-RED cards are clickable and do anything
    const firstNonRedCard = strategyCards.find(async (card) => {
      const text = await card.innerText();
      return !text.includes('RED');
    });
    
    if (firstNonRedCard) {
      const initialState = await page.content();
      await firstNonRedCard.click();
      await page.waitForTimeout(1000);
      const newState = await page.content();
      
      if (initialState !== newState) {
        console.log('✓ Non-RED card click changed page state');
      } else {
        console.log('⚠️ Non-RED card click did not change page state (possibly inert)');
      }
    }
    
    // Check cascade details
    const cascadeBtn = await page.locator('button').filter({ hasText: /cascade|Cascade/ }).first();
    if (await cascadeBtn.isVisible()) {
      console.log('✓ Cascade button present');
      
      // Check if there's output/results section
      const resultsSection = await page.locator('[class*="result"], [class*="output"], [class*="cascade"]').first();
      if (await resultsSection.isVisible()) {
        console.log('✓ Results section visible');
      }
    }
    
    // Check PM vs Compliance toggle
    const pmCompliance = await page.locator('input[type="checkbox"], input[type="radio"], [role="switch"]').all();
    console.log(`Found ${pmCompliance.length} toggle switches`);
    
    // Check supervisor chat more carefully
    const textareas = await page.locator('textarea').all();
    const inputs = await page.locator('input[type="text"]').all();
    console.log(`Text inputs: ${textareas.length + inputs.length}`);
    
    // Check audit trail
    const auditSection = await page.locator('[class*="audit"], [class*="history"], [class*="log"]').innerText().catch(() => '');
    console.log('Audit trail visible:', auditSection ? 'YES' : 'NO');
  });

  test('Alternative Signal Engine - detailed checks', async ({ page }) => {
    await page.goto('/altsig');
    await page.waitForLoadState('networkidle');
    
    console.log('\n=== ALTERNATIVE SIGNAL ENGINE STRUCTURE ===');
    
    // Check experiment grid structure
    const allRows = await page.locator('[role="row"]').all();
    console.log(`Total rows: ${allRows.length}`);
    
    // Get column count
    const headers = await page.locator('[role="columnheader"]').all();
    console.log(`Columns: ${headers.length}`);
    
    // Check if grid is sortable
    if (headers.length > 0) {
      const firstHeader = headers[0];
      const cursor = await firstHeader.evaluate(el => window.getComputedStyle(el).cursor);
      console.log(`First column header cursor style: ${cursor}`);
    }
    
    // Check metrics
    const metricCards = await page.locator('[class*="metric"], [class*="stat"]').all();
    console.log(`Metric cards: ${metricCards.length}`);
    
    // Check for left panel (research memory)
    const leftPanel = await page.locator('[class*="sidebar"], [class*="left"], aside').first();
    if (await leftPanel.isVisible()) {
      const panelText = await leftPanel.innerText();
      console.log('Left panel visible:', panelText.substring(0, 100).replace(/\n/g, ' '));
    }
    
    // Check for search functionality
    const searchInputs = await page.locator('input[placeholder*="search"], input[placeholder*="Search"]').all();
    console.log(`Search inputs: ${searchInputs.length}`);
    
    // Check charts
    const svgs = await page.locator('svg').count();
    console.log(`SVG elements (charts): ${svgs}`);
  });

  test('Portfolio Construction - detailed checks', async ({ page }) => {
    await page.goto('/construction');
    await page.waitForLoadState('networkidle');
    
    console.log('\n=== PORTFOLIO CONSTRUCTION STRUCTURE ===');
    
    // Check problem statement
    const problemStmt = await page.locator('[class*="problem"], [class*="statement"]').first();
    if (await problemStmt.isVisible()) {
      console.log('✓ Problem statement visible');
      const text = await problemStmt.innerText();
      console.log(`Text: ${text.substring(0, 100)}`);
    }
    
    // Check ESG controls
    const esgControls = await page.locator('[class*="esg"], [aria-label*="ESG"]').all();
    console.log(`ESG controls: ${esgControls.length}`);
    
    // Check stepper structure
    const steppers = await page.locator('[class*="step"], [role="tablist"]').all();
    console.log(`Stepper elements: ${steppers.length}`);
    
    // Get step text
    const steps = await page.locator('[class*="step"] h[1-6], [class*="step"] > span, [role="tab"]').allInnerTexts();
    console.log('Steps:', steps.slice(0, 5));
    
    // Check if one-pager panel is visible
    const onePager = await page.locator('[class*="pager"], [class*="summary"], [class*="document"]').first();
    if (await onePager.isVisible()) {
      const onePagerText = await onePager.innerText();
      console.log('✓ One-pager panel visible');
      console.log(`Content: ${onePagerText.substring(0, 100)}`);
    }
    
    // Check action buttons
    const actionBtns = await page.locator('button:has-text("Download"), button:has-text("PDF"), button:has-text("Send"), button:has-text("CRM")').allInnerTexts();
    console.log('Action buttons:', actionBtns);
  });

  test('Cross-cutting - dead buttons and inconsistencies', async ({ page }) => {
    console.log('\n=== CROSS-CUTTING CHECKS ===');
    
    // Test each screen
    const screens = [
      { url: '/', name: 'Home' },
      { url: '/research', name: 'Research' },
      { url: '/sentinel', name: 'Sentinel' },
      { url: '/altsig', name: 'AltSig' },
      { url: '/construction', name: 'Construction' }
    ];
    
    for (const screen of screens) {
      await page.goto(screen.url);
      await page.waitForLoadState('networkidle');
      
      const allBtns = await page.locator('button').all();
      let disabledCount = 0;
      let deadCount = 0;
      
      for (const btn of allBtns) {
        const disabled = await btn.isDisabled();
        const text = await btn.innerText();
        
        if (disabled) {
          disabledCount++;
        }
        
        // Check if button has click handlers
        const hasClick = await btn.evaluate(el => {
          return el.getAttribute('onclick') || el.getAttribute('data-testid') || el.className.includes('button') ? true : false;
        });
        
        if (!hasClick && text && text.trim()) {
          deadCount++;
        }
      }
      
      console.log(`${screen.name}: ${allBtns.length} buttons, ${disabledCount} disabled, ~${deadCount} potentially dead`);
    }
    
    // Check for placeholder text globally
    await page.goto('/');
    const bodyText = await page.locator('body').innerText();
    const hasPlaceholders = /TODO|WIP|FIXME|placeholder|coming soon|TBD/i.test(bodyText);
    console.log(`Placeholder text detected: ${hasPlaceholders ? 'YES ⚠️' : 'NO ✓'}`);
    
    // Check number formatting
    const numbers = bodyText.match(/\d+\.?\d*/g) || [];
    const formatted = numbers.filter(n => /\d+\.\d{2}/.test(n)).length;
    console.log(`Number formatting: ${formatted} of ${Math.min(20, numbers.length)} checked have 2+ decimals`);
  });
});
