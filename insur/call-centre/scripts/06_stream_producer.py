#!/usr/bin/env python3
"""
Stream producer -- appends utterances to the queue table one at a time.

This is what makes the streaming pipeline genuinely streaming: rows arrive over
time rather than being loaded up front, so the Structured Streaming query in
`streaming/utterance_stream.py` picks them up per micro-batch.

The batch pipeline (03_run_pipeline.py) read all 243 rows and looped. This writes
them at conversational pace and lets the stream react.

Usage:
    python3 scripts/06_stream_producer.py 3            # scenario 3, real pace
    python3 scripts/06_stream_producer.py 3 --pace=0.5 # 2x speed
    python3 scripts/06_stream_producer.py --all --pace=0.2
    python3 scripts/06_stream_producer.py --reset      # clear the queue
"""

import sys
import time
from datetime import datetime, timezone

from db import schema_fqn, tfqn
from db import CATALOG, SCHEMA_PREFIX as SP, esc, load_generated, ok, sql, step, warn

QUEUE = f"{tfqn('bronze', 'utterance_queue')}"


def ensure_queue():
    sql(f"""
        CREATE TABLE IF NOT EXISTS {QUEUE} (
          call_id STRING, seq INT, ts TIMESTAMP, speaker STRING, text STRING,
          customer_id STRING, claim_reference STRING, enqueued_at TIMESTAMP
        ) TBLPROPERTIES (delta.enableChangeDataFeed = true)
    """)


def reset():
    ensure_queue()
    sql(f"DELETE FROM {QUEUE}")
    for layer, name in (("silver", "enriched_utterances_stream"),
                        ("gold", "recommendation_queue_stream"),
                        ("gold", "nba_decision_trace_stream")):
        try:
            sql(f"DELETE FROM {tfqn(layer, name)}")
        except Exception:
            pass  # table may not exist until the stream has run once
    ok("queue and stream sinks cleared")


def produce(call, pace=1.0):
    """Append utterances at (scaled) conversational pace."""
    step(f"producing {call['call_id']} -- {call['utterance_count']} utterances "
         f"at {pace}x interval")

    sent = 0
    for u in call["utterances"]:
        now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")
        sql(f"""
            INSERT INTO {QUEUE}
              (call_id, seq, ts, speaker, text, customer_id, claim_reference,
               enqueued_at)
            VALUES ({esc(u['call_id'])}, {u['seq']},
                    {esc(u['ts'].replace('Z',''))}, {esc(u['speaker'])},
                    {esc(u['text'])}, {esc(call['customer_id'])},
                    {esc(call['claim_reference'])}, {esc(now)})
        """)
        sent += 1
        if sent % 10 == 0 or sent == call["utterance_count"]:
            print(f"    sent {sent}/{call['utterance_count']}", flush=True)

        # Real gap between turns, scaled. pace=1.0 is conversational speed.
        gap = (u.get("duration_seconds") or 3.0) * pace
        time.sleep(max(0.05, min(gap, 8.0)))

    return sent


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    pace = 1.0
    for a in sys.argv[1:]:
        if a.startswith("--pace="):
            pace = float(a.split("=")[1])

    if "--reset" in sys.argv:
        reset()
        return 0

    calls = load_generated("transcripts.json")
    if args:
        want = {int(a) for a in args}
        calls = [c for c in calls if c["scenario"] in want]
    elif "--all" not in sys.argv:
        calls = calls[:1]

    ensure_queue()
    print("=" * 62)
    print(f"STREAM PRODUCER -- {len(calls)} call(s), pace={pace}x")
    print(f"target: {QUEUE}")
    print("=" * 62)

    total = 0
    t0 = time.time()
    for call in calls:
        total += produce(call, pace=pace)

    elapsed = time.time() - t0
    print(f"\nproduced {total} utterances in {elapsed:.0f}s "
          f"({total / max(elapsed, 1):.1f} rows/s)")
    print("the streaming query consumes these per micro-batch -- check")
    print(f"  {tfqn('silver', 'enriched_utterances_stream')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
