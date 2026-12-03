# Manual deploy steps

Everything the bundle can deploy is in `databricks.yml` + `resources/`:

| Bundle resource | File |
|---|---|
| Job `build_pc_genie_ontology` (notebooks 01-08) | `resources/build_ontology.yml` |
| AI/BI dashboard `loss_ratio_reserve_health` | `resources/dashboard.yml` |
| Databricks App `genie_ontology_app` | `resources/app.yml` |

The pieces below are **not** deployed by `bundle deploy`. Each is either created by a notebook in the build
job or needs a person. Run order and commands are in `README.md`.

## Created by the build job, not declared as bundle resources

| Component | Created by | Why it is not a bundle resource |
|---|---|---|
| **Genie Agents** (5, one over the `raw_` twin) | notebook 07, Genie REST API; registered in the `ontology_genie_agents` table | The Agents read tables and metric views that the build job creates *after* `bundle deploy`. Their definitions are generated at run time from live Unity Catalog metadata, and the app, `scripts/ab_test.py` and `scripts/teardown.sh` read the registry table. Databricks CLI v1.19.0 does have a `genie_spaces` bundle resource; moving the Agents onto it is possible but has not been tried here. |
| **Domains, subdomains, governed tag policies** | notebook 05, account-level REST APIs | Account-level objects shared with other demos. Notebook 05 creates the parent `Acme Mutual` domain only if it is missing (`create_parent_domain`), leaves an existing one untouched, and has no delete calls. Removing old domains or tags is a separate, manual step (ADR-0008). |
| **Tables, metric views, masks / row filters, Volume** | notebooks 01-08 | Built from generated data inside the provisioned schema; the bundle never creates or drops the schema. |

## Needs a person

1. **Bind the provisioned app, once** (so the bundle manages it and `bundle destroy` removes it):
   `databricks bundle deployment bind genie_ontology_app <app-name> -t dev --profile <profile>`
2. **Pages: import and publish** (27 Pages) - see the steps below. The pipeline task `u10_pages_load_and_publish` is a
   placeholder that succeeds without doing anything; it will load and publish the Pages once the public Pages API is
   available (targeted with Pages GA, 2026-11-09).
3. **Domain slots:** the account caps domains at 1000. Notebook 05 checks that the parent plus subdomains fit before creating anything and stops if not; freeing slots is a human decision.
4. **Account groups** `acme_pc_claims_pii_readers` and `acme_pc_all_states` (used by the masking / row-filter demo).
5. **Preview toggles** (Domains and Discover Page, Pages Beta): account / workspace admin, no API.

## Importing and publishing the Pages by hand

Notebook 06 stages the source material in the volume
`/Volumes/<catalog>/<schema>/ontology_sources/pages/` (`glossary_all.md`, plus `terms/` with one file per term).

1. Download `glossary_all.md` from the volume (Catalog Explorer, or `databricks fs cp dbfs:/Volumes/<catalog>/<schema>/ontology_sources/pages/glossary_all.md .`).
2. In the workspace: **Discover → Pages → Create page**, open the **Genie Code** pane (icon, upper right), click
   **Bulk import pages**.
3. Attach `glossary_all.md` (attach files, or add context from the volume) and tell Genie Code:
   > Create exactly 27 Pages, one per entry. An entry is a `##` term heading immediately followed by a `**Domain:**`
   > line; any other `##` heading inside an entry (such as Definition) is a section of that Page's body, not a
   > separate Page. File each Page under the subdomain named in its `Domain:` line. Use the `Synonyms:` and
   > `Description:` lines as the Page's structured fields and the rest as the body. Keep the tables intact. Link
   > `@Name` references to the matching Page, and `@mv_` / `@gld_` / `@slv_` / `@dim_` references to the Unity Catalog
   > object of that name.
4. Review the proposals and resolve any flag. Expect flags on "Gross vs Net of Reinsurance" and "Accident Year vs
   Calendar Year": both are deliberately two-concept comparison Pages. Expected split: 14 Actuarial, 7 Claims,
   5 Underwriting, 1 Reinsurance.
5. Genie Code creates all of them as **drafts**. Drafts are visible only to their owner, so publish each Page
   (**Discover → Pages → State: Draft** → open a Page → **Publish**). The docs describe publishing one Page at a time.
6. Check: **State: Published** shows 27. Then ask Genie One the central question
   ("What was Acme Mutual's loss ratio for Commercial General Liability, accident year 2025?") and look for the Page
   citation. Name Acme Mutual: this account is shared, Pages are account-wide, and an unnamed "our loss ratio" can match
   another team's "Loss Ratio" Page (it did: it cited a Commercial Auto Page).
   Page citations are a Genie One behaviour; the Genie Agents queried by the app's A/B tab may not return them.

You need curator permission on the domain (workspace admins have it by default) and the Pages Beta preview enabled.

### What the bulk import does not do

Genie Code reports these after an import. They are limits of the tool, not failures:

- **Links between Pages in different subdomains are not created.** It links only within a subdomain (for example
  Loss Ratio to Case Reserve is skipped). Each Page body still names the related terms. Add the cross-links by hand
  if you want them.
- **`Sources` stays empty.** That field accepts only `https://` links, and the glossary's `Sources:` lines name
  tables. The tables are already listed under Related assets.
- **Drafts are not published.** Publish each one.

If the import reports a table it could not find, compare the name with `SHOW TABLES IN <catalog>.<schema>`. A Page that
names a table the importer cannot find loses that link. Notebook 06 now fails the stage when a Page names a missing
table, so this should not recur; the first import had three Pages (Catastrophe Loss, Large Loss Threshold, Gross vs Net
of Reinsurance) naming `dim_*` tables that are really `gld_dim_*`. For those Pages, add the real table under Related
assets, and correct the table name in the body text where the Page mentions it.

## Known gaps in the Page content

Checked against the real metric views and tables on 2026-10-30. These Pages name identifiers that are not real
measures, columns or tables, so they describe a measure the metric views do not have. Large Loss Threshold had the same
problem and has been corrected. The rest are still to be fixed (use the real measure where one exists; otherwise say
the figure is not a governed measure and name the inputs it is computed from):

| Page | Names that do not exist |
|---|---|
| Accident Year vs Calendar Year | `calendar_month`, `calendar_year` |
| Closed Without Payment | `closed_with_payment_ratio`, `cwp_claim_count` |
| Earned Exposure | `earned_car_years`, `earned_house_years`, `earned_payroll_hundreds` |
| Gross vs Net of Reinsurance | `gross_earned_premium` |
| Loss Adjustment Expense | `alae_paid`, `ulae_allocated` |
| Loss Development Factor | `ldf_age_to_age`, `ldf_age_to_ultimate` |
| Rate Change | `earned_rate_change_pct`, `written_rate_change_pct` |
| Reopened Claim | `claim_closure_rate`, `reopen_rate` |
| Reserve Strengthening | `valuation_period` |
| Retention and Persistency | `policy_retention_rate`, `premium_persistency_rate` |
| Severity | `severity_cwp` |
| Subrogation and Salvage | `net_paid_loss`, `salvage_recovered`, `subrogation_recovered` |

Once the public Pages API is available, fix the text in notebook 06 and let notebook 10 apply it.

## Revisit when Pages is GA and Genie Agents return citations

The app was made accurate for today's product: Page citations are a Genie One feature and Genie Agents do not return
them. When the public Pages API ships (targeted with Pages GA) and Agents start citing Pages:

1. **Pipeline:** implement `notebooks/10_pages_load_and_publish.py`. First clean out the Pages that were imported by
   hand (the API step would otherwise create duplicates), then load and publish all Pages from `ontology_pages`, and
   fix the Page content listed above. Consider more specific titles (for example "Acme P&C Loss Ratio"), because
   Pages are account-wide and another team already has a published "Loss Ratio" Page.
2. **App wording** that was changed to say "Genie One cites, Agents do not yet": the Proof tab lede and its
   "Agents do not return Page citations yet" note (`Surfaces.tsx`), `WHAT_TO_LOOK_FOR` (`genie.py`), the Explainer and
   Diagrams text, the Pages tab lede, and the Ladder pill "defined by Page" (`Ladder.tsx`, `ontology.py` rung 5).
3. **Citations in the A/B tab** need no code change: the app already shows any citation Genie returns.

## Not part of this demo

Knowledge Assistants, Supervisor Agents, Vector Search and model-serving endpoints are not used (out of scope in
the demo's scope), so there is nothing to deploy for them.
