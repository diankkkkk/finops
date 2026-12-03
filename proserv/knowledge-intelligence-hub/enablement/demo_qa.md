# Demo Q&A — Knowledge Intelligence Hub

Companion to the [demo script](demo_script.md).

## 5-minute version

1. **Home** — the problem and the four personas (30 sec).
2. **Sanitize** — triage route + confidence, Auto-clear, one before/after
   redaction, the learning loop (2 min).
3. **Discover** — Recommended scope, one filter, one keyword search (1.5 min).
4. **Assistant** — *Which practices have the most stale Tier-2 content?* (1 min).

## Assistant questions

| Question | What it shows |
|---|---|
| *Which practices have the most stale Tier-2 content?* | Genie over knowledge-health data — Risk & Regulatory leads |
| *How many documents are in the intake inbox versus the published knowledge base?* | Genie — 100 vs 155 |
| *What share of the knowledge base is stale?* | Health KPI from Genie |
| *Find precedents for a cloud migration engagement* | Vector Search with citations |
| *Show me post-merger integration case studies* | Vector Search with citations |
| *Which documents contain personal or health data?* | Sensitivity view of the corpus |

## Likely customer questions

- **Where are the documents stored?** Raw and sanitized files in Unity Catalog
  Volumes; extracted text and metadata in Delta tables; app state (queue,
  taxonomy, tags, labels, audit) in Lakebase.
- **Is anything discoverable before it's cleared?** No — only the sanitized,
  approved version is published to Discover.
- **How does the triage model improve?** Reviewer decisions become labels; a
  weekly retrain promotes a new version only if it is at least as safe.
- **Can it use our own taxonomy?** Yes — edit it in the Taxonomy Manager and
  re-tag everything with one click.
- **How do you connect to our sources?** Lakeflow Connect or the source's own
  export into a UC Volume; the demo simulates the connectors.
- **What stops sensitive content leaking?** AI redaction with an independent
  second check, human approval before publishing, and Unity Catalog
  entitlements on everything that is discoverable.
