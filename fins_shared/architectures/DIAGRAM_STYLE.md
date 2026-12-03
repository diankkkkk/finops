# Architecture Diagram Style Guide

> Canonical visual style for all `architectures/<name>/diagram.svg` files. Locked 2026-06-05.
> Generator: `tool/velocitykit/render/diagram.py` (renders SVG + sibling PNG).

## Layout — 3 zones, left to right

```
+---------+    +-------------------------------------------+    +---------------+
| SOURCE  | →  |       DATABRICKS DATA INTELLIGENCE PLATFORM |  → | CONSUMPTION   |
| (left)  |    |  ┌─────────────────────────────────────┐   |    | (right)       |
|         |    |  │ COMPUTE & PROCESSING                │   |    |  • SQL        |
|         |    |  ├─────────────────────────────────────┤   |    |  • Genie      |
|         |    |  │ UNITY CATALOG (governance)          │   |    |  • Apps       |
|         |    |  ├─────────────────────────────────────┤   |    |               |
|         |    |  │ OPEN FORMATS · STORAGE              │   |    |               |
|         |    |  └─────────────────────────────────────┘   |    |               |
+---------+    +-------------------------------------------+    +---------------+
```

- **Source (left)** — ingest origin: CDC streams, files, APIs, message buses
- **Middle stack** — Databricks platform, three equal-height horizontal bands:
  - **Compute & Processing (top)** — Databricks services that act on the data (Lakeflow, Lakehouse, AI/BI, Agents, etc.). 4 cells inline, divided by thin vertical lines
  - **Unity Catalog (middle)** — single governance band
  - **Open Formats / Storage (bottom)** — Delta Lake (and optionally Iceberg, Postgres for Lakebase)
- **Consumption (right)** — Databricks SQL, Genie, Apps, downstream APIs

Arrows: Source → middle stack, middle stack → consumption. Single arrow at vertical midpoint.

## Visual specs

| Element | Spec |
|---|---|
| Background | Warm cream `#FAF6F2` |
| Card fill | White `#FFFFFF` |
| Card border | Soft coral `#F0DCD3`, 1px |
| Card shadow | 8% opacity, dy=2, blur=2 |
| Platform outline | Coral `#FF3621`, 1.5px stroke, rx=14 |
| Platform label | All-caps coral `#FF3621`, 10pt bold, letter-spacing 3 |
| Section labels (right-aligned in band) | All-caps muted `#6B7280`, 9pt bold, letter-spacing 2 |
| Product titles | Inter 14–17pt, weight 700, navy `#1B3139` |
| Subtitles | Inter 10–12pt, weight 400, muted `#6B7280` |
| Icons | 40–56px in middle bands, 140px in source panel, 32px in consumption cells (always LEFT of titles) |
| Band height | 108px (all three middle rows equal) |
| Band gap | 10px |
| Canvas | 1600 × 600 viewBox (taller than typical for better in-doc presence) |

## Component selection — most-important rule

**The compute / storage / consumption cells must list the components THIS architecture actually uses, not a generic Databricks platform overview.** A data-engineering streaming-CDC pattern does not include Mosaic AI, Agents, or AI/BI in its compute band; a GenAI research-assistant pattern does not include Lakeflow Enzyme or Delta Sharing as core compute. Two different patterns should produce two different diagrams. If two architectures look identical, one of them is misspec'd.

Rule of thumb: every cell in the diagram should have a corresponding row in the architecture's "Current Reference Stack" table. Conversely, services that aren't in the stack table don't belong in the diagram.

Cell counts can vary: compute supports 2-5 cells (4 is typical, 3 or even 2 is fine when the pattern uses fewer services); consumption supports 1-4. Don't fill cells with components that aren't actually used just to balance the layout.

## Icons

Brand icons live at `tool/velocitykit/render/diagram_assets/icons/`. Sourced from the Databricks brand Slides decks. Modern product icons (Lakehouse, Lakebase, Unity Catalog wheel, Genie diamond, Delta Lake triangle) are the preferred set; legacy line-icons are placeholders only.

**Component → icon mapping** is maintained in the generator call site (the `render_diagram` driver). When adding a new architecture component, either reuse an existing icon or add a new PNG to the assets folder.

## When the diagram deviates from this style

The generator currently fits the streaming-data pattern (Source → Stack → Consumption). Architectures that don't follow this shape (e.g. multi-agent loops, federated query topologies) should be drawn separately. Don't bend this layout to fit a poor match — instead create a sibling diagram with its own style and call out the deviation in the architecture MD.

## Updates

If the visual style changes, update this doc + bump `tool/velocitykit/render/diagram.py` version comment + regenerate all architecture diagrams.
