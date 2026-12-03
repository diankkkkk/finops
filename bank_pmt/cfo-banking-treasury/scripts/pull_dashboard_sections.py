#!/usr/bin/env python3
"""Export ${TREASURY_CATALOG}.${TREASURY_SCHEMA}.dashboard_sections →
dashboard_sections_snapshot.json.

The snapshot is the checked-in copy of the governed section data that mock mode
and the seed scripts serve, so every surface tells the same story. Run this
after editing the table; run seed_dashboard_sections.py to push it back.
Config + auth come from setup/common.py (CLI or ambient SDK).
"""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from setup.common import sql, fq  # noqa: E402

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                   "dashboard_sections_snapshot.json")
ORDER = ["institution", "alerts", "command", "alm", "liquidity", "capital", "alco", "fednow"]

rows = sql("SELECT section, payload FROM %s.dashboard_sections" % fq())
snap = {section: json.loads(payload) for section, payload in rows}
snap = {k: snap[k] for k in ORDER if k in snap}
with open(OUT, "w") as f:
    json.dump(snap, f, indent=1, sort_keys=True)
print("wrote %s (%d bytes, sections: %s)" % (OUT, os.path.getsize(OUT), ", ".join(snap)))
