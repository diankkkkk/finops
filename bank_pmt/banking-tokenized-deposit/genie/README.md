# Genie Configuration: Atlas Tokenized Banking Intelligence

This directory contains the configuration and semantic definitions for **Atlas Tokenized Banking Intelligence**, the Genie agent that powers natural-language question answering over the Tokenized Deposit Control Tower data warehouse.

## Purpose

Genie is a governed AI agent that translates business questions into SQL against a curated semantic layer (gold tables + metric views). This configuration defines:

- **Agent identity & instructions**: How Genie understands tokenized banking, cross-rail settlement, AML, and liquidity
- **Business ontology**: The 13 core concepts and their relationships
- **SQL knowledge**: Authoritative join paths between gold/silver/reference tables
- **Grounding examples**: Real questions + SQL queries demonstrating how Genie reasons

## Files

| File | Purpose |
|------|---------|
| `genie_agent_instructions.md` | Agent prompt & domain definitions (for Genie setup UI) |
| `genie_ontology.md` | Business concepts (13 nodes) and relationship graph |
| `genie_business_terms.md` | Glossary of technical terms and AML rules |
| `genie_join_relationships.md` | SQL join keys between all tables (reference, silver, gold) |
| `genie_sample_questions.md` | 30+ real questions grouped by topic (executive, transaction, AML, liquidity, reconciliation) |
| `genie_example_sql.sql` | Verified SQL for ~10 hardest questions |
| `genie_setup.md` | Step-by-step guide to create the Genie space & agent in the workspace |

## Quick Start

1. **Read** `genie_setup.md` for workspace setup steps.
2. **Copy** the instructions from `genie_agent_instructions.md` into the Genie agent prompt.
3. **Paste** the ontology from `genie_ontology.md` into the Genie dashboard config.
4. **Test** with sample questions from `genie_sample_questions.md`.
5. **Reference** `genie_example_sql.sql` if Genie's SQL answers need validation.

## Data Model

**Catalog**: `tokenized_deposits_demo`  
**Schemas**: `reference` (static), `silver` (enriched), `gold` (analytics)  
**Metric views**: 12 KPIs (totals, alerts, rates, liquidity) for fast executive queries

## Key Concepts for Genie

- **Tokenized deposit**: A blockchain-settled payment (stablecoin-like) representing a 1:1 backed core deposit
- **Cross-rail**: Activity involving both tokenized + traditional (SWIFT/FEDWIRE/ACH) in a tight time window (AML signal)
- **Critical AML**: Score >= 80 (CRITICAL band) — immediate investigation required
- **Reconciliation**: Blockchain transaction must match core banking posting within amount + timestamp tolerance
- **Liquidity**: Available funds at each location/currency, decomposed by rail (traditional vs. tokenized)

## Genie Space ID

After creating the Genie space/agent in the workspace, capture the `GENIE_SPACE_ID` from the space settings URL. Store it in the app config or environment for the Lakebase AI investigator integration.

Example: `genie-abc12345-def67890`
