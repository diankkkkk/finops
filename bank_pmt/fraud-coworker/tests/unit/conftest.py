"""Local MLflow state stays out of the repo: the graph tests trace through mlflow once autolog is on, and a
default tracking URI writes ./mlruns."""
import pytest


@pytest.fixture(autouse=True, scope="session")
def _mlflow_tracking_in_tmp(tmp_path_factory):
    mp = pytest.MonkeyPatch()
    mp.setenv("MLFLOW_TRACKING_URI", (tmp_path_factory.mktemp("mlruns")).as_uri())
    yield
    mp.undo()
