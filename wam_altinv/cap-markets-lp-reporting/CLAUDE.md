# AI assistant instructions — cap-markets-lp-reporting

## Non-negotiables
1. **Never hard-code a catalog, schema, warehouse id, Lakebase instance, or
   Vector Search endpoint.** Everything goes through `config/demo_config.py`.
   `python scripts/validate.py --config-lint` fails the build otherwise. This is
   what makes the Demo Guild re-point a one-value change.
2. **Run `python scripts/validate.py` at every phase gate** — the whole suite,
   not just the new checks. A later phase must not silently break an earlier
   invariant.
3. **Metrics have one implementation.** IRR/DPI/TVPI/RVPI live in UC functions.
   Genie, the agents, and the app all call them. Never re-implement.
4. **Numbers must tie to fund-ops.** Σ capital calls = `contributed_usd`,
   Σ distributions = `distributed_usd`, TVPI numerator = `total_value_usd`,
   `ownership_pct` = 100.00% per fund. These are invariants, not guidelines.
5. **Story gates are real gates.** A phase is done when correctness AND story
   pass (see `../../plans/VALIDATION.md`).

## Context
- Plans: `../../plans/06_master_plan.md` (current), `VALIDATION.md`,
  `DATA_CONTRACT.md`, `CONVENTION.md`, `RECON_findings.md`.
- Audience is a **customer**, so realism matters: an IR professional will
  sanity-check a 4.7-year-old buyout fund's DPI in their head.
- Deliverable is an **ILPA v2.0** investor letter (10 sections; QTD/YTD/ITD ×
  LP/fund/GP grain).
