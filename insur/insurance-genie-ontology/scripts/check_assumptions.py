#!/usr/bin/env python3
"""Local pre-flight check on the actuarial assumption tables in notebooks/01_generate_bronze.py.

Runs in under a second with no cluster. It exists because the assumption tables are plain Python
literals, and the bugs they produce — a tuple that grew a field, a peril whose sub-line does not
exist, a rate that implies a $91,000 general liability policy — are cheap to catch here and expensive
to catch on a cluster three notebooks later.

    python3 scripts/check_assumptions.py

Exits non-zero on any failure, so it can go in CI or a pre-commit hook.
"""
from __future__ import annotations

import pathlib
import re
import sys

NB = pathlib.Path(__file__).resolve().parent.parent / "notebooks" / "01_generate_bronze.py"

# Mean exposure units per term, matching the generator's distributions. Used only to sanity-check
# that the derived rate implies a believable average premium.
# NOTE: keep in step with the exposure_units expressions in notebooks/01_generate_bronze.py. If they
# drift apart this check silently validates the wrong thing.
MEAN_UNITS = {
    "Private Passenger Auto": 1.85,    # 1 + floor(u * 2.6)
    "Homeowners": 1.0,
    "Farm & Ranch": 1.0,
    "Businessowners (BOP)": 1.0,
    "Commercial Auto": 3.0,            # 1 + floor(u * 5)
    "General Liability": 450.0,        # $1k of receipts, lognormal mean -> small commercial
    "Workers Compensation": 2200.0,    # $100 of payroll, lognormal mean -> small commercial
}

# Believable average annual premium per term, by sub-line.
PREMIUM_BANDS = {
    "Private Passenger Auto": (600, 3000),
    "Homeowners": (700, 4000),
    "Farm & Ranch": (900, 8000),
    "Businessowners (BOP)": (600, 6000),
    "Commercial Auto": (3000, 40000),
    "General Liability": (2000, 60000),
    "Workers Compensation": (2000, 90000),
}


def load_literals():
    src = NB.read_text()
    ns: dict = {}
    for name in ("LOBS", "CWP_RATE", "PERILS"):
        m = re.search(rf"^{name} = (\[.*?\n\]|\{{.*?\}})", src, re.S | re.M)
        if not m:
            sys.exit(f"FAIL: could not find `{name}` literal in {NB.name}")
        exec(f"{name} = {m.group(1)}", ns)
    return ns["LOBS"], ns["CWP_RATE"], ns["PERILS"]


def main() -> int:
    LOBS, CWP_RATE, PERILS = load_literals()
    errors: list[str] = []

    def check(ok, msg):
        print(f"  [{'PASS' if ok else 'FAIL'}] {msg}")
        if not ok:
            errors.append(msg)

    print(f"Checking assumptions in {NB.name}\n")

    # 1 — arity. This is the class of bug that a syntax check cannot see.
    check(all(len(t) == 7 for t in LOBS),
          f"LOBS rows have 7 fields (found {sorted({len(t) for t in LOBS})})")
    check(all(len(t) == 7 for t in PERILS),
          f"PERILS rows have 7 fields (found {sorted({len(t) for t in PERILS})})")
    if errors:
        print("\nArity is wrong; later checks would be meaningless.")
        return 1

    # 2 — portfolio shares must sum to 1.0, or the LOB mix is silently skewed.
    total = sum(t[3] for t in LOBS)
    check(abs(total - 1.0) < 1e-9, f"portfolio shares sum to 1.0 (found {total:.6f})")

    # 3 — every peril must belong to a declared sub-line, or its losses have no premium behind them
    #     and every ratio involving that sub-line is wrong.
    lob_subs = {t[1] for t in LOBS}
    orphans = {t[0] for t in PERILS} - lob_subs
    check(not orphans, f"every peril maps to a declared sub-line (orphans: {sorted(orphans)})")

    # 4 — every sub-line needs at least one peril, or it writes premium and never has a claim.
    peril_subs = {t[0] for t in PERILS}
    lonely = lob_subs - peril_subs
    check(not lonely, f"every sub-line has at least one peril (missing: {sorted(lonely)})")

    # 5 — every tail class used by a peril must have a CWP rate and a development pattern.
    tails = {t[5] for t in PERILS}
    check(tails <= set(CWP_RATE), f"all tail classes have a CWP rate (unknown: {sorted(tails - set(CWP_RATE))})")

    # 6 — derived rates must imply believable average premiums. This is what caught the original
    #     $38-per-$1k-of-receipts general liability rate, which implied a $91,000 policy.
    pp: dict[str, float] = {}
    for sub_lob, peril, freq, sev, sigma, tail, alae in PERILS:
        pp[sub_lob] = pp.get(sub_lob, 0.0) + freq * sev * (1.0 - CWP_RATE[tail])

    print(f"\n  {'sub-line':26}{'pure prem':>11}{'tgtLR':>7}{'catld':>7}{'rate/unit':>12}{'avg premium':>13}")
    for lob, sub_lob, unit, share, target_lr, cat_load, thresh in LOBS:
        rate = (pp[sub_lob] / target_lr) * (1.0 + cat_load)
        prem = rate * MEAN_UNITS[sub_lob]
        lo, hi = PREMIUM_BANDS[sub_lob]
        mark = "" if lo <= prem <= hi else f"  <-- outside {lo:,}-{hi:,}"
        print(f"  {sub_lob:26}{pp[sub_lob]:>11.2f}{target_lr:>7.2f}{cat_load:>7.2f}"
              f"{rate:>12.2f}{prem:>13,.0f}{mark}")
        if mark:
            errors.append(f"{sub_lob} implied average premium {prem:,.0f} outside {lo:,}-{hi:,}")

    # 6b — PREMIUM mix, which is not the same thing as the policy-count mix in LOBS.
    #
    # This check exists because of a real bug. `portfolio_share` is a share of policy COUNT, so when
    # general liability and workers compensation carried mid-market average premiums, commercial lines
    # silently became ~75% of premium and Homeowners plus Farm fell to 10%. Nothing in the data looked
    # wrong at line level - annual loss ratios were fine - but a catastrophe measured against a tiny
    # property denominator produced an 858% quarterly loss ratio.
    #
    # Acme Mutual is a personal-lines-led carrier, so personal lines must dominate premium, not just
    # policy count.
    weights = {}
    for lob, sub_lob, unit, share, target_lr, cat_load, thresh in LOBS:
        rate = (pp[sub_lob] / target_lr) * (1.0 + cat_load)
        weights[sub_lob] = share * rate * MEAN_UNITS[sub_lob]
    tot_w = sum(weights.values())

    print(f"\n  {'sub-line':26}{'% of premium':>14}")
    for lob, sub_lob, *_ in LOBS:
        print(f"  {sub_lob:26}{100 * weights[sub_lob] / tot_w:>13.1f}%")

    personal = sum(w for (lob, s, *_), w in
                   ((t, weights[t[1]]) for t in LOBS) if lob in ("Personal Auto", "Homeowners"))
    home_farm = sum(w for (lob, s, *_), w in
                    ((t, weights[t[1]]) for t in LOBS) if lob in ("Homeowners", "Farm & Ag"))
    print()
    check(personal / tot_w >= 0.30,
          f"personal lines are >=30% of premium (found {100 * personal / tot_w:.1f}%)")
    check(home_farm / tot_w >= 0.15,
          f"home+farm are >=15% of premium, so a catastrophe has a real denominator "
          f"(found {100 * home_farm / tot_w:.1f}%)")
    biggest = max(weights, key=weights.get)
    check(weights[biggest] / tot_w <= 0.35,
          f"no single sub-line exceeds 35% of premium (largest: {biggest} "
          f"{100 * weights[biggest] / tot_w:.1f}%)")

    # 7 — target loss ratios must be plausible permissible loss ratios.
    for lob, sub_lob, unit, share, target_lr, cat_load, thresh in LOBS:
        if not 0.45 <= target_lr <= 0.80:
            errors.append(f"{sub_lob} target loss ratio {target_lr} outside 0.45-0.80")
    print()
    check(all(0.45 <= t[4] <= 0.80 for t in LOBS), "all target loss ratios within 0.45-0.80")

    # 8 — liability perils must be longer-tailed and fatter-tailed than property perils, or the
    #     central long-tail-versus-short-tail argument does not hold.
    liab = [t for t in PERILS if t[5] in ("LONG", "VERY_LONG")]
    prop = [t for t in PERILS if t[5] == "SHORT"]
    check(liab and prop and (sum(t[4] for t in liab) / len(liab)) > (sum(t[4] for t in prop) / len(prop)),
          "liability perils have higher severity sigma than short-tail perils")
    check(any(t[5] == "VERY_LONG" for t in PERILS),
          "at least one VERY_LONG peril exists (the long-tail trap depends on it)")

    print(f"\n{'=' * 70}")
    if errors:
        print(f"{len(errors)} problem(s):")
        for e in errors:
            print(f"  x {e}")
        return 1
    print("All assumption checks passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
