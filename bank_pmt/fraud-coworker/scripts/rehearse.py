"""Rehearsal bot for the call (src/demo/rehearse.py): preflight, then beats 1 to 4 on the live demo, waiting
read-only for a person to Approve (the bot never approves). Writes docs/rehearsals/<ts>.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.demo.rehearse import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
