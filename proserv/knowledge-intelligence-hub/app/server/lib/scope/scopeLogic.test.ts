/*
 * Faithful port of scope-logic.test.js → vitest. The reference test is the
 * acceptance criteria: 702 anchor combinations, 6 personas, 702 override fuzz
 * cases, plus graph/companion/override invariants.
 */
import assert from 'node:assert';
import { test } from 'vitest';
import * as L from './scopeLogic';

const { buildScopes, REGIONS, INDUSTRIES, PRACTICES, SUBS, PERSONAS, GRAPHS, P, I, R } = L;

const subset = (a: string[], b: string[]) => a.every((x) => b.includes(x));

function invariants(out: L.BuildResult, label: string, ok: (c: boolean, m: string) => void) {
  const { narrow, recommended: rec, broaden: br } = out.scopes;
  ok(narrow.regions.length === 1 && narrow.industries.length === 1 && narrow.practices.length === 1, label + ': narrow is 1/1/1');
  ok(narrow.subIndustries.length >= 1 && narrow.subIndustries.length <= 3, label + ': narrow has 1-3 sub-industries');
  ok(subset(narrow.subIndustries, SUBS[narrow.industries[0]]), label + ': narrow subs belong to the industry');
  (['regions', 'industries', 'practices', 'subIndustries'] as const).forEach((k) => {
    ok(subset(narrow[k], rec[k]), label + ': narrow within recommended (' + k + ')');
    ok(subset(rec[k], br[k]), label + ': recommended within broaden (' + k + ')');
    ok(new Set(br[k]).size === br[k].length, label + ': no duplicates in broaden ' + k);
  });
  ok(rec.regions.length <= 2 && rec.industries.length === 1 && rec.practices.length <= 2, label + ': recommended caps');
  ok(br.regions.length <= 3 && br.industries.length <= 3 && br.practices.length <= 3, label + ': broaden caps');
  ok(rec.subIndustries.length === SUBS[rec.industries[0]].length, label + ': recommended has all sub-industries');
  ok(br.regions.every((r) => REGIONS.includes(r)) && br.industries.every((i) => INDUSTRIES.includes(i)) && br.practices.every((p) => PRACTICES.includes(p)), label + ': valid values');
  ok(rec.available || JSON.stringify(rec.regions) === JSON.stringify(narrow.regions), label + ': recommended distinct or flagged');
  ok((narrow.count ?? 0) <= (rec.count ?? 0) && (rec.count ?? 0) <= (br.count ?? 0), label + ': counts non-decreasing');
}

test('scope-logic reference suite', () => {
  let checks = 0;
  const ok = (cond: boolean, msg: string) => { checks++; assert.ok(cond, msg); };

  // 1. Graph sanity: every node has >= 2 neighbours with weight >= 0.35
  (['region', 'industry', 'practice'] as const).forEach((dim) => {
    const nodes = dim === 'region' ? REGIONS : dim === 'industry' ? INDUSTRIES : PRACTICES;
    nodes.forEach((n) => {
      const strong = nodes.filter((m) => m !== n && GRAPHS[dim](n, m) >= 0.35).length;
      ok(strong >= 2, dim + ' node "' + n + '" has >=2 neighbours at 0.35+ (has ' + strong + ')');
    });
  });

  // 2. All 702 anchor combinations using only the HR profile (no engagements)
  let combos = 0;
  REGIONS.forEach((region) => INDUSTRIES.forEach((industry) => PRACTICES.forEach((practice) => {
    const out = buildScopes({ primary: { region, industry, practice }, engagements: [] });
    invariants(out, region + '/' + industry + '/' + practice, ok);
    ok(out.anchor.region === region && out.anchor.industry === industry && out.anchor.practice === practice, 'anchor equals profile when no engagements');
    combos++;
  })));

  // 3. Personas
  PERSONAS.forEach((p) => invariants(buildScopes(p), p.name || 'persona', ok));

  // 4. Determinism
  const a = JSON.stringify(buildScopes(PERSONAS[0]).scopes), b = JSON.stringify(buildScopes(PERSONAS[0]).scopes);
  ok(a === b, 'deterministic');

  // 5. Companion rule: only Corporate Strategy <-> M&A reach 0.80
  (['CS', 'MA'] as const).forEach((k) => {
    const other = k === 'CS' ? P.MA : P.CS;
    const out = buildScopes({ primary: { region: R.EUR, industry: I.CR, practice: P[k] } });
    ok(out.scopes.recommended.practices.includes(other), 'companion for ' + P[k]);
  });
  const opOut = buildScopes({ primary: { region: R.EUR, industry: I.CR, practice: P.OP } });
  ok(opOut.scopes.recommended.practices.length === 1, 'Operations has no companion');

  // 6. Engagement signal can change the anchor and the extras
  const shifted = buildScopes({
    primary: { region: R.EUR, practice: P.CS, industry: I.CR },
    engagements: [
      { status: 'active', region: R.NA, practice: P.CS, industry: I.CR, subIndustry: 'Luxury' },
      { status: 'active', region: R.NA, practice: P.CS, industry: I.CR, subIndustry: 'Luxury' }],
  });
  ok(shifted.anchor.region === R.NA, 'engagements outweigh the profile when stronger');

  // 7. Personal signal lifts a region the graph alone would exclude
  const prof = { primary: { region: R.EEMA, practice: P.RC, industry: I.FS } };
  const graphOnly = buildScopes(prof).scopes.broaden.regions;
  const withSignal = buildScopes(Object.assign({}, prof, {
    engagements: [
      { status: 'active', region: R.EEMA, practice: P.RC, industry: I.FS, subIndustry: 'Banking' },
      { status: 'active', region: R.EEMA, practice: P.RC, industry: I.FS, subIndustry: 'Banking' },
      { status: 'active', region: R.EEMA, practice: P.RC, industry: I.FS, subIndustry: 'Banking' },
      { status: 'active', region: R.APAC, practice: P.RC, industry: I.FS, subIndustry: 'Banking' },
      { status: 'active', region: R.APAC, practice: P.RC, industry: I.FS, subIndustry: 'Banking' }],
  })).scopes.broaden.regions;
  ok(!graphOnly.includes(R.APAC) && withSignal.includes(R.APAC), 'signal admits APAC for a user who works there');

  // 8. The cap holds even when many regions qualify
  ok(buildScopes({ primary: { region: R.EUR, practice: P.CS, industry: I.CR } }).scopes.broaden.regions.length === 3, 'broaden regions capped at 3');

  // ---------- Override layer ----------
  const emily = PERSONAS[0];
  const withOv = (p: L.Profile, overrides: L.OverridesInput, extra?: Partial<L.Profile>): L.Profile =>
    Object.assign({}, p, extra || {}, { overrides });
  const base0 = buildScopes(emily);

  // 9. Pin
  const pinned = buildScopes(withOv(emily, { pins: { industries: [I.HC], regions: [R.APAC] } }));
  ok(pinned.scopes.recommended.industries.includes(I.HC) && pinned.scopes.broaden.industries.includes(I.HC), 'pinned industry in recommended and broaden');
  ok(pinned.scopes.recommended.regions.includes(R.APAC) && pinned.scopes.broaden.regions.includes(R.APAC), 'pinned region in recommended and broaden');
  ok(JSON.stringify(pinned.scopes.narrow) === JSON.stringify(base0.scopes.narrow), 'narrow is never changed by pins');
  ok(pinned.scopes.recommended.subIndustries.length === SUBS[I.CR].length + SUBS[I.HC].length, 'recommended includes all sub-industries of a pinned industry');
  (['regions', 'industries', 'practices', 'subIndustries'] as const).forEach((k) => {
    ok(subset(pinned.scopes.narrow[k], pinned.scopes.recommended[k]) && subset(pinned.scopes.recommended[k], pinned.scopes.broaden[k]), 'nesting with pins (' + k + ')');
  });
  base0.scopes.broaden.regions.forEach((r) => ok(pinned.scopes.broaden.regions.includes(r), 'pins never displace ' + r));

  // 10. Pinning something already included changes nothing
  const noop = buildScopes(withOv(emily, { pins: { regions: [R.EEMA] } }));
  ok(JSON.stringify(noop.scopes.recommended.regions) === JSON.stringify(base0.scopes.recommended.regions), 'pin of an already-included value is a no-op');

  // 11. Pin limit
  const many = buildScopes(withOv(emily, { pins: { regions: [R.APAC, R.LA, R.GC, R.NA, R.EEMA] } }));
  ok(many.warnings.some((w) => /first 3 pinned/.test(w)), 'pin limit warns');
  ok(many.overrides.pins.region.length === 3, 'pins truncated to 3');

  // 12. Hide
  ok(base0.scopes.recommended.regions.includes(R.EEMA), 'baseline recommended region is EEMA');
  const hidden = buildScopes(withOv(emily, { hides: { regions: [R.EEMA] } }));
  ok(!hidden.scopes.recommended.regions.includes(R.EEMA) && !hidden.scopes.broaden.regions.includes(R.EEMA), 'hidden region absent from recommended and broaden');
  ok(hidden.scopes.recommended.regions.length === 2 && hidden.scopes.recommended.regions.includes(R.NA), 'next-best region fills the hidden slot');
  const hiddenCompanion = buildScopes(withOv(emily, { hides: { practices: [P.MA] } }));
  ok(!hiddenCompanion.scopes.recommended.practices.includes(P.MA), 'a hidden companion practice is not added');

  // 13. Anchor cannot be hidden; pin+hide conflict resolves to the pin
  const anchorHide = buildScopes(withOv(emily, { hides: { regions: [R.EUR] } }));
  ok(anchorHide.warnings.some((w) => /anchor and cannot be hidden/.test(w)) && anchorHide.scopes.narrow.regions[0] === R.EUR, 'anchor cannot be hidden');
  const conflict = buildScopes(withOv(emily, { pins: { regions: [R.APAC] }, hides: { regions: [R.APAC] } }));
  ok(conflict.warnings.some((w) => /pin wins/.test(w)) && conflict.scopes.recommended.regions.includes(R.APAC), 'pin wins over hide');

  // 14. Excluded engagements are removed from the evidence
  const excl = buildScopes(withOv(emily, { excludedEngagements: ['Northstar — EMEA Market Entry', 'Nordic Grocery Growth Strategy'] }));
  ok(JSON.stringify(excl.scopes.narrow.subIndustries) === JSON.stringify(['Specialty & Big-Box Retail']), 'excluded engagements no longer shape Narrow sub-industries');

  // 15. Locked primary beats engagement evidence
  const naHeavy = {
    primary: { region: R.EUR, practice: P.CS, industry: I.CR }, engagements: [
      { status: 'active', region: R.NA, practice: P.CS, industry: I.CR, subIndustry: 'Luxury' },
      { status: 'active', region: R.NA, practice: P.CS, industry: I.CR, subIndustry: 'Luxury' }],
  };
  ok(buildScopes(naHeavy).anchor.region === R.NA, 'unlocked: engagements win');
  ok(buildScopes(Object.assign({}, naHeavy, { locks: { region: true } })).anchor.region === R.EUR, 'locked primary wins');

  // 16. Fuzz: pin + hide on every anchor combination keeps every invariant
  let fuzz = 0;
  REGIONS.forEach((region) => INDUSTRIES.forEach((industry) => PRACTICES.forEach((practice) => {
    const pin = REGIONS.find((r) => r !== region)!, hide = PRACTICES.find((p) => p !== practice && p !== P.MA)!;
    const out = buildScopes({ primary: { region, industry, practice }, overrides: { pins: { regions: [pin] }, hides: { practices: [hide] } } });
    const { narrow, recommended: rec, broaden: br } = out.scopes;
    (['regions', 'industries', 'practices', 'subIndustries'] as const).forEach((k) => ok(subset(narrow[k], rec[k]) && subset(rec[k], br[k]), 'fuzz nesting ' + k));
    ok(rec.regions.includes(pin) && br.regions.includes(pin), 'fuzz: pin present');
    ok(!rec.practices.includes(hide) && !br.practices.includes(hide), 'fuzz: hide absent');
    ok((narrow.regions.length === 1 && !narrow.regions.includes(pin)) || pin === region, 'fuzz: narrow unaffected by pin');
    ok(br.regions.length <= 3 + 1 && br.practices.length <= 3, 'fuzz: caps plus at most the pins');
    fuzz++;
  })));

  // eslint-disable-next-line no-console
  console.log('OK: ' + checks + ' checks passed, ' + combos + ' anchor combinations verified, ' + fuzz + ' override fuzz cases, ' + PERSONAS.length + ' personas verified.');
});
