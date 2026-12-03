"""AC-11 then AC-12: T4 offline fails on the swap_scores plant, then passes on the champion.
Run the plant test first (pytest runs this file top to bottom)."""
import json
from pathlib import Path

import pytest
import yaml

from src.gates import t4_offline_eval as T4
from tests.gates.conftest import git_sha, run_bundle_job

pytestmark = pytest.mark.timeout(2400)


def latest_run(sql, catalog, plant):
    rows = sql(f"""SELECT run_id, git_sha, passed, metrics, config FROM `{catalog}`.`fraud_ops`.`gate_run`
                   WHERE gate_id = 'T4' AND plant = '{plant}' ORDER BY run_ts DESC LIMIT 1""")
    assert rows, f"no T4 gate_run row for plant {plant}"
    r = rows[0]
    return r, json.loads(r["metrics"]), json.loads(r["config"])


def test_t4_fails_on_planted_score_swap(sql, catalog):
    run_bundle_job("gate_t4", plant="swap_scores")
    r, m, _ = latest_run(sql, catalog, "swap_scores")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    # No material reduction. With the 2 SE catch margin (Spencer 2026-10-20) the baseline's own score
    # must catch more than the baseline does, so it declines more goods and the reduction goes negative.
    assert m["relative_reduction"] < 0.05, m["relative_reduction"]
    assert m["catch_margin_z"] == 2.0 and m["target_catch"] > m["validation_catch_baseline"]
    assert m["failed_clause"] in ("fdr", "both"), m["failed_clause"]


def test_t4_fails_on_planted_shuffle(sql, catalog):
    run_bundle_job("gate_t4", plant="inhouse_shuffled")
    r, m, _ = latest_run(sql, catalog, "inhouse_shuffled")
    print(m)
    assert r["git_sha"] == git_sha()
    assert r["passed"] == "false"
    assert m["failed_clause"] in ("fdr", "both"), m["failed_clause"]  # signal gone: the FDR clause must fail


def test_t4_hero_fdr_30pct_lower_at_equal_catch(sql, catalog):
    run_bundle_job("gate_t4", plant="none")
    r, m, cfg = latest_run(sql, catalog, "none")
    print(m)
    assert r["git_sha"] == git_sha()
    assert cfg["t_star_from"] == "validation" and cfg["score_source"] == "issuer_inhouse"
    assert cfg["catch_margin_z"] == 2.0 and m["validation_catch_inhouse"] >= m["target_catch"]
    gen = yaml.safe_load((Path(__file__).resolve().parents[2] / "src" / "data" / "config" / "generator.yml").read_text())
    assert cfg["holdout"]["status"] == "fresh_seed" and cfg["seed"] == gen["seed"]
    # D3: champion scores, and whether this history is the fresh seed (fresh) or the tuned-on one.
    assert cfg["score_table"] == "fraud.score_event" and cfg["candidate_version"] is None
    assert cfg["holdout_status"] in ("fresh", "reused_after_tuning")
    for k in ("n_val_hero_fraud", "n_test_hero_fraud", "catch_diff_ci_low", "hero_fraud_rate", "portfolio_fraud_rate"):
        assert m[k] is not None, k
    assert m["missing_scores"] == 0
    assert m["fdr_inhouse"] <= T4.MAX_RATIO * m["fdr_baseline"]  # 0.70, the Demo PRD bar (Rev 3, 2026-10-26)
    assert m["catch_inhouse"] >= m["catch_baseline"]
    assert m["ci_low"] is not None and m["ci_high"] is not None
    hero = sql(f"""SELECT count(*) AS n FROM `{catalog}`.`fraud_ops`.`t4_offline_result`
                   WHERE run_id = '{r['run_id']}' AND scope = 'hero' AND split = 'test' AND ci_low IS NOT NULL""")
    assert int(hero[0]["n"]) == 1
    assert r["passed"] == "true"


def test_t4_source_matrix_has_a_non_issuer_winner(sql, catalog):
    """AC-25 (Genie N6/C14, Spencer 2026-10-20). Reads the matrix rows of the latest passing real run."""
    r, m, _ = latest_run(sql, catalog, "none")
    assert r["git_sha"] == git_sha()
    rows = sql(f"""SELECT segment_code, source, fdr, catch, threshold_used, is_lowest_fdr
                   FROM `{catalog}`.`fraud_ops`.`t4_source_matrix` WHERE run_id = '{r['run_id']}'""")
    assert rows and all(row["threshold_used"] is not None for row in rows)
    assert m["matrix_catch"] == 0.80
    assert m["matrix_non_issuer_segments"], "every measured segment is won by the issuer model: data too easy"
    assert m["matrix_issuer_lowest_in_hero"] is True
    shuf, ms, _ = latest_run(sql, catalog, "inhouse_shuffled")
    assert shuf["git_sha"] == git_sha() and ms["matrix_issuer_lowest_in_hero"] is False
