"""D5: the AI Runtime trainer and the feature build agree on label_mode and the label column, the AIR code
artifact ships what the trainer imports, and train_xgb_airuntime registers a version with no alias."""
import ast
import importlib
import sys
import types
from pathlib import Path

import pytest
import yaml

from src.features import build_training_features as BTF
from src.features import labels

ROOT = Path(__file__).resolve().parents[2]
TRAINER = ROOT / "src" / "model" / "train_xgb_air.py"
ALIAS_CALLS = {"set_registered_model_alias", "delete_registered_model_alias", "transition_model_version_stage"}


@pytest.fixture
def air(monkeypatch):
    """train_xgb_air with ray and serverless_gpu stubbed (neither installs outside AI Runtime)."""
    ray = types.ModuleType("ray")
    ray.remote = lambda **_: (lambda f: f)
    gpu = types.ModuleType("serverless_gpu")
    gpu.ray_init = lambda: None
    monkeypatch.setitem(sys.modules, "ray", ray)
    monkeypatch.setitem(sys.modules, "serverless_gpu", gpu)
    monkeypatch.delitem(sys.modules, "src.model.train_xgb_air", raising=False)
    return importlib.import_module("src.model.train_xgb_air")


def generator():
    return yaml.safe_load((ROOT / "src" / "data" / "config" / "generator.yml").read_text())


@pytest.mark.parametrize("mode", ["chargeback", "ground_truth"])
def test_trainer_reads_the_column_the_feature_build_labels(air, mode):
    cfg = {**generator(), "label_mode": mode}
    assert air.label_column(cfg) == (labels.mode(cfg), labels.COLUMN) == (mode, "is_fraud")
    assert labels.COLUMN in [k for k, _ in BTF.KEYS]


def test_trainer_and_feature_build_read_one_config(air):
    assert air.CONFIG == BTF.CONFIG
    assert air.label_column(generator())[0] == labels.mode(generator()) == "chargeback"


def test_trainer_and_feature_build_default_the_same_mode(air):
    cfg = {k: v for k, v in generator().items() if k != "label_mode"}
    assert air.label_column(cfg)[0] == labels.mode(cfg)


def test_trainer_rejects_an_unknown_mode(air):
    with pytest.raises(ValueError, match="label_mode"):
        air.label_column({**generator(), "label_mode": "chargebacks"})


def test_chargeback_label_is_written_to_the_trainer_column():
    tree = ast.parse((ROOT / "src" / "features" / "build_training_features.py").read_text())
    writes = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and getattr(c.func, "attr", None) == "withColumn"
              and "label_sql" in ast.unparse(c.args[1])]
    assert [ast.unparse(c.args[0]) for c in writes] == ["labels.COLUMN"]


def test_air_artifact_ships_every_src_module_the_trainer_imports():
    include = yaml.safe_load((ROOT / "databricks.yml").read_text())["artifacts"]["air_training_code"]["include"]
    tree = ast.parse(TRAINER.read_text())
    needed = ["src/data/config/generator.yml"]
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module and node.module.split(".")[0] == "src":
            needed += [f"{node.module.replace('.', '/')}/{a.name}.py" for a in node.names]
    assert needed[1:], "trainer imports nothing from src"
    for path in needed:
        assert any(path == i or path.startswith(i.rstrip("/") + "/") for i in include), f"{path} not in {include}"


def test_trainer_registers_a_version_and_sets_no_alias():
    tree = ast.parse(TRAINER.read_text())
    calls = {getattr(c.func, "attr", getattr(c.func, "id", None)) for c in ast.walk(tree) if isinstance(c, ast.Call)}
    assert not calls & ALIAS_CALLS
    assert "champion" not in TRAINER.read_text()
    log = [c for c in ast.walk(tree) if isinstance(c, ast.Call) and getattr(c.func, "attr", None) == "log_model"]
    assert len(log) == 1 and "registered_model_name" in {k.arg for k in log[0].keywords}


def test_airuntime_job_runs_only_the_trainer():
    job = yaml.safe_load((ROOT / "resources" / "jobs_airuntime.yml").read_text())["resources"]["jobs"]["train_xgb_airuntime"]
    (task,) = job["tasks"]
    (dep,) = task["ai_runtime_task"]["deployments"]
    script = ROOT / dep["command_path"].replace("${workspace.file_path}/", "")
    commands = [ln for ln in script.read_text().splitlines() if ln.strip() and not ln.startswith(("#", "set ", " "))]
    # The trainer path is resolved for either CODE_SOURCE_PATH layout (tests/unit/test_air_launcher.py); the only
    # command run is the trainer.
    assert commands == ['TRAINER="$CODE_SOURCE_PATH/src/model/train_xgb_air.py"',
                        '[ -f "$TRAINER" ] || TRAINER="$CODE_SOURCE_PATH/model/train_xgb_air.py"',
                        'python "$TRAINER" \\'], commands


SHA = "7ebf018c0e1d2a3b4c5d6e7f8091a2b3c4d5e6f7"


def test_commit_comes_from_the_run_name_when_runtime_sets_none(air):
    # AI Runtime sets no GIT_SHA; the bundle names the run train-xgb-${bundle.git.commit} (10/23: v4 was "unknown").
    assert air.resolve_git_sha("unknown", f"train-xgb-{SHA}") == (SHA, "mlflow_run name")
    assert air.resolve_git_sha("unknown", "train-xgb-7ebf018") == ("7ebf018", "mlflow_run name")


def test_an_explicit_commit_wins_and_a_bad_name_stays_unknown(air):
    assert air.resolve_git_sha("abc1234", f"train-xgb-{SHA}") == ("abc1234", "argument")
    for name in (None, "", "brave-owl-42", "train-xgb-", "train-xgb-not-a-sha", f"train-xgb-{SHA}; rm"):
        assert air.resolve_git_sha("unknown", name) == ("unknown", "none"), name


def test_the_trainer_tags_the_resolved_commit_and_its_source():
    src = TRAINER.read_text()
    assert 'resolve_git_sha(args.git_sha, run.info.run_name)' in src
    assert '"git_sha": git_sha,' in src and '"git_sha_source": git_sha_source,' in src


def test_the_airuntime_job_names_the_run_with_the_deployed_commit():
    job = yaml.safe_load((ROOT / "resources" / "jobs_airuntime.yml").read_text())["resources"]["jobs"]["train_xgb_airuntime"]
    (task,) = job["tasks"]
    assert task["ai_runtime_task"]["mlflow_run"] == "train-xgb-${bundle.git.commit}"
