"""scripts/run_xgb_air.sh finds the trainer whether AI Runtime sets CODE_SOURCE_PATH to the archive root or to its
only top-level directory (run 1082377652738010 on 10/23 failed on .../src/src/model/train_xgb_air.py)."""
import os
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "run_xgb_air.sh"


@pytest.mark.parametrize("layout", ["src/model", "model"])
def test_launcher_finds_the_trainer(tmp_path, layout):
    code = tmp_path / "code"
    (code / layout).mkdir(parents=True)
    (code / layout / "train_xgb_air.py").write_text("")
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    fake = bin_dir / "python"
    fake.write_text('#!/usr/bin/env bash\necho "$1"\n')
    fake.chmod(0o755)
    env = {**os.environ, "CODE_SOURCE_PATH": str(code), "PATH": f"{bin_dir}:{os.environ['PATH']}"}
    out = subprocess.run(["bash", str(SCRIPT)], env=env, capture_output=True, text=True, check=True).stdout.strip()
    assert out == str(code / layout / "train_xgb_air.py")
