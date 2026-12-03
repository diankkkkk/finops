# Genie Setup — scripted, no manual UI steps

The Genie space is created and torn down by scripts. There are **no manual UI steps** —
no clicking "Create a space", no pasting a system prompt, no linking tables by hand. All
of that is captured in **`genie/serialized_space.json`** (the space's full definition:
linked tables, system-prompt instructions, and verified example SQL) and applied by the
setup scripts.

## Create (idempotent)
```bash
python setup/genie_setup.py
```
- Finds an existing space by title and returns its id if present (safe to re-run).
- Otherwise creates the space from `genie/serialized_space.json` over `${WAREHOUSE_ID}`,
  which links all 15 gold tables + `mv_*` views, sets the **ATLAS TOKENIZED BANKING
  INTELLIGENCE** system prompt, and loads the verified example questions/SQL.
- Prints the `space_id` — capture it into the app env as `GENIE_SPACE_ID`
  (the app also runs without it, via the Foundation Model fallback, so this never blocks).

Run as part of the whole build with `python setup/setup_all.py` (Genie is the final step;
skip with `TD_SKIP_GENIE=1`). Env: `DATABRICKS_CONFIG_PROFILE`, `WAREHOUSE_ID`,
`GENIE_SPACE_TITLE` (default "Atlas Tokenized Banking Intelligence"), `GENIE_SPACE_DESC`.

## Tear down
```bash
python setup/teardown.py --yes      # trashes the space (among catalog + Lakebase)
```
Removes every space matching the title (`trash-space`), so re-runs leave no orphans.

## What the space contains (all set by the script)
- **Tables** — `gold.transaction_360`, `customer_risk_360`, `aml_alerts`,
  `reconciliation_status`, `liquidity_positions`, `cross_rail_activity`,
  `executive_metrics`, the `mv_*` metric views, and `reference.{customers,accounts,wallets}`.
- **System prompt** — the ATLAS analyst instructions (cross-rail definitions, grounding
  rules, answer style). Source of truth: `genie_agent_instructions.md`; embedded in
  `serialized_space.json`.
- **Example questions + SQL** — verified queries (e.g. the Acme $50M transaction, cross-rail
  AML, liquidity) in `serialized_space.json`.

## Editing the space definition
To change instructions, tables, or example SQL, edit the space once in the workspace, then
re-export the definition so the change is captured for scripted re-creation:
```bash
databricks api get "/api/2.0/genie/spaces/<space_id>?include_serialized_space=true" \
  | python3 -c "import sys,json; print(json.load(sys.stdin)['serialized_space'])" \
  > genie/serialized_space.json
```
The other `genie/*.md` files (ontology, business terms, join relationships, sample
questions) are **reference documentation** for authoring — not manual setup steps.

## Verify
```bash
python setup/verify.py          # data readiness in UC
python setup/genie_setup.py     # prints the space id; open it in Genie and ask a question
```
