import os

# Usage tracking (dbdemos-tracker) is off while the tests run: no events from a test run.
os.environ.setdefault("DBDEMOS_TRACKER_DISABLED", "1")
