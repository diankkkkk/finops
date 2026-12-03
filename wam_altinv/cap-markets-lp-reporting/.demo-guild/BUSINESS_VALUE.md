# Business Value — LP / Investor Reporting (Buyside Office of the CFO)

## The Customer Pain

Private-markets Investor Relations teams assemble quarterly LP reports by hand. For every limited partner, every quarter, an analyst pulls the LP's side letter (a PDF a lawyer wrote), reads the fee clause, opens the fund accounting system for capital-account balances, recomputes net IRR and the multiples in a spreadsheet, drops everything into the LP's preferred template, and appends the right regulatory disclosures. Across a book of 57 LP accounts, the terms differ on eight dimensions simultaneously: four fee bases, forty distinct fee rates, most-favoured-nation clauses that silently re-rate one LP when another gets a better deal, three report templates, three delivery cadences, and a different stack of regulatory obligations (SFDR Article 8/9, Form PF, AIFMD) per domicile.

The result is weeks of work per LP, every quarter — and it is not defensible. When an LP asks "why is my management fee different from my side letter?", the answer lives in someone's inbox and a spreadsheet, not in a system that can show its work. There is no single metric implementation: IRR computed in one spreadsheet disagrees with IRR computed in another, and no one can say which is right. There is no chain of custody: "has this number been restated?" requires an email search.

## The Demo Narrative

The demo follows a single LP — a large public pension fund in a buyout fund — from the IR analyst's desk at quarter-end all the way to a signed, delivered, auditable investor letter. The story has four beats.

**Beat 1 — Caught before it goes out.** The IR analyst's monitoring queue surfaces two exceptions out of 57 accounts before any report is sent. The hero LP is being overcharged approximately $1.56M this quarter because an MFN clause in its side letter was never applied. The platform names the clause, the rate, the breach magnitude, and the model version that flagged it — not a black-box anomaly score, but a citable finding an analyst and an auditor can act on.

**Beat 2 — The report assembles itself.** Four specialist agents run in parallel — side letter, capital account, format, regulatory — turning a serial multi-week process into a workflow measured in seconds. The timing lanes in the UI are drawn from real per-agent start and finish timestamps; the speedup is measured, not claimed. The before/after panel shows the raw side-letter PDF next to the structured terms extracted from it: that transformation is what makes bespoke scale, because the terms become data that every downstream workflow reads automatically.

**Beat 3 — An agent that knows when to stop.** For a second LP whose fee basis is genuinely ambiguous in the side letter, the agent declines to compute a number it cannot verify and routes to human review, naming the clause it could not resolve. A control LP assembles clean. For a regulated buyer, one honest refusal is worth more than a fifth happy path — it is the trust the platform is actually selling.

**Beat 4 — Signed, and provable.** Two distinct approver roles (Fund Controller and CFO) sign the report; the persona switcher shows both sides of the same artifact. A versioned restatement trail and a chain-of-custody audit answer "where did this number come from, and has it been restated?" from the platform alone. Two LPs in the same fund, same quarter, near-identical performance, are shown side by side — completely different reports, on seven dimensions, every one of which used to be a manual customisation made by hand.

## Concrete Outcomes

- **Fee recovery.** The platform catches a quarterly overcharge of approximately $1.56M on a single LP account before the report goes out, by reconciling the fee actually charged against the rate the side letter entitles the LP to under an MFN clause. At scale across a book, this is a material compliance and relationship risk eliminated systematically.

- **Cycle time.** Multi-week serial assembly collapses to a governed workflow measured in seconds, with real concurrency demonstrated by overlapping agent timing lanes and a measured parallel speedup.

- **Metric singularity.** Net IRR, DPI, TVPI, RVPI, and MOIC are computed by governed Unity Catalog functions that Genie, the agents, and the application all call. There is no second spreadsheet to disagree with — the reconciliation failure the domain complains about is structurally eliminated.

- **Auditability.** A versioned chain of custody answers "where did this number come from, and has it been restated?" from the platform alone, without an email search. Two-role four-eyes approval is enforced by the workflow, not by convention.

- **Honest escalation.** The agent that declines to assert a fee basis it cannot verify from an ambiguous clause is the governance story in one interaction: the platform knows what it knows, says so, and routes appropriately.

## Target Personas

| Persona | Role in the Demo |
|---|---|
| **IR Analyst** | Monitors the exception queue, reviews assembled drafts, initiates assembly |
| **Fund CFO / Controller** | Approves reports under four-eyes workflow; sees the same governed numbers, different accountability |
| **Fund Accounting / Operations** | Owns the underlying NAV and capital-account book that this application consumes |
| **Compliance Officer** | Owns the regulatory obligation matrix (SFDR, Form PF, AIFMD) that flows automatically into every report |

The primary buyer persona is the **Fund CFO and their IR leadership** — the people accountable for the accuracy and timeliness of LP reporting and for the firm's relationship with its investors.

## Databricks Products Demonstrated

| Product | How It Is Used |
|---|---|
| **Unity Catalog** | Single governance layer for all tables, views, and functions; PII masking enforced at the platform level, not the UI; per-LP retrieval scoping enforced by access control |
| **Unity Catalog Python/SQL Functions** | The single implementation of `fn_xirr`, `fn_dpi`, `fn_rvpi`, `fn_tvpi`, `fn_moic` — called identically by Genie, the agents, and the application |
| **Delta Lake** | Source of truth for all LP data; Change Data Feed enables the Vector Search Delta Sync index |
| **Vector Search** | DELTA_SYNC, HYBRID index over clause-level side-letter chunks, scoped per LP via `account_id` filter — governance designed in, not bolted on |
| **Mosaic AI / AgentBricks** | Supervisor pattern fanning four specialist agents (side letter, capital account, format, regulatory) out concurrently with provenance recording and honest escalation |
| **Genie** | Ad-hoc Q&A over the same governed semantic views and functions the application uses — answers match to the penny because the metric implementation is shared |
| **Databricks Apps** | FastAPI + React 18 / TypeScript workflow application (assemble → review → approve → distribute) with a glass-box view that deep-links to every backend object |
| **Lakebase** | Primary low-latency serving path for the application (SQL Warehouse fallback when not configured) |
| **Databricks Asset Bundles** | Declarative deployment of the UC schema and the application; one config value re-points catalog and schema for the Demo Guild |

## Where This Fits in the Sub-Industry

This demo sits in the **Wealth and Asset Management — Alternative Investments** (`wam_altinv`) sub-vertical, specifically in the **Buyside Office of the CFO** use-case cluster. It is the depth build on LP investor reporting — the second of three applications in the CFO Demo Hub:

- **PRD 1 (sibling):** Fund Operations — produces the fund-accounting foundation (NAV, positions, commitments) and includes a single LP-letter generation feature.
- **PRD 2 (this demo):** LP / Investor Reporting — consumes the fund-accounting foundation and delivers governed, per-LP investor reporting with side-letter extraction, multi-agent assembly, four-eyes approval, restatement, and chain of custody.
- **PRD 3 (planned):** FP&A — consumes the same foundation for internal financial planning and analysis.

The demo is designed to be consumed standalone or as part of the hub. It consumes the fund-ops foundation as a faithful local copy (identical IDs and values), so it never depends on a separate workspace at runtime, and the reconciliation between the two apps is demonstrable from the platform alone.

## The Differentiated Claim

The private-markets industry's LP reporting problem is not a data-volume problem — it is a **bespoke-at-scale** problem. Every LP is different, and the current answer is more analysts. This demo's answer is: make the bespoke terms data (Vector Search over side-letter clauses), enforce a single metric implementation (governed UC functions), and govern the workflow end to end (assembly, approval, restatement, chain of custody). The CFO's job shifts from managing pipelines and reconciling spreadsheets to making decisions on numbers they can defend. That is the Office of the CFO on Databricks.