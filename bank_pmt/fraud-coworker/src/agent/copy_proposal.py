"""Job copy_proposal (per-presenter runs, slice 1b): the run's own copy of the day's proposal, with no model calls.
Runs as the agent SP: the broker attests a proposal only when the agent SP committed its row, so the copy is the
agent's write, as the original was. start_run calls it after it forks the run's branch.

The source is the newest proposal of the single-run tile (run_id IS NULL), the one the agent drafted. The copy gets
its own id (`prop-YYYYMMDD-N-r<8 hex>`), the run id, a `copy_of:` evidence ref, a trail event, and a digest recomputed
over its own content, so approving it is approving exactly this run's proposal.
"""
import argparse
import json
import sys
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.agent.run_agent import canonical, proposal_digest  # noqa: E402

COLUMNS = ("proposal_id", "created_at", "proposed_by", "proposed_by_name", "agent_run_id", "thread_id",
           "mlflow_trace_id", "segment_codes", "current_rows", "proposed_rows", "replay", "card", "evidence_refs",
           "trail", "proposal_digest", "copy_check")


def copy_id(source_id: str, run_id: str) -> str:
    hexpart = run_id.replace("-", "").lower()[:8]
    if not source_id.startswith("prop-") or len(hexpart) != 8:
        raise ValueError(f"cannot copy {source_id!r} for run {run_id!r}")
    return f"{source_id}-r{hexpart}"


def copy_record(source: dict, run_id: str, now: datetime) -> dict:
    """The run's routing_proposal row from the source row (JSON columns as their stored strings)."""
    new_id = copy_id(source["proposal_id"], run_id)
    codes = json.loads(source["segment_codes"]) if isinstance(source["segment_codes"], str) else list(source["segment_codes"])
    evidence = json.loads(source["evidence_refs"]) if isinstance(source["evidence_refs"], str) else list(source["evidence_refs"])
    evidence = [e for e in evidence if not e.startswith("copy_of:")] + [f"copy_of:{source['proposal_id']}"]
    current, proposed, replay = (json.loads(source[k]) for k in ("current_rows", "proposed_rows", "replay"))
    trail = json.loads(source["trail"] or "[]")
    trail.append({"seq": len(trail) + 1, "event": "proposal_copied_for_run", "source": "fraud_ops.routing_proposal",
                  "time": now.strftime("%H:%M:%S"), "content_hash": new_id})
    row = {k: source.get(k) for k in COLUMNS}
    row.update({
        "proposal_id": new_id, "created_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "thread_id": new_id,
        "segment_codes": canonical(codes), "evidence_refs": canonical(evidence), "trail": canonical(trail),
        "proposal_digest": proposal_digest(new_id, codes, current, proposed, replay, evidence), "run_id": run_id,
    })
    return row


def main():
    from src.common import config

    ap = config.parser(__doc__)
    ap.add_argument("--run-id", required=True)
    args = ap.parse_args()
    catalog = config.check_catalog(args)
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    t = f"`{catalog}`.`fraud_ops`.`routing_proposal`"
    cols = ", ".join(COLUMNS)
    rows = spark.sql(f"SELECT {cols}, to_json(segment_codes) AS segment_codes_json, to_json(evidence_refs) AS evidence_json "
                     f"FROM {t} WHERE run_id IS NULL ORDER BY created_at DESC LIMIT 1").collect()
    if not rows:
        raise SystemExit("copy_proposal: no proposal to copy; run demo_reset (the agent drafts it) first")
    src = rows[0].asDict()
    src["segment_codes"], src["evidence_refs"] = src.pop("segment_codes_json"), src.pop("evidence_json")
    if spark.sql(f"SELECT 1 FROM {t} WHERE run_id = :run", args={"run": args.run_id}).collect():
        print(f"COPY_PROPOSAL run {args.run_id} already has its proposal")
        return
    row = copy_record(src, args.run_id, datetime.now(UTC))
    spark.sql(f"""INSERT INTO {t} ({cols}, run_id)
        VALUES (:proposal_id, CAST(:created_at AS TIMESTAMP), :proposed_by, :proposed_by_name, :agent_run_id, :thread_id,
                :mlflow_trace_id, from_json(:segment_codes, 'ARRAY<STRING>'), :current_rows, :proposed_rows, :replay,
                :card, from_json(:evidence_refs, 'ARRAY<STRING>'), :trail, :proposal_digest, :copy_check, :run_id)""",
              args={k: (v if v is None or isinstance(v, str) else str(v)) for k, v in row.items()})
    print("COPY_PROPOSAL", json.dumps({"run_id": args.run_id, "proposal_id": row["proposal_id"],
                                       "copy_of": src["proposal_id"], "digest": row["proposal_digest"][:12]}))


if __name__ == "__main__":
    main()
