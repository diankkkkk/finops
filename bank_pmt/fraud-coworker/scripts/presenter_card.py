"""Read-only presenter card for the call (src/demo/presenter.py): the live values of beats 1 to 4 and the Genie
close, each with its source row, and a FAIL banner from the preflight checks. Writes docs/presenter-card-<date>.md."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.demo.presenter import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
