"""Rewrite the seven demo schemas (ops, fraud, ml, transaction, idm_ext, cardholder, dispute) into one schema, for a
workspace that gives the demo a single schema (go/fins-demo: bank_pmt.fraud_false_decline_desk). Runs on the
fins-demo branch only; main keeps the seven schemas. Re-run it after merging main into the branch.

    python3 scripts/collapse_schemas.py [--to fraud_false_decline_desk] [--check] [PATH ...]

No table, function or volume name repeats across the seven schemas (checked 2026-10-27 on fevm-disputes-demo), so
every object keeps its own name. Five reference shapes are rewritten:
  1. backticks          `${catalog}`.`ops`.`gate_run`, ON SCHEMA `${catalog}`.`ops`
  2. after a catalog    {catalog}.ops.gate_run, ${var.catalog}.ops.fraud-chat, /Volumes/{catalog}/ops/scratch
  3. two-level names    ops.gate_run (only names in OBJECTS, so `fraud.sum()` and `fraud.analyst@...` stay)
  4. quoted pairs       t('ops', 'gate_run'), ("transaction", "authorization")
  5. schema arguments   schema_name="ops", schema_name: ops
History (docs/history, docs/rehearsals, docs/reviews, docs/build-history) records what ran, and docs/coworker is
rendered from a run's evidence manifest; both are left as written.
--check prints what would change and exits 1 if anything would.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCHEMAS = ("ops", "fraud", "ml", "transaction", "idm_ext", "cardholder", "dispute")
# Every object the code names, by its schema on the seven-schema layout (catalog listing plus the models, the AI
# Gateway services and their inference tables, the serving endpoint's tables, and the IDM foreign keys in the DDL).
OBJECTS = {
    "ops": {"ai_budget_events", "ai_spend", "demo_reset_request", "demo_run", "feed_event", "gate_run", "injector_pick",
            "routing_change_audit", "routing_override", "routing_proposal", "scratch", "t1_result", "t4_offline_result",
            "t4_source_matrix", "t5_refusal", "t6_result", "t7_scan_result", "fraud-chat", "fraud-agent",
            "fraud-chat_payload", "fraud-agent_payload", "fraud-demo-scoring_payload", "fraud-demo-scoring_otel_logs",
            "fraud-demo-scoring_otel_metrics", "fraud-demo-scoring_otel_spans"},
    "fraud": {"alert", "draft_routing_proposal", "fraud_case", "fraud_rule", "read_segment_metrics", "replay_routing",
              "rule_version", "score_event", "segment_metrics", "fraud_type", "fraud_watchlist", "authorization_labels"},
    "ml": {"account_vendor_inputs", "auth_features", "candidate_score_event", "fraud_scoring_service",
           "issuer_inhouse_xgb", "portfolio_agent"},
    "transaction": {"authorization", "payment_txn", "capture", "txn_type", "transaction"},
    "idm_ext": {"auth_ground_truth", "authorization_ext", "score_event_ext", "v_authorization_enriched", "v_score_wide"},
    "cardholder": {"cardholder_account", "cardholder_profile", "pan_record", "segment", "account_holder",
                   "payment_credential"},
    "dispute": {"dispute_case"},
}
SKIP_DIRS = ("docs/history/", "docs/rehearsals/", "docs/reviews/", "docs/build-history/", "docs/coworker/", "vendor/",
             "app/vendor/",
             "node_modules/")
SKIP_SUFFIXES = (".lock", ".png", ".svg", ".jpg", ".pdf", ".pptx", ".tgz", ".whl", ".mp4", ".mov", ".ico", ".woff2")
SKIP_FILES = ("scripts/collapse_schemas.py",)

S = "|".join(SCHEMAS)
NAME = r"[A-Za-z_][A-Za-z0-9_-]*"
# A catalog placeholder: {c}, any {...} / ${...} / $(...) whose expression names a catalog ({catalog},
# ${var.catalog}, {CAT}, $(bvar catalog), `{catalog}`), the shell variables $CATALOG and $cat, the doc placeholder
# <catalog>, or the bare words catalog, cat and cat_x the docs and test fixtures use.
CAT = (r"(?:\$?\{(?:c|[^{}]*[cC][aA][tT][^{}]*)\}`?|\$\([^()]*[cC][aA][tT][^()]*\)|\$CATALOG\b|\$cat\b|<catalog>"
       r"|(?<![A-Za-z0-9_.])(?:catalog|cat|cat_x)(?![A-Za-z0-9_]))")


def rules(to):
    def obj(schema, name):
        return name in OBJECTS[schema]

    def two_level(m):
        return m.group(1) + (f"{to}.{m.group(3)}" if obj(m.group(2), m.group(3)) else f"{m.group(2)}.{m.group(3)}")

    def quoted(m):
        q1, schema, sep, q2, name = m.group(1), m.group(2), m.group(3), m.group(4), m.group(5)
        return f"{q1}{to if obj(schema, name) else schema}{q1}{sep}{q2}{name}{q2}"

    return [
        # 1. backticks: a schema between a backticked catalog and a dot, or at the end of ON SCHEMA
        (re.compile(rf"(`\.`)({S})(`)"), lambda m: f"{m.group(1)}{to}{m.group(3)}"),
        # 2. right after a catalog placeholder, a *_catalog literal, or a /Volumes or /explore path segment
        (re.compile(rf"({CAT}|_catalog)\.({S})(?=[.`'\";\s)]|$)"), lambda m: f"{m.group(1)}.{to}"),
        (re.compile(rf"({CAT}/)({S})(/)"), lambda m: f"{m.group(1)}{to}{m.group(3)}"),
        # 3. two-level names of known objects
        (re.compile(rf"(^|[^A-Za-z0-9_.$/@-])({S})\.({NAME})"), two_level),
        # 3b. the same in a regular expression, with the dot escaped (ops\.gate_run)
        (re.compile(rf"(^|[^A-Za-z0-9_.$@-])({S})(\\\.)({NAME})"),
         lambda m: m.group(1) + (to if obj(m.group(2), m.group(4)) else m.group(2)) + m.group(3) + m.group(4)),
        # 4. quoted (schema, name) pairs of known objects
        (re.compile(rf"([\"'])({S})\1(\s*,\s*)([\"'])({NAME})\4"), quoted),
        # 5. schema arguments
        (re.compile(rf"(schema_name\s*=\s*[\"'])({S})([\"'])"), lambda m: f"{m.group(1)}{to}{m.group(3)}"),
        (re.compile(rf"(schema_name:\s*)({S})\b"), lambda m: f"{m.group(1)}{to}"),
    ]


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    for rel in out:
        if not rel or rel in SKIP_FILES or rel.startswith(SKIP_DIRS) or rel.endswith(SKIP_SUFFIXES):
            continue
        yield rel


def rewrite(text, rs):
    for rx, fn in rs:
        text = rx.sub(fn, text)
    return text


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--to", default="fraud_false_decline_desk")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("paths", nargs="*", help="limit to these path prefixes (default: every tracked file)")
    a = ap.parse_args()
    rs = rules(a.to)
    changed = 0
    for rel in tracked():
        if a.paths and not rel.startswith(tuple(a.paths)):
            continue
        p = ROOT / rel
        try:
            text = p.read_text()
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        new = rewrite(text, rs)
        if new != text:
            changed += 1
            if a.check:
                print(rel)
            else:
                p.write_text(new)
    print(f"{'would change' if a.check else 'changed'} {changed} files", file=sys.stderr)
    return 1 if (a.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
