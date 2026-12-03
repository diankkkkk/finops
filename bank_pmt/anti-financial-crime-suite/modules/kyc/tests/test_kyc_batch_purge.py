"""full_refresh purge scoping — the destructive path must stay scoped to the batch's own population.

_purge_kyc_batch_output deletes the batch's silver-backed KYC gold output so a re-run regenerates the
whole population. The safety contract (verified here against the emitted SQL, no Spark needed):
  * every DELETE is scoped to customers in silver.customers — live walk-ins (minted KYC-* ids with no
    silver row) are NEVER in the predicate, so they survive;
  * screening_checks deletes ONLY onboarding rows (transaction_id IS NULL) — the screening module's
    transaction screens (multi-writer table) are preserved;
  * beneficial_owner_verifications (keyed by beneficial_owner_id) is scoped via a join back to the
    entity's silver membership;
  * all 8 KYC-owned batch tables are covered.
A regression here would either wipe real live onboardings or the screening module's rows — both severe.
"""
from __future__ import annotations

from kyc.orchestration import batch_onboard as bo


class _FakeTable:
    def __init__(self, n):
        self._n = n

    def count(self):
        return self._n


class _FakeSpark:
    """Records every spark.sql(...) call; table().count() returns a fixed number so purge can report."""
    def __init__(self):
        self.sql_calls = []

    def sql(self, q):
        self.sql_calls.append(q)
        return _FakeTable(0)

    def table(self, fq):
        return _FakeTable(10)


def _deletes(spark):
    return [q for q in spark.sql_calls if q.strip().upper().startswith("DELETE")]


def test_purge_covers_every_batch_output_table():
    spark = _FakeSpark()
    bo._purge_kyc_batch_output(spark, "afc_suite_dev_x", "gold")
    deletes = _deletes(spark)
    all_tables = bo._BATCH_OUTPUT_TABLES + bo._BATCH_AUDIT_TABLES
    assert len(deletes) == len(all_tables)
    for table, _ in all_tables:
        assert any(f".{table} " in d or f".{table}\n" in d or d.rstrip().endswith(f".{table}") or
                   f"{table} WHERE" in d for d in deletes), f"no DELETE for {table}"


def test_the_gates_own_record_is_purged_from_the_audit_schema():
    """The control's record lives in `audit`, not the KYC schema, so a full_refresh that skipped it would
    leave gate rows for customers whose verdicts were deleted."""
    spark = _FakeSpark()
    bo._purge_kyc_batch_output(spark, "afc_suite_dev_x", "gold")
    cc = [d for d in _deletes(spark) if "compliance_checks" in d]
    assert cc, "no DELETE for audit.compliance_checks"
    assert "audit.compliance_checks" in cc[0], f"purged from the wrong schema: {cc[0]}"


def test_every_delete_is_scoped_to_silver_population():
    spark = _FakeSpark()
    bo._purge_kyc_batch_output(spark, "afc_suite_dev_x", "gold")
    for d in _deletes(spark):
        # a live walk-in's minted id is never named; the scope is always silver.customers membership
        assert "silver.customers" in d, f"unscoped DELETE (would hit live walk-ins): {d}"


def test_screening_checks_preserves_transaction_screens():
    spark = _FakeSpark()
    bo._purge_kyc_batch_output(spark, "afc_suite_dev_x", "gold")
    sc = [d for d in _deletes(spark) if ".screening_checks " in d or ".screening_checks\n" in d]
    assert len(sc) == 1
    # onboarding rows only — transaction screens (transaction_id NOT NULL) are left intact
    assert "transaction_id IS NULL" in sc[0]


def test_bo_verifications_scoped_via_entity_join():
    spark = _FakeSpark()
    bo._purge_kyc_batch_output(spark, "afc_suite_dev_x", "gold")
    bov = [d for d in _deletes(spark) if "beneficial_owner_verifications" in d]
    assert len(bov) == 1
    # scoped through beneficial_owners → the entity's silver membership
    assert "beneficial_owner_id IN" in bov[0] and "silver.customers" in bov[0]


def test_purge_only_runs_under_full_refresh(monkeypatch):
    # batch_onboard must NOT purge unless full_refresh=True (default off — never accidental).
    called = {"n": 0}
    monkeypatch.setattr(bo, "_purge_kyc_batch_output", lambda *a, **k: called.__setitem__("n", called["n"] + 1) or {})
    monkeypatch.setattr(bo, "_prospect_view", lambda *a, **k: 0)  # short-circuit after (no passes)
    bo.batch_onboard(_FakeSpark(), "afc_suite_dev_x", kyc_schema="gold", full_refresh=False)
    assert called["n"] == 0
    bo.batch_onboard(_FakeSpark(), "afc_suite_dev_x", kyc_schema="gold", full_refresh=True)
    assert called["n"] == 1
