"""The co-approver hat (src/demo/hats.py) grants exactly the run tables the app's run approval writes, and the app SP reads
exactly the run tables the app's RunBook reads (app/.../live/run_record.py)."""
import re
from pathlib import Path

from src.demo import hats as H

SRC = (Path(__file__).resolve().parents[2] / "app/src/fraud_false_decline_demo/backend/live/run_record.py").read_text()


def test_the_hats_and_the_app_agree_on_the_run_tables():
    assert set(re.findall(r"INSERT INTO (run\.[a-z_]+)", SRC)) == set(H.APPROVAL_WRITES)
    assert set(re.findall(r"FROM (run\.[a-z_]+)", SRC)) == set(H.APP_SP_READS)
    assert "import fastapi" not in SRC and "from .lakebase" not in SRC and "..core" not in SRC
