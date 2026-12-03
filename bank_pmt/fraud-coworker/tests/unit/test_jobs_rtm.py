"""resources/jobs_rtm.yml, offline (prd_f4.md constraints, NFR-F4-1, NFR-6): every F4 job runs on
classic compute that Real-Time Mode accepts, has enough slots, never runs on a schedule, and the
gate job carries the gate parameters.
"""
from pathlib import Path

import yaml

from src.features import stream_features as S

ROOT = Path(__file__).resolve().parents[2]
JOBS = yaml.safe_load((ROOT / "resources-classic" / "jobs_rtm.yml").read_text())["resources"]["jobs"]
NODE_TYPE = yaml.safe_load((ROOT / "databricks.yml").read_text())["variables"]["node_type_id"]["default"]
VCPUS = {"c5d.xlarge": 4}


def clusters():
    for name, job in JOBS.items():
        for jc in job["job_clusters"]:
            yield name, jc["new_cluster"]


def test_rtm_jobs_exist_and_point_at_stream_modules():
    assert set(JOBS) == {"rtm_proof", "rtm_stream_features", "gate_t6"}
    files = {t["spark_python_task"]["python_file"] for job in JOBS.values() for t in job["tasks"]}
    assert files == {"../src/features/stream_proof.py", "../src/features/stream_features.py", "../src/features/stream_t6.py"}
    for f in files:
        assert (ROOT / "resources" / f).resolve().is_file(), f


def test_clusters_meet_real_time_mode_requirements():
    for name, c in clusters():
        assert "autoscale" not in c and isinstance(c["num_workers"], int) and c["num_workers"] >= 1, name
        assert c["runtime_engine"] == "STANDARD", name  # Photon off
        assert c["spark_conf"]["spark.databricks.streaming.realTimeMode.enabled"] == "true", name
        assert c["data_security_mode"] == "SINGLE_USER", name  # dedicated access mode
        assert c["aws_attributes"]["availability"] == "ON_DEMAND", name  # no spot
        assert c["spark_version"] == "${var.dbr_spark_version}", name
        assert "serverless" not in str(c).lower(), name


def test_clusters_have_a_slot_per_partition():
    for name, c in clusters():
        assert c["node_type_id"] == "${var.node_type_id}", name
        slots = c["num_workers"] * VCPUS[NODE_TYPE]
        assert slots >= S.RATE_PARTITIONS + 1, name  # source partitions plus headroom; stateless, no shuffle


def test_no_job_runs_on_a_schedule_and_each_is_time_bounded():
    for name, job in JOBS.items():
        assert not ({"schedule", "trigger", "continuous"} & set(job)), name
        assert job["max_concurrent_runs"] == 1 and 0 < job["timeout_seconds"] <= 3600, name


def test_gate_t6_carries_the_gate_parameters():
    task = JOBS["gate_t6"]["tasks"][0]["spark_python_task"]["parameters"]
    args = dict(zip(task[::2], task[1::2]))
    assert args["--plant"] == "{{job.parameters.plant}}"
    assert args["--git-sha"] == "${bundle.git.commit}" and args["--run-id"] == "{{job.run_id}}"
    assert args["--catalog"] == "${var.catalog}" and args["--catalog-guard"] == "${var.catalog_guard}"
    assert JOBS["gate_t6"]["parameters"] == [{"name": "plant", "default": "none"}]


def test_p6a_reads_no_secret_by_default():
    assert JOBS["rtm_proof"]["parameters"] == [{"name": "kafka_bootstrap", "default": ""}]


def test_the_classic_rtm_jobs_stay_out_of_the_default_include():
    """Rev 3: F4/T6 are cut and serverless-only workspaces refuse classic jobs, so a default deploy must not create them."""
    bundle = yaml.safe_load((ROOT / "databricks.yml").read_text())
    assert bundle["include"] == ["resources/*.yml"] and not (ROOT / "resources" / "jobs_rtm.yml").exists()
