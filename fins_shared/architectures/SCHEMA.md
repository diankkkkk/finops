# Reference Architecture — Catalog Entry Schema

Defines the structure of each `arch_*/current.md` so a single architecture entry serves **both**
velocity kits and implementation guides. One canonical architecture per pattern; kit and IG for the
same Outcome Map cell bind the same entry (see `../velocity-kits/schema.md` D13-D14 and
`../implementation_guides/schema.md` IG6).

## Folder structure (unchanged, per kit D14)
```
architectures/arch_<pattern_slug>/
  current.md        # live version (this schema)
  changelog.md      # cross-version diffs + migration notes
  diagram.svg/.png  # 3-zone diagram (see DIAGRAM_STYLE.md)
  history/vYYYY.MM.md
```

## Sections

### Existing (keep)
- `# Reference Architecture — [Name] (CURRENT)`
- `## Pattern` — the problem/solution pattern in a few lines
- `## Current Reference Stack` — the products/flow narrative
- `## When to use` / `## When NOT to use`
- `## Common Variations`
- `## Reference Diagrams` · `## Reference Kits` · `## Version policy`

### NEW — structured blocks (added 2026-06-26 for IG §3; kits may also render these)
These give the IG its Section 3 without re-deriving, and give kits a consistent architecture spine.

**`## Platform Layers`** — the canonical layer table (feeds IG §3.1):

| Layer | Databricks Product | Role |
|---|---|---|
| Govern | Unity Catalog | ... |
| Ingest | Lakeflow Connect | ... |
| Transform | Lakeflow Declarative Pipelines | ... |
| Store | Delta Lake / UC tables | ... |
| Serve | Databricks SQL · AI/BI | ... |
| Intelligence | Genie · Agent Bricks · Vector Search | ... |
| Experience | Databricks Apps | ... |
| Orchestrate | Workflows | ... |

(Include only the layers the pattern actually uses.)

**`## Data Flow (Medallion)`** — Bronze/Silver/Gold stages, processing, example tables (feeds IG §3.2).

**`## Governance`** — UC access / masking & RLS / lineage for the pattern (feeds IG §3.3).

**`## WAF Alignment`** — which Well-Architected pillars this pattern satisfies, and the production
considerations beyond the demo (feeds IG §7 and the kit's modernization framing). See
`../well_architected/reference.md`.

## Consumption
- **IG** renders `Platform Layers` → §3.1, `Data Flow` → §3.2, `Governance` → §3.3, `WAF Alignment`
  → §7 (production gap-fill), specialized with demo-actual components.
- **Kit** renders the architecture as reference + the customer-specific before-state + the
  modernization delta framed against `WAF Alignment`.

## Migration (follow-up task, not done in Phase 1)
Backfill the four NEW sections into the existing five entries:
`arch_edw_modernization`, `arch_multi_agent_research_assistant`, `arch_portfolio_risk_analytics`,
`arch_regulatory_stress_testing`, `arch_streaming_cdc_to_lakehouse`. Do this as entries are touched,
or in one pass before the IG generator (Phase 3) goes live. Until backfilled, the IG pilot (Phase 2)
authors these blocks inline for its bound architecture.
