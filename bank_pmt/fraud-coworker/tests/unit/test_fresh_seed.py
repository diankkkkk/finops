"""D1 fresh-seed regenerate: the seed is new and dated, the test window clears the AC-7 floor on the
three-segment cohort, and generate_history uses nothing serverless lacks."""
import copy
import datetime as dt
import re
from pathlib import Path

import yaml

from src.common import segments
from src.data.generator import cohort

ROOT = Path(__file__).resolve().parents[2]
CFG = yaml.safe_load(cohort.CONFIG.read_text())
SAMPLE = range(0, 64, 8)  # every 8th chunk, scaled by 8 (all 64 take about a minute)
# Sampling 1 in 8 moves the scaled hero fraud by about +/-15% (incidents come in bursts), so the sample must clear
# the floor with room: 1.1x on goods, 1.5x on fraud. `python -m src.data.generator.cohort` gives the full count.
GOODS_MARGIN, FRAUD_MARGIN = 1.1, 1.5
# Classic-only APIs (serverless is Spark Connect): no SparkContext, broadcast, cache/persist, RDD or checkpoints.
CLASSIC_ONLY = re.compile(r"sparkContext|\.broadcast\(|\.cache\(\)|\.persist\(|\.rdd\b|localCheckpoint|\.checkpoint\(")


def test_seed_is_new_and_dated():
    h = CFG["holdout"]
    assert h["status"] == "fresh_seed"
    assert CFG["seed"] != h["previous_seed"]
    assert dt.date.fromisoformat(h["decided"]) >= dt.date(2026, 10, 22)
    assert CFG["label_mode"] == "chargeback"


def test_test_window_clears_ac7_floor_on_three_segment_cohort():
    assert len(segments.HERO_SEGMENTS) == 3
    good, fraud = cohort.expected_counts(CFG, SAMPLE)["test"]
    assert good >= GOODS_MARGIN * cohort.MIN_TEST_HERO_GOODS, good
    assert fraud >= FRAUD_MARGIN * cohort.MIN_TEST_HERO_FRAUD, fraud


def test_floor_check_is_not_vacuous():
    small = copy.deepcopy(CFG)  # plant: half the cardholders halves the cohort
    small["n_cardholders"] //= 2
    small["target_authorizations"] //= 2
    good, _ = cohort.expected_counts(small, SAMPLE[:4])["test"]
    assert good < cohort.MIN_TEST_HERO_GOODS, good


def test_generate_history_runs_on_serverless():
    job = yaml.safe_load((ROOT / "resources" / "jobs_setup.yml").read_text())["resources"]["jobs"]["generate_history"]
    assert "environments" in job and not job.get("job_clusters")
    task = job["tasks"][0]
    assert "environment_key" in task and "job_cluster_key" not in task and "existing_cluster_id" not in task
    # Executors import src from /Workspace files (probe run 995911975225259): the job passes --root.
    assert "--root" in task["spark_python_task"]["parameters"]
    files = [ROOT / "src" / "data" / "generate_history.py",
             *sorted((ROOT / "src" / "data" / "generator").glob("*.py")), *sorted((ROOT / "src" / "common").glob("*.py"))]
    hits = [f"{f.relative_to(ROOT)}:{n}" for f in files for n, line in enumerate(f.read_text().splitlines(), 1)
            if CLASSIC_ONLY.search(line)]
    assert not hits, hits


def test_classic_only_scan_is_not_vacuous():
    assert CLASSIC_ONLY.search("raw_b = spark.sparkContext.broadcast(booster_raw)")
    assert CLASSIC_ONLY.search("out = out.localCheckpoint()")
    assert CLASSIC_ONLY.search("df.cache()")


def test_holdout_status_fresh_only_for_stamped_config_seed():
    from src.common import holdout
    assert holdout.status(CFG, str(CFG["seed"])) == holdout.FRESH
    assert holdout.status(CFG, None) == holdout.REUSED  # history from before the stamp, or a partial regenerate
    assert holdout.status(CFG, CFG["holdout"]["previous_seed"]) == holdout.REUSED
    assert holdout.status(dict(CFG, holdout={"status": "reused"}), CFG["seed"]) == holdout.REUSED


def test_generate_history_unstamps_first_and_stamps_last():
    src = (ROOT / "src" / "data" / "generate_history.py").read_text()
    unset, write, stamp = src.index("UNSET TBLPROPERTIES"), src.index(".insertInto("), src.index("SET TBLPROPERTIES (")
    assert unset < write < stamp and src.rindex(".insertInto(") < stamp
