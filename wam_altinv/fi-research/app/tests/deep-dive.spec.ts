import { test } from '@playwright/test';

test('Deep Dive - Component Inspection', async ({ page }) => {
  console.log('\n\n========== DETAILED COMPONENT INSPECTION ==========\n');

  // HOME PAGE - Check for card visibility and structure
  console.log('=== HOME PAGE ===');
  await page.goto('/');
  await page.waitForLoadState('networkidle');
  
  const mainContent = await page.locator('main, [role="main"]').first().innerText().catch(() => '');
  const hasAllFourCards = mainContent.includes('Research') && mainContent.includes('Strategy') && mainContent.includes('Alternative') && mainContent.includes('Portfolio');
  console.log(`4 main cards visible: ${hasAllFourCards}`);
  
  const cardDivs = await page.locator('[class*="card"]').filter({ hasText: /Research|Strategy|Alternative|Portfolio/ }).all();
  console.log(`Card count: ${cardDivs.length}`);
  
  const cardTexts = await Promise.all(cardDivs.map(c => c.innerText().then(t => t.split('\n')[0])));
  console.log(`Card titles: ${cardTexts.map(t => t.substring(0, 25)).join(' | ')}`);

  // Check sidebar - does collapse work?
  const sidebarToggle = await page.locator('[aria-label*="menu"], [aria-label*="sidebar"], button:has-text("Collapse")').first();
  if (await sidebarToggle.isVisible()) {
    console.log('✓ Sidebar toggle found');
    const toggleAriaLabel = await sidebarToggle.getAttribute('aria-label');
    console.log(`  Toggle label: "${toggleAriaLabel}"`);
  }

  // RESEARCH PAGE - Inspect table more carefully
  console.log('\n=== RESEARCH PAGE ===');
  await page.goto('/research');
  await page.waitForLoadState('networkidle');
  
  // Get all visible text that might be table headers
  const allVisibleText = await page.locator('body').innerText();
  const firstLines = allVisibleText.split('\n').slice(0, 20).join(' | ');
  console.log(`Top content: ${firstLines.substring(0, 150)}`);
  
  // Check if there's a SmartScreen section (WOW query section)
  const smartScreenText = await page.locator('[class*="smart"], [class*="wow"]').first().innerText().catch(() => '');
  console.log(`SmartScreen/WOW section: ${smartScreenText ? 'FOUND' : 'NOT FOUND'}`);
  
  // Check for document intelligence and research briefing sections
  const docIntText = await page.locator('[class*="document"], [class*="intelligence"]').first().innerText().catch(() => '').then(t => t.substring(0, 50));
  const briefText = await page.locator('[class*="briefing"], [class*="research"]').first().innerText().catch(() => '').then(t => t.substring(0, 50));
  console.log(`Document Intelligence section: ${docIntText ? 'FOUND' : 'NOT FOUND'}`);
  console.log(`Research Briefing section: ${briefText ? 'FOUND' : 'NOT FOUND'}`);
  
  // Look for ticker input/selector
  const tickerInput = await page.locator('input[placeholder*="ticker"], input[placeholder*="search"]').first();
  if (await tickerInput.isVisible()) {
    console.log('✓ Ticker selector/search found');
  }
  
  // Look for actual table with data
  const tableRows = await page.locator('tbody tr, tbody [role="row"]').all();
  console.log(`Table data rows: ${tableRows.length}`);
  
  if (tableRows.length > 0) {
    const firstRowText = await tableRows[0].innerText();
    console.log(`  Row 1: ${firstRowText.substring(0, 80).replace(/\n/g, ' ')}`);
  }

  // SENTINEL PAGE - Deep inspection of cascade
  console.log('\n=== SENTINEL PAGE ===');
  await page.goto('/sentinel');
  await page.waitForLoadState('networkidle');
  
  // Look for the cascade section structure
  const cascadeSection = await page.locator('[class*="cascade"], [class*="Agent"], [class*="Cascade"]').first();
  const cascadeSectionText = await cascadeSection.innerText().catch(() => '');
  console.log(`Cascade section text: ${cascadeSectionText.substring(0, 100).replace(/\n/g, ' ')}`);
  
  // Check Agent Cascade subheading
  const agentCascadeLabel = allVisibleText.includes('Agent Cascade') ? 'FOUND' : 'NOT FOUND';
  console.log(`"Agent Cascade" label: ${agentCascadeLabel}`);
  
  // Look for agent cards/avatars
  const agentCards = await page.locator('[class*="agent"], [class*="avatar"]').all();
  console.log(`Agent-related elements: ${agentCards.length}`);
  
  // Check for supervisor chat box location
  const chatSections = await page.locator('[class*="chat"], [class*="supervisor"]').all();
  console.log(`Chat sections found: ${chatSections.length}`);
  
  if (chatSections.length > 0) {
    const chatText = await chatSections[0].innerText();
    console.log(`  First chat section: ${chatText.substring(0, 80).replace(/\n/g, ' ')}`);
  }

  // Look for IPS Constraints / Exposure sections
  const ipsSection = await page.locator('body').innerText().then(t => t.includes('IPS'));
  const exposureSection = await page.locator('body').innerText().then(t => t.includes('Exposure'));
  console.log(`IPS Constraints visible: ${ipsSection}`);
  console.log(`Exposure section visible: ${exposureSection}`);
  
  // Look for escalation memo
  const escalationMemo = await page.locator('[class*="escalation"], [class*="memo"]').first();
  if (await escalationMemo.isVisible()) {
    console.log('✓ Escalation memo section visible');
  }

  // ALTSIG PAGE - Inspect research memory and experiment grid
  console.log('\n=== ALTSIG PAGE ===');
  await page.goto('/altsig');
  await page.waitForLoadState('networkidle');
  
  // Check left sidebar structure
  const leftSidebar = await page.locator('aside, [class*="sidebar"], [class*="left"]').first();
  const hasSidebar = await leftSidebar.isVisible();
  console.log(`Left sidebar visible: ${hasSidebar}`);
  
  if (hasSidebar) {
    const sidebarText = await leftSidebar.innerText();
    console.log(`  Sidebar content: ${sidebarText.substring(0, 80).replace(/\n/g, ' ')}`);
  }
  
  // Check for metrics at top
  const metricsText = await page.locator('[class*="metric"], [class*="stat"]').first().innerText().catch(() => '');
  console.log(`Metrics visible: ${metricsText ? 'YES' : 'NO'}`);
  
  // Check experiment grid table structure more carefully
  const expTable = await page.locator('table').first();
  const expTableVisible = await expTable.isVisible();
  console.log(`Experiment grid table visible: ${expTableVisible}`);
  
  if (expTableVisible) {
    const expHeaders = await expTable.locator('thead th').allInnerTexts();
    console.log(`  Columns: ${expHeaders.join(', ')}`);
    
    const expRows = await expTable.locator('tbody tr').all();
    console.log(`  Data rows: ${expRows.length}`);
    
    if (expRows.length > 0) {
      const cells = await expRows[0].locator('td').allInnerTexts();
      console.log(`  Row 1 cells: ${cells.slice(0, 3).join(' | ')}`);
    }
  }
  
  // Check for save button in research memory
  const saveBtn = await page.locator('button:has-text("Save"), button:has-text("Add"), button[aria-label*="save"]').first();
  console.log(`Save/Add button in research memory: ${await saveBtn.isVisible() ? 'YES' : 'NO'}`);

  // CONSTRUCTION PAGE - Check stepper and agent
  console.log('\n=== CONSTRUCTION PAGE ===');
  await page.goto('/construction');
  await page.waitForLoadState('networkidle');
  
  // Check problem statement
  const problemSection = await page.locator('[class*="problem"], [class*="statement"]').first();
  if (await problemSection.isVisible()) {
    const problemText = await problemSection.innerText();
    console.log(`✓ Problem statement visible (${problemText.length} chars)`);
    console.log(`  Text: ${problemText.substring(0, 80)}...`);
  } else {
    console.log('⚠️ Problem statement NOT visible');
  }
  
  // Check Run Agent button and its behavior
  const runBtn = await page.locator('button:has-text("Run")').first();
  if (await runBtn.isVisible()) {
    console.log('✓ Run Agent button visible');
    
    // Check its color/state
    const btnClass = await runBtn.getAttribute('class');
    const isHighlighted = btnClass?.includes('primary') || btnClass?.includes('blue');
    console.log(`  Button styling: ${isHighlighted ? 'Primary color (highlighted)' : 'Default'}`);
  }
  
  // Check for step panels/cards below button
  const stepElements = await page.locator('[class*="step"]').all();
  console.log(`Step elements: ${stepElements.length}`);
  
  if (stepElements.length > 0) {
    for (let i = 0; i < Math.min(3, stepElements.length); i++) {
      const stepText = await stepElements[i].innerText();
      console.log(`  Step ${i+1}: ${stepText.substring(0, 50).replace(/\n/g, ' ')}`);
    }
  }
  
  // Check right panel (one-pager)
  const rightPanel = await page.locator('[class*="pager"], [class*="summary"]').first();
  if (await rightPanel.isVisible()) {
    console.log('✓ One-pager panel visible');
    const panelText = await rightPanel.innerText();
    console.log(`  Content: ${panelText.substring(0, 80).replace(/\n/g, ' ')}`);
  } else {
    console.log('⚠️ One-pager panel NOT visible');
  }

  console.log('\n\n========== END INSPECTION ==========\n');
});
