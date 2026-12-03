# Databricks Genie Ontology Demo — Insurance P&C

## Business Value Reference Guide

---

## Executive Summary

This demo proves that **Databricks Genie Ontology** — the governed semantic layer in Unity Catalog — is what transforms natural-language data access from a compelling demonstration into something a regulated property and casualty insurer can actually trust and deploy. The argument is made not by assertion, but by measurement: one question, nine escalating levels of ontology maturity, every answer a live query, converging from a confidently wrong number to a correct, cited, governed one.

The demo moves the conversation from *"can your AI answer questions about our data?"* — a claim every vendor makes — to *"can your AI answer questions the way our actuaries define them, and show its source?"* — a capability almost nobody can demonstrate.

---

## The Customer Pain

### The Ambiguity Problem Predates AI

Insurance analytics has always suffered from definitional fragmentation. The loss ratio — the single most important metric in P&C insurance — has **at least six defensible answers** from the same underlying data:

- Paid losses vs. case-incurred vs. ultimate (including IBNR)
- Gross of reinsurance vs. net of ceded
- Accident-year basis vs. calendar-year basis
- Including vs. excluding catastrophe events
- With vs. without allocated loss adjustment expense
- Uncapped vs. capped at large-loss thresholds

For decades, human analysts filled these definitional gaps from memory and institutional knowledge. A dashboard reader sees a chart titled "Loss Ratio by Line" and silently applies the right convention. This worked because the consumer was human.

### Why AI Makes This Critical

When the consumer is a machine, that silent gap-filling breaks entirely. A large language model cannot reach a definition trapped inside a Tableau data source, a Power BI DAX measure, or a LookML model. So it re-derives meaning from column names — which is a polite way of saying it guesses. And it guesses with total confidence, with no indication of which of six defensible answers it chose.

On a long-tail line like Commercial General Liability, the difference between the naive answer and the correct answer is not marginal. At twelve months of development, a GL book has paid roughly 20% of its ultimate losses. A paid-basis answer reads as unusually good news. The ultimate-basis answer — the one an actuary would actually use — is approximately **five times higher**. One of these answers leads to "write more of this business." The other leads to a reserve deficiency.

### The Semantic Layer Displacement Problem

The deeper structural issue is architectural: for thirty years, meaning lived in the BI tool. Tableau data sources, Power BI datasets, LookML models, and Business Objects universes each held their own definition of "loss ratio." This created four compounding problems:

1. **N tools → N definitions.** Each tool independently defines the same metric, and they drift apart silently over time.
2. **Definitions are trapped behind one query engine.** A Python notebook cannot use Tableau's definition. An AI agent certainly cannot.
3. **Governance splits in two.** Unity Catalog governs the table; the BI tool governs the meaning. Access rules defined in the BI layer evaporate when someone queries the table directly.
4. **The AI consequence.** An agent that cannot reach governed semantics re-derives them from raw schema — and answers confidently from whatever it finds.

The fix is not a smarter model. It is moving the meaning down to the data layer, where every consumer — including the AI — reads the same definition.

---

## Target Persona and Audience

This demo is designed for multiple stakeholders at a P&C insurance carrier, each with a distinct takeaway:

| Audience | What They Need to Walk Away With |
|---|---|
| **Enterprise / Data Architects** | The governance model, and how to run ontology as a program rather than a one-time project |
| **Actuarial & Underwriting Leadership** | Their own vocabulary — loss ratio bases, accident year, IBNR, LDF — respected, enforced, and cited by the AI |
| **Data Platform Engineers** | The actual artifacts: metric view YAML, domain tag APIs, ABAC function definitions, eval benchmark patterns |
| **Chief Data / Analytics Officers** | The "run it as a program" scorecard: coverage across all 20 ontology components, data validation gate, eval pass rate |
| **Compliance / Risk Officers** | Governance that survives the AI layer: column masks and row filters that apply to Genie queries, not just direct table access |

The demo is structured as a self-contained 5–10 minute narrative for a live drive, with depth available on every tab for the questions that follow.

---

## The Demo Narrative

### The Cold Open: Six Answers

The demo opens not with a product pitch, but with a problem demonstration. The central question is posed:

> **"What was our loss ratio for Commercial General Liability, accident year 2025?"**

Six toggles — numerator basis, LAE treatment, reinsurance, time basis, catastrophe treatment, large-loss capping — produce six different numbers from the same underlying rows. The spread is approximately five times between the lowest and highest defensible answer. Nobody in this scenario is lying. Nobody has bad data. The ambiguity existed before anyone wrote a line of SQL.

The line that lands: *the problem is not the AI. The problem is that the question has no answer without a definition.*

### The Maturity Ladder: The Centerpiece

A nine-rung slider shows the same question answered at escalating levels of ontology maturity. Each rung is a live query — no staged results, no pre-recorded answers.

The honest shape of the climb is part of the argument:

- **Rungs 0–1** (raw tables, then comments and constraints): The answer is wrong — paid losses over written premium on a long-tail line, reading as good news.
- **Rung 2** (metric views): A real loss ratio appears, but six bases exist with no rule about which applies.
- **Rungs 3–4** (synonyms, domains): The number does not move. These rungs make the answer *reachable in any dialect* and *scoped to the right assets* — necessary, but not sufficient. The demo shows these rungs as flat and explains why, rather than fabricating movement.
- **Rung 5** (Pages): **The decisive jump.** A governed Page states that long-tail lines are reported on an ultimate basis. The agent applies that rule, returns the correct answer, and **cites the Page** — so the reasoning is checkable, not merely confident.
- **Rungs 6–8** (certification, instructions, eval benchmark): The number holds. These rungs keep the answer correct when the data is rebuilt, when the question shifts, or when someone else asks. The plateau is the point.

The total movement — from the naive paid-basis answer to the correct ultimate-basis answer — represents the difference between a book that looks healthy and a book that is bleeding.

### The Proof: Governed vs. Ungoverned Side by Side

The same question is asked of two Genie Agents simultaneously — one backed by the full ontology, one pointed at a genuinely ungoverned copy of the same data with cryptic column names, no comments, no metric views, and no instructions.

Both answers are shown. Both SQL queries are shown. The ungoverned agent's query is visible — pattern-matching against column names, reaching for the deprecated legacy view, returning a low paid-basis number with total confidence. The governed agent cites the Loss Ratio Page, explains that GL is long-tail, and returns the ultimate-basis answer.

The audience is not asked to trust that the ungoverned agent guessed. They can read the SQL.

### The Program View: Ontology Health

For the architect in the room: a scorecard showing coverage across all 20 ontology components, counted from the workspace rather than from intent. Failing data-validation checks are shown, not hidden. A demo arguing for trustworthy AI that conceals its own failures has already lost the argument.

---

## Business Value and Concrete Outcomes

### Quantified Risk Reduction

The five-times spread between the naive and correct loss ratio answer is not a constructed edge case. It is an emergent property of how long-tail commercial lines actually develop. A General Liability book at twelve months of development has paid approximately 20% of its ultimate losses. An AI system that answers on a paid basis without knowing this is not slightly wrong — it is systematically wrong in a direction that encourages adverse selection.

The demo includes five planted analytical stories that are only discoverable through the ontology:

1. **The catastrophe distortion**: A fictional hailstorm makes one quarter's calendar-year loss ratio look catastrophic while the accident-year ex-cat ratio is near plan. The ontology knows the difference; a raw query does not.
2. **The long-tail trap**: Commercial GL accident-year 2025 shows a low paid loss ratio and a materially higher ultimate loss ratio. The gap is undeveloped IBNR — invisible without a development basis rule.
3. **The reserve-strengthening signal**: Personal Auto bodily injury in select states shows paid losses flat and case-incurred climbing. Only visible when comparing accident years at equal maturity — which the governed agent knows to do.
4. **The gross/net inversion**: A cat quarter shows a loss ratio above 100% gross and near plan net of reinsurance. Both are correct; they belong in different conversations.
5. **The mix-shift masking**: A stable blended loss ratio concealing deterioration in a specific channel-tier combination — only surfaced through subdomain scoping.

### Governance That Survives the AI Layer

The demo addresses the question that decides whether any of this is deployable at a regulated carrier: does governance survive the AI layer?

Column masks on claimant identifiers and row filters scoping access by state are demonstrated to apply to Genie queries, not just direct table access. The same user who cannot see masked data in a SQL query cannot see it through the AI. This is the difference between a governance model and a governance theater.

### The Convergence Benefit

When semantics live in Unity Catalog rather than in individual BI tools, every consumer reads the same definition:

- The AI/BI dashboard and the Genie Agent compute loss ratio identically — they cannot disagree, because they read the same metric view.
- A Power BI report and a Python notebook and a Genie conversation all resolve "AY LR" to the same governed measure.
- An actuary's definition of "ultimate loss ratio for long-tail lines" is encoded once, in a Page, and applied consistently across every surface.

The BI tools become consumers of one definition rather than owners of competing ones.

---

## Databricks Products Demonstrated

This demo exercises the following Databricks products and capabilities in an integrated, end-to-end scenario:

### Unity Catalog — Semantic Layer (Genie Ontology)

The human-modeled layer of the Genie Ontology, exercised across all documented components:

- **Metric Views**: Five governed KPI views with six separately named loss-ratio bases as distinct measures. No measure named bare "loss ratio" — the ambiguity is structurally unrepresentable. 110 synonyms across the views resolve actuarial jargon to governed measures.
- **Table and Column Comments**: Business-language descriptions on every gold table and column, enabling correct join inference and field disambiguation.
- **PK/FK Constraints**: Declared key relationships across the star schema, preventing double-counting and incorrect joins.
- **Domains and Subdomains**: A parent domain with four subdomains organized by business function (Underwriting, Claims, Actuarial, Reinsurance), scoping agents to the right assets rather than the entire workspace.
- **Governed Tags**: The tag primitive underlying domains, with the subdomain independence behavior demonstrated as a teaching point.
- **Pages**: 27 governed term definitions covering the contested P&C vocabulary — Loss Ratio, Accident Year vs. Calendar Year, IBNR, Loss Development Factor, Earned Car Year, Gross vs. Net of Reinsurance, and more. Each Page carries synonyms, related assets, and sources. Pages are what enable Genie to cite a definition rather than merely assert a number.
- **Certification and Deprecation**: The certified metric view and a deprecated legacy view with genuinely wrong logic coexist in the same schema. Certification is what steers the agent toward the right source when both look plausible.
- **ABAC — Column Masks and Row Filters**: Per-user access controls demonstrated to survive the AI layer.

### Genie

- **Genie Agents**: Four curated agents scoped to their respective subdomains, with instructions encoding the business rules from the Pages. A fifth agent pointed at the ungoverned twin serves as the control group.
- **Genie One**: The unified plain-English entry point that fuses modeled and inferred context, citing Pages in answers.
- **Eval Benchmark**: A 30-question benchmark with expected answers, making quality measurable rather than asserted.
- **Verified Answers**: Human-approved question/SQL pairs for the highest-stakes questions.

### AI/BI Dashboards

An executive Loss Ratio and Reserve Health dashboard reading the same metric views the Genie Agents answer from. The dashboard and the AI cannot disagree — they share a single governed definition. This is the O20 proof point: governed consumption across both AI and BI surfaces.

### Databricks Apps

The interactive demo surface is deployed as a Databricks Apps application, running as the signed-in viewer (forwarded OAuth token) so ABAC controls apply to the person looking at the screen.

### Delta Lake and Unity Catalog

The full medallion architecture — bronze synthetic generation through silver conformation to gold analytics-ready facts — with lineage traceable from raw tables through metric views to the dashboard and agents.

---

## Where This Fits in the Insurance Sub-Industry

### The P&C Analytics Maturity Journey

P&C carriers are at an inflection point. The combination of social inflation, catastrophe frequency, and reserve development uncertainty has made definitional precision more consequential than at any point in the past decade. At the same time, the pressure to democratize data access — to let underwriters, actuaries, and claims managers ask questions without waiting for IT — has never been higher.

The Genie Ontology demo addresses the specific failure mode that emerges at this intersection: an AI system that answers quickly but answers wrong, in a direction that is hard to detect and consequential to act on.

### The Regulatory Dimension

Regulated carriers face a specific version of this problem. An AI system that produces different answers to the same question depending on which tool asks it — or that cannot explain which definition it used — is not deployable in a regulatory context. The demo's emphasis on citation (Genie citing the Page that governed its answer), on showing the SQL, and on governance that survives the AI layer directly addresses the auditability requirement.

### The Actuarial Credibility Requirement

Actuaries are the hardest audience for any data demo. The synthetic data in this demo is generated from actuarial first principles — frequency times severity times development, never back-solved from a target loss ratio — specifically because back-solved data produces internally inconsistent triangles that an actuary identifies in thirty seconds. The data passes 33 actuarial plausibility checks, including LDF monotonicity, paid-to-ultimate ratios by line and maturity, and frequency and severity bands by peril.

The demo is designed so that an actuary in the room cannot find an implausible number — and if they look for one, they find the validation gate that would have caught it.

### Multi-Line Complexity as the Core Argument

The choice to include both short-tail lines (Personal Auto physical damage, Homeowners property) and long-tail lines (Commercial General Liability, Workers Compensation) in a single book is not incidental. It is the structural requirement for the central argument. A single loss ratio definition cannot serve both. Auto physical damage is effectively settled within months; GL claims pay out over five to seven years. The same "loss ratio" question has a materially different correct answer depending on which line is being discussed — and that difference is only expressible through a governed semantic layer that knows which basis applies to which line.

This is the argument that resonates with multi-line carriers: not that AI is useful for simple questions, but that it can be trusted for the complex ones — the ones where definitional precision is the difference between a correct answer and a consequential error.

---

## The Honest-Demo Principle

The demo's subject is trustworthiness, so the demo itself is built to the same standard:

- **No hard-coded numbers.** Every figure is a live query. Change the data and the demo changes.
- **The Maturity Ladder does not fake a smooth climb.** Only four of nine rungs move the number. The rest make the answer reachable, scoped, trustworthy, or provable. The flat rungs are shown as flat, with an explanation of what they actually buy.
- **The "before" case is real.** The ungoverned agent queries a genuinely ungoverned copy of the same data — not a strawman. A skeptic can read its SQL.
- **Failing checks are shown, not hidden.** The health scorecard publishes data-validation results including any check that does not pass.

A demo arguing for trustworthy AI that conceals its own limitations has already lost the argument it is trying to make.

---

*All data in this demo is synthetic and illustrative. No real policyholder data, no PII, and nothing here constitutes actuarial work product. Reserve figures are illustrative chain-ladder projections, not a reserve opinion.*