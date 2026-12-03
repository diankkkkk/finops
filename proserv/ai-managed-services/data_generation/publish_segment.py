"""Publish the focus-segment definition.

  config/focus_segment.csv  (source of truth — exactly one row)
      ├─► /Volumes/<catalog>/<schema>/raw_data/config/focus_segment/segment.csv
      │     read by the pipeline as silver_focus_segment
  The pipeline uses it for every segment-specific word, skill list and queue
  name (finding text, specialist counts, mis-triage), so nothing in SQL or the
  app hard-codes "payments".

Usage: python data_generation/publish_segment.py
"""
import csv, io, os, sys
from databricks.sdk import WorkspaceClient

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "config", "focus_segment.csv")
def _arg(name, default):
    """--name=value CLI override (used by the DAB setup job); defaults = this demo."""
    for a in sys.argv:
        if a.startswith(f"--{name}="):
            return a.split("=", 1)[1]
    return default


VOL = (f"/Volumes/{_arg('catalog', 'solution_builder')}/{_arg('schema', 'demo_managed_services_incident_cockpit_d849bb')}"
       "/raw_data/config/focus_segment/segment.csv")
COLS = ["segment_key", "label", "categories", "specialist_skills", "intake_queue", "description"]

with open(SRC, newline="") as f:
    rows = list(csv.DictReader(f))
if len(rows) != 1 or list(rows[0].keys()) != COLS or any(not rows[0][c] for c in COLS):
    sys.exit(f"focus_segment.csv must have exactly one row with non-empty columns {COLS}")
buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=COLS); w.writeheader(); w.writerows(rows)
WorkspaceClient().files.upload(VOL, io.BytesIO(buf.getvalue().encode()), overwrite=True)
print(f"published segment '{rows[0]['segment_key']}' → {VOL}")
