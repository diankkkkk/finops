// AC-4 per-screen DOM audit, pasted into chrome-devtools evaluate_script on each screen.
// Returns the facts the walkthrough README records: coworker-ds classes on buttons and status,
// how many separate places paint amber, any red button, the footer, and simulated badges.
() => {
  const AMBER = ["rgb(180, 83, 9)", "rgb(255, 171, 0)"];
  const isRed = (c) => {
    const m = c.match(/rgba?\((\d+), (\d+), (\d+)(?:, ([\d.]+))?\)/);
    if (!m || (m[4] !== undefined && Number(m[4]) === 0)) return false;
    const [r, g, b] = [Number(m[1]), Number(m[2]), Number(m[3])];
    return r > 180 && g < 110 && b < 90;
  };
  const amberEls = [];
  for (const el of document.querySelectorAll("body *")) {
    const cs = getComputedStyle(el);
    if (cs.display === "none" || cs.visibility === "hidden") continue;
    const paints = [cs.color, cs.backgroundColor, cs.borderTopColor, cs.borderLeftColor];
    const hasBorder = parseFloat(cs.borderTopWidth) > 0 || parseFloat(cs.borderLeftWidth) > 0;
    const hit = AMBER.includes(cs.color) || AMBER.includes(cs.backgroundColor) || (hasBorder && paints.slice(2).some((p) => AMBER.includes(p)));
    if (hit && !amberEls.some((a) => a.contains(el)) && el.getClientRects().length) amberEls.push(el);
  }
  const buttons = [...document.querySelectorAll("button")];
  const text = document.body.innerText;
  return {
    path: location.pathname,
    buttons: buttons.map((b) => ({ text: b.innerText.trim().slice(0, 40), cls: b.className })),
    nonDsButtons: buttons.filter((b) => !b.classList.contains("dc-btn")).map((b) => b.innerText.trim().slice(0, 40) || b.getAttribute("aria-label")),
    redButtons: buttons.filter((b) => isRed(getComputedStyle(b).backgroundColor)).map((b) => b.innerText.trim()),
    statusPills: document.querySelectorAll(".dc-status").length,
    haltBanners: document.querySelectorAll(".dc-halt").length,
    auditTrails: document.querySelectorAll(".dc-audit, [class*=\"dc-audit\"]").length,
    idChips: document.querySelectorAll(".dc-idchip").length,
    xrayTags: document.querySelectorAll(".src-tag, [class*='xray']").length,
    amberCount: amberEls.length,
    amberWhere: amberEls.map((e) => `${e.tagName.toLowerCase()}.${String(e.className).slice(0, 40)}: ${e.innerText.trim().slice(0, 30)}`),
    footer: text.includes("All vendor scores simulated. Score and recommendation only; the issuer authorization host decides."),
    simulatedBadges: (text.match(/\bsimulated\b/gi) || []).length,
    productNames: ["Model Serving", "Lakebase", "MLflow", "Unity Catalog", "AI Gateway"].filter((p) => text.includes(p)),
    emDashes: (text.match(/—/g) || []).length,
    toggles: document.querySelectorAll("[data-testid='reveal-toggle']").length,
  };
}
