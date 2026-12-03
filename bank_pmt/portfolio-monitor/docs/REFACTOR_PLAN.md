# Refactor Plan — Demo Hub Generalization Roadmap

> Internal planning notes for generalizing this demo for Demo Hub submission.
> User-facing documentation lives in the repo-root `README.md`.

## What This Demo Shows

A **Private Equity portfolio monitoring platform** on Databricks, covering:

1. **Data Foundation** — Medallion architecture (Bronze/Silver/Gold) with SCD Type 2, Auto Loader ingestion, Lakehouse Federation (legacy DW migration story)
2. **Governance & Trust** — Unity Catalog, lineage, RLS, column masking, Delta Sharing
3. **Portfolio Analytics & Quant** — Risk scorecards, Genie Space for natural language SQL, Python quant notebooks (VaR, Monte Carlo, correlation)
4. **Document Intelligence & AI Agents** — PDF KPI extraction from quarterly packages, covenant monitoring, multi-agent supervisor cascade
5. **Operations** — DABs deployment, system tables monitoring, R-to-Python migration path

## Architecture

- **Lakeflow Declarative Pipeline** (`ironshore_lakehouse_pipeline.py`) — 14 bronze, 8 silver (SCD2), 7 gold MVs + ML features
- **ML Notebooks** (`notebooks/`) — Credit risk training, batch scoring, quant analytics
- **AI Agents** (`agents/`) — Financial expert + supervisor agent for portfolio monitoring
- **Databricks App** (`App/`) — React + FastAPI portfolio monitor dashboard
- **DAB Bundle** (`databricks.yml`) — Full deployment config (pipeline, jobs, app, orchestration)

## Refactoring Checklist

### Phase 0: Infrastructure — AWS FE-VM Workspace + Federation

#### Why AWS (not Azure)

The original demo ran on an Azure FE-VM workspace. Azure FE-VM has a **tenant sharing problem** that makes it unsuitable for a shared Demo Hub asset:

- Other Databricks employees get: *"Selected user account does not exist in tenant 'Databricks Field Eng Vending Machine'"*
- Every user must: (1) request tenant invite via Opal (`azure.dbfieldengvendingmachine.tenant.databricks-invite-only`), (2) accept invite, (3) do a first login
- **This cannot be bypassed** — confirmed by Greg Wood (FE Infra): "it's how our internal Azure account works, imposed by security"
- Parth Rampal's direct answer when asked for a workaround: *"In Azure? No. You'll have to use AWS."*
- Philip Jones raised scaling concern: FE vibe-coded demos (Apps, Genie) can't easily reach Sales colleagues on Azure

**AWS FE-VM uses Databricks-native identity** — any `@databricks.com` user can be added directly. No tenant friction.

Sources: `#field-infra` threads from Sascha Saumer, Romy Li, Amr Ali, Philip Jones (channel `C09BYLB13KQ`)

#### Federation on AWS: Replacing Oracle with RDS PostgreSQL

The original demo used Lakehouse Federation to an Azure-hosted Oracle database (simulating the "consolidate 2 legacy Oracle DWs" story). On AWS, we replace this with **RDS PostgreSQL** — same Federation concept, different source. The demo narrative becomes generic: "consolidate legacy data warehouses into the Lakehouse."

**Workspace and RDS setup:**

- [ ] Deploy an **AWS FE-VM Stable** workspace via `go/fevm` — stable workspaces persist (sandbox auto-deletes in 2 weeks)
- [ ] Create an **RDS PostgreSQL** instance in the **aws-field-eng** account (`997819012307`) — this is the Databricks FE AWS account, not a personal account. You get AWS console access via the field eng account.
- [ ] Pre-load RDS with a subset of "legacy warehouse" data (fund positions, historical NAV, investor allocations) to simulate the federated source

**Networking — connecting the workspace to RDS:**

There are two compute paths for Federation queries, each with different networking requirements:

| Compute Type | What's Needed | Complexity |
|-------------|---------------|-----------|
| **Classic compute** | RDS must be reachable from the workspace VPC. Security groups on FE-VM Classic only allow Databricks control plane ports by default. Port 5432 (PostgreSQL) may need to be opened — Carlos del Castillo already requested this and Parth said "we can work on enabling egress on this port." | Medium — requires FE Infra to add an SG rule |
| **Serverless compute** | Requires **NCC (Network Connectivity Configuration) + Serverless PrivateLink**. Michael Saltzman (Cloud Infra SSA) confirmed: "for serverless to connect to RDS privately you will need serverless privatelink." On FE-VM you'd need account console access to create the NCC. | Higher — NCC setup required |

**Recommended approach (path of least resistance):**

1. **Make the RDS publicly accessible** with a security group that allows inbound 5432 only from the workspace's NAT IP range. This is a demo environment, not production — publicly accessible RDS with IP-restricted SG is perfectly fine.
2. Create the UC Federation connection pointing to the public RDS endpoint.
3. Federation queries work from both classic and serverless compute without any VPC peering or NCC.

**If private connectivity is needed later:**
- Ask FE Infra (Greg Wood / Parth Rampal in `#field-infra`) to open port 5432 egress on the stable workspace's security group
- Or use a sandbox workspace where you have account console access to configure NCC yourself (but sandboxes auto-delete in 2 weeks)

**Recent SCP issues to be aware of:** In late April 2026, security added new SCP policies to the sandbox account that broke S3 access for AWS services (CloudFormation, Lambda, Managed Flink). These were largely resolved — the SCP was removed from `aws-sandbox-field-eng`. Stable workspaces (`aws-field-eng`) were not affected. If you hit unexpected permission errors, check `#field-infra` for current status.

Sources: Slack threads in `#field-infra` (`C09BYLB13KQ`), `#field-eng-cloud-resources` (`C01BSLQER45`), `#field-demos` (`C04QYUJDZJP`)

#### Phase 0 Task List

- [ ] Request AWS FE-VM Stable workspace via `go/fevm`
- [ ] Provision RDS PostgreSQL in `aws-field-eng` (same region as workspace)
- [ ] Make RDS publicly accessible with SG restricted to workspace NAT IPs
- [ ] Load legacy DW sample data into RDS (fund positions, historical NAV, investor allocations)
- [ ] Create UC Federation connection to RDS
- [ ] Validate Federation queries from both classic and serverless compute
- [ ] Update `databricks.yml` with new workspace details

---

### Phase 1: De-identify (Ironshore (Generic))
- [ ] Rename `ironshore_lakehouse_pipeline.py` -> `pe_lakehouse_pipeline.py`
- [ ] Rename `DEMO_PLAN.md` -> `DEMO_PLAN.md` and generalize narrative
- [ ] Replace all `ironshore_capital_catalog` catalog references with a parameterized catalog name (e.g., `pe_portfolio_hub`)
- [ ] Replace workspace IDs, pipeline IDs, app URLs in `databricks.yml` and `asset_registry.json`
- [ ] Update `generate_data.py` — keep the 14 real PE-backed companies (they're public info from SEC filings) but remove any customer framing
- [ ] Update `generate_pdfs.py` — remove firm-specific headers/branding
- [ ] Rename `diagrams/ironshore_platform.*` -> `diagrams/pe_platform.*`
- [ ] Update `App/` — remove customer branding, generalize to "PE Portfolio Monitor"
- [ ] Clean `WORKSPACE_NOTES.md` and `APP_PERMISSIONS.md` of workspace-specific refs
- [ ] Remove `rebuild_federation.sh` (workspace-specific) or generalize
- [ ] Remove `update_drawer.js`, `update_panel.js`, `update_commentary.sql`, `replace_quant.py`, `regenerate_commentary.py` (one-off patch scripts)
- [ ] Update Federation pipeline code to point to RDS PostgreSQL instead of Oracle

### Phase 2: Demo Hub Packaging
- [ ] Write a DRD (Demo Review Document) — story-first, business-friendly
- [ ] Record 2-5 min explainer video
- [ ] Ensure DAB is self-contained and installable (`databricks bundle deploy`)
- [ ] Add `setup.sh` or equivalent to bootstrap (create catalog/schemas, provision RDS, upload sample data, deploy)
- [ ] Create FEIP ticket and log on FE Innovation Board (`go/feip/board`)
- [ ] Publish to GitHub (Databricks EMU or public)
- [ ] Submit via Demo Catalog app (`go/demohub`)
- [ ] Get Lead SA review (Financial Services vertical)

### Phase 3: Polish
- [ ] Add architecture diagram to README (generalize from `diagrams/`)
- [ ] Parameterize cloud provider (primary: AWS, optional: Azure/GCP)
- [ ] Add `.gitignore` for generated_data, .venv, __pycache__, .databricks
- [ ] Consider dbdemos integration if scope warrants it

## Files to Refactor (Core Demo Assets)

| File | Purpose | Refactor Needed |
|------|---------|----------------|
| `ironshore_lakehouse_pipeline.py` | Lakeflow Declarative Pipeline (Bronze->Silver->Gold+ML) | Rename, parameterize catalog, swap Oracle federation for RDS PostgreSQL |
| `databricks.yml` | DAB bundle config | Parameterize all workspace refs |
| `generate_data.py` | Synthetic data generator (14 real PE companies) | Remove customer framing |
| `generate_pdfs.py` | Quarterly package PDF generator | Remove customer branding |
| `upload_to_volumes.py` | Upload parquet + PDFs to UC Volumes | Parameterize catalog |
| `setup_workspace.sql` | Creates schemas and volumes | Parameterize catalog |
| `setup_column_masking.sql` | RLS + column masking setup | Parameterize catalog |
| `notebooks/` | ML training, batch scoring, quant analytics | Parameterize catalog |
| `agents/` | Financial expert + supervisor agent | Parameterize catalog |
| `App/` | React + FastAPI portfolio monitor | Remove customer branding |
| `DEMO_PLAN.md` | Demo narrative/script | Generalize to generic PE audience |

## Files to Delete (One-off Patches)

These were used to fix/update the Ironshore-specific deployment and are not needed:
- `rebuild_federation.sh`
- `regenerate_commentary.py`
- `replace_quant.py`
- `update_commentary.sql`
- `update_drawer.js`
- `update_panel.js`

## Demo Hub Requirements (Reference)

- Demos must be installable via a **DAB** (Databricks Asset Bundle) — already structured this way
- **Story-first** approach required — demo sells the platform vision in a business-friendly context
- **DRD** (Demo Review Document) required before submission
- **2-5 min video** with business storytelling
- **GitHub repo** required (FEIP ticket needed)
- Stable demos deploy to **e2-demo-west** (or dedicated FE-VM stable workspace)
- Submit via `go/demohub`, reviewed by Lead SA

## Key Contacts (FE Infra)

- **Greg Wood** — FE Infra lead, workspace policy, SG changes
- **Parth Rampal** — FE-VM infrastructure, networking, port requests
- **Michael Saltzman** — Cloud Infra SSA, serverless networking, NCC/PrivateLink
- **Channel:** `#field-infra` (`C09BYLB13KQ`)

## Original Source

Forked from an internal Capital Markets demo template and customized for Ironshore Capital Partners.
