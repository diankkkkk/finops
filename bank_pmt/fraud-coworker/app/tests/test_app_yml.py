"""The app runs as ONE uvicorn worker (review finding 1+2, decision 2026-11-08). Two workers split the wake status
(live/warm.WAKER) and the run caches (my_run, my_join) per process: one worker's wake reads as idle to the other, and a
run one worker cached is not seen by the other. app.yml is read as text here (no YAML dependency in the app venv)."""

import re
from pathlib import Path

APP_YML = Path(__file__).resolve().parents[1] / "app.yml"


def test_the_app_server_runs_one_worker():
    text = APP_YML.read_text()
    command = re.search(r"command:\s*\[(.*?)\]", text, re.S)
    assert command, "app.yml has no command list"
    args = re.findall(r'"([^"]*)"', command.group(1))
    assert "--workers" in args, args
    assert args[args.index("--workers") + 1] == "1", args
