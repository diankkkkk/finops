"""Business-Wide Risk Assessment (BWRA, AMLR Art. 10 / RSK-001).

Three stages, split by the rule-7 machine/human principle:
  * COMPUTE — aggregate.py + read.py + write.write_assessment: the customer book's champion scores →
    an immutable governance.bwra_assessments snapshot (machine).
  * DRAFT — narrative.py + write.write_draft: an LLM (ai_query) drafts a narrative from a snapshot into
    the append-only audit.bwra_narrative_drafts trace, flagging what it cannot ground (machine).
  * RATIFY — publish.ratify: the MLRO ratifies a draft into the effective-dated, approved-only
    governance.bwra_publications record of account (human).

See modules/risk_engine/docs/risk_engine_next.md §2.
"""
