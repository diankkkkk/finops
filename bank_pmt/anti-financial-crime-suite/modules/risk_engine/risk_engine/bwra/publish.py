"""BWRA publication — ratify an agent-drafted narrative into the effective-dated record of account.

The rule-7 HUMAN half: an MLRO reviews an agent draft (audit.bwra_narrative_drafts, written by the
draft job) and ratifies it into governance.bwra_publications. bwra_publications is
``reference_effective`` and structurally approved-only — there is NEVER a persisted draft row here, so
an unapproved assessment can never go effective (the contract's structural gate). Ratify is the ONLY
writer of this table.

``ratify`` is fail-closed:
  * the pinned bwra_assessment_id MUST resolve to a real snapshot (no publication over a phantom figure);
  * the supersede that closes the prior current row MUST partition by (scope, scope_entity_id), or an
    entity publication would corrupt a concurrent group publication's current row (the contract's
    denormalized-scope invariant);
  * both statements run so a later read via v_bwra_current sees exactly one current row per scope.
"""
from __future__ import annotations

from agent_framework.schema import fq

from .write import _sql_num, _sql_str  # shared literal helpers (single source)


def ratify(
    spark, catalog: str, *,
    bwra_version: str,
    bwra_assessment_id: str,
    scope: str,
    scope_entity_id: str,
    assessment_date: str,
    next_review_date: str,
    narrative: str,
    published_by: str,
    union_ra_reference: str | None = None,
    union_ra_version: str | None = None,
    national_ra_reference: str | None = None,
    national_ra_version: str | None = None,
    methodology_reference: str | None = None,
) -> None:
    """Supersede the current publication for (scope, scope_entity_id) and insert the ratified one.

    Fail-closed: raises if bwra_assessment_id does not resolve to a real bwra_assessments snapshot.
    The two writes (supersede + insert) leave exactly one current row (effective_to IS NULL) per scope.
    """
    exists = spark.sql(
        f"SELECT count(*) AS n FROM {fq(catalog, 'governance', 'bwra_assessments')} "
        f"WHERE bwra_assessment_id = {_sql_str(bwra_assessment_id)}"
    ).collect()[0]["n"]
    if not exists:
        raise RuntimeError(
            f"ratify: bwra_assessment_id {bwra_assessment_id!r} does not exist in "
            f"{fq(catalog, 'governance', 'bwra_assessments')} — cannot publish over a phantom snapshot (fail-closed)")

    # 1. Close the prior current publication for THIS scope only (partition-safe supersede).
    spark.sql(
        f"UPDATE {fq(catalog, 'governance', 'bwra_publications')} "
        f"SET effective_to = current_timestamp() "
        f"WHERE scope = {_sql_str(scope)} AND scope_entity_id = {_sql_str(scope_entity_id)} "
        f"AND effective_to IS NULL")

    # 2. Insert the ratified publication (approved-only — this row IS the human sign-off).
    cols_vals = {
        "bwra_version": _sql_str(bwra_version),
        "bwra_assessment_id": _sql_str(bwra_assessment_id),
        "scope": _sql_str(scope),
        "scope_entity_id": _sql_str(scope_entity_id),
        "assessment_date": f"to_date({_sql_str(assessment_date)})",
        "next_review_date": f"to_date({_sql_str(next_review_date)})",
        "narrative": _sql_str(narrative),
        "union_ra_reference": _sql_str(union_ra_reference),
        "union_ra_version": _sql_str(union_ra_version),
        "national_ra_reference": _sql_str(national_ra_reference),
        "national_ra_version": _sql_str(national_ra_version),
        "methodology_reference": _sql_str(methodology_reference),
        "published_by": _sql_str(published_by),
        "effective_from": "current_timestamp()",
        "effective_to": "NULL",
    }
    cols = ", ".join(cols_vals)
    vals = ", ".join(cols_vals.values())
    spark.sql(f"INSERT INTO {fq(catalog, 'governance', 'bwra_publications')} ({cols}) VALUES ({vals})")
