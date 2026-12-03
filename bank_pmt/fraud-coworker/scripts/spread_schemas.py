"""Spread the one demo schema back into the seven domain schemas: the inverse of scripts/collapse_schemas.py.

For the governed bank catalog (fins_governed_bank), where the owner creates and grants schemas freely, the demo keeps
its own schemas. Every `fraud_false_decline_desk` reference is rewritten to the schema that owns the object it names,
using collapse_schemas.OBJECTS with the governed mapping:

  - shared bank domains keep their names: transaction, cardholder, fraud, dispute, idm_ext;
  - Fraud's own tile schemas are renamed: ops becomes fraud_ops, ml becomes fraud_ml.

    python3 scripts/spread_schemas.py [--check] [PATH ...]

Forms, the five shapes collapse_schemas.py rewrites, read back: backticks (`fraud_false_decline_desk`.`gate_run`), a
dotted name (fraud_false_decline_desk.gate_run, {catalog}.fraud_false_decline_desk.gate_run), a quoted pair
("fraud_false_decline_desk", "gate_run"), a regular expression (fraud_false_decline_desk\\.gate_run), a volume or
explorer path (/Volumes/{catalog}/fraud_false_decline_desk/scratch), and a schema argument (schema_name="...").

An object name is looked up: OBJECTS (with the governed mapping), then EXTRA and PREFIX for objects added after the
collapse. An unknown dotted name fails loudly. An interpolated name (fraud_false_decline_desk.{MODEL}) is placed by
INTERP. A bare schema (no name after it) is placed by BARE_FILE or BARE_LINE, each entry with its reason; a line
entry that matches nothing is a stale rule and fails. Anything else fails with the file and line. The script never
guesses.

bank_pmt.fraud_false_decline_desk is the go/fins-demo schema (the fins target keeps it) and is left as written. The
existing bundle targets are kept verbatim by KEEP_BLOCKS, so a re-run changes nothing (--check reports zero files).
History (docs/history, docs/rehearsals, docs/reviews, docs/build-history) records what ran, and docs/coworker is
rendered from a run's evidence manifest; both are left as written, as collapse_schemas.py leaves them.
--check prints what would change and exits 1 if anything would; an unplaced reference exits 2.
"""
import argparse
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collapse_schemas as C  # noqa: E402

ONE = "fraud_false_decline_desk"
# Fraud's tile schemas are renamed; every other schema keeps its name.
RENAME = {"ops": "fraud_ops", "ml": "fraud_ml"}
SEVEN = ("transaction", "cardholder", "fraud", "dispute", "idm_ext", "fraud_ops", "fraud_ml")

OWNER = {name: RENAME.get(schema, schema) for schema, names in C.OBJECTS.items() for name in names}
# Objects added after the collapse, or outside OBJECTS, placed deliberately. The T5 and T7 plants are scratch objects
# the gates create and drop (tile-owned operational objects, so fraud_ops); the gateway inference tables are named
# <prefix>_payload and belong with the fraud-owned gateway services in fraud_ops; the spike's served model is an ML
# object (fraud_ml).
EXTRA = {
    "t5_plant_rule_version_probe": "fraud_ops",
    "t5_plant_rule_version_orphans": "fraud_ops",
    "t7_plant_pan_probe": "fraud_ops",
    "inference_log_fast_payload": "fraud_ops",
    "inference_log_heavy_payload": "fraud_ops",
    "spike_r3_lakebase_auth": "fraud_ml",
}
PREFIX = (("t5_plant_", "fraud_ops"), ("t7_plant_", "fraud_ops"), ("inference_log_", "fraud_ops"))

# Interpolated names: the variable inside the braces decides the schema. Models and their serving service are ML
# objects (fraud_ml); the agent's tool functions and the per-table loops over the fraud schema are fraud.
INTERP = {
    "MODEL": "fraud_ml", "SERVICE": "fraud_ml", "SOURCE_MODEL": "fraud_ml",
    "P.MODEL": "fraud_ml", "P.SERVICE": "fraud_ml", "B.MODEL": "fraud_ml",
    "n": "fraud", "fn": "fraud", "f": "fraud", "t": "fraud", "r['tableName']": "fraud",
}

# Bare references: the schema is in the text and no object name follows it. A whole-file entry places every bare
# reference in that file; a line entry places the matches of its regex. Each entry names its reason.
BARE_FILE = {
    # The DDL header of a domain file: CREATE DATABASE for that domain's own schema.
    "src/schema/ddl/transaction.sql": "transaction",
    "src/schema/ddl/cardholder.sql": "cardholder",
    "src/schema/ddl/fraud.sql": "fraud",
    "src/schema/ddl/dispute.sql": "dispute",
    # The AI Gateway services fraud-chat and fraud-agent (and their inference tables) live in fraud_ops.
    "src/agent/configure_gateway.py": "fraud_ops",
    "src/schema/grants/gate2_gateway_grants.sql": "fraud_ops",
    "tests/unit/test_configure_gateway.py": "fraud_ops",
    "tests/gates/test_gate2_agent.py": "fraud_ops",
}
BARE_LINE = [
    # The bundle's per-target gateway model names are in the fraud schema of the target, not one schema (databricks.yml
    # has its own rules below).
    ("src/model/train_xgb_air.py", r'schema="fraud_false_decline_desk"', "fraud_ml"),
    ("deploy/teardown.sh", r"\$CATALOG\.fraud_false_decline_desk\.\$m", "fraud_ml"),
    ("src/schema/grants/gate2_grants.sql", r"-- expect: SCHEMA \$\{catalog\}\.fraud_false_decline_desk ", "fraud"),
    ("src/schema/grants/apply_grants.py", r"SHOW TABLES IN `\{catalog\}`\.`fraud_false_decline_desk`", "fraud"),
    ("src/schema/grants/apply_grants.py", r"SHOW TBLPROPERTIES `\{catalog\}`\.`fraud_false_decline_desk`", "fraud"),
    ("src/schema/grants/apply_grants.py", r"`fraud_false_decline_desk`\.`\{t\}`", "fraud"),
    ("src/schema/grants/apply_grants.py", r"fraud_false_decline_desk\.\{t\}", "fraud"),
    ("src/gates/t5_write_gate.py", r'\("SCHEMA", f"\{catalog\}\.fraud_false_decline_desk"\)', "fraud"),
    ("src/gates/t7_pan_scan.py", r'SCAN_SCHEMA = "fraud_false_decline_desk"', "fraud_ops"),
    ("tests/gates/test_gate2_grants.py", r"SHOW TABLES IN `\{catalog\}`\.`fraud_false_decline_desk`", "fraud"),
    ("tests/gates/test_gate2_auditor_grants.py", r"SHOW TABLES IN `\{catalog\}`\.`fraud_false_decline_desk`", "fraud"),
    ("tests/gates/test_gate2_t5.py", r"fraud_false_decline_desk LIKE 't5_plant_\*'", "fraud_ops"),
    ("tests/gates/test_t7_pan_scan.py", r"fraud_false_decline_desk` LIKE 't7_plant_pan_probe'", "fraud_ops"),
    ("tests/gates/test_t7_pan_scan.py", r"SCHEMA = 'fraud_false_decline_desk'|= 'fraud_false_decline_desk'", "fraud_ops"),
    ("tests/gates/test_t7_pan_scan.py", r"`fraud_false_decline_desk`", "fraud_ops"),
    ("tests/gates/test_t7_pan_scan.py", r'\{"fraud_false_decline_desk": len\(PLANT_COLUMNS\)\}', "fraud_ops"),
    ("tests/gates/test_gate2_grants.py", r"table_schema = 'fraud_false_decline_desk'", "fraud"),
    ("tests/gates/test_generator_targets.py", r"table_schema = 'fraud_false_decline_desk'", "fraud"),
    ("tests/unit/test_champion_only_reads.py", r"fraud_false_decline_desk\\\.\(\?:t4_offline_result\|gate_run\)", "fraud_ops"),
    ("tests/unit/test_create_functions.py", r"`cat`\\\.`fraud_false_decline_desk`", "fraud"),
    ("tests/unit/test_gate2_auditor_grants.py", r'f"\{CAT\}\.fraud_false_decline_desk", AUDITORS', "fraud_ops"),
    ("tests/unit/test_gate2_grants_iac.py", r'f"\{CAT\}\.fraud_false_decline_desk", "scratch-group"', "fraud"),
    ("tests/unit/test_t5_write_gate.py", r'"cat\.fraud_false_decline_desk", "fraud-demo-t5-plant"', "fraud"),
    ("tests/unit/test_run_agent.py", r'schema_name="fraud_false_decline_desk"', "fraud_ops"),
    ("tests/unit/test_gate2_grants_iac.py", r'"fraud_false_decline_desk"', "fraud"),
    ("tests/unit/test_gate2_grants_iac.py", r'f"\{CAT\}\.fraud_false_decline_desk", "(role|mimi)', "fraud"),
    ("tests/unit/test_gate2_grants_iac.py", r"`c`\.`fraud_false_decline_desk`", "fraud"),
    ("tests/unit/test_gate2_grants_iac.py", r"`fraud_false_decline_desk`\\\.`\(\\w\+\)`", "fraud"),
    ("src/schema/grants/apply_grants.py", r'"fraud_false_decline_desk", t\)', "fraud"),
    ("tests/gates/test_gate2_agent.py", r"\(catalog, \"fraud_false_decline_desk\", cg\.TIERS", "fraud_ops"),
    # The governed bundle target's scratch volume and the chat/agent model names (databricks.yml is hand-restored).
    # setup.sh checks the schema of the bundle and names it in the message (hand-restored to check the seven schemas).
    ("deploy/setup.sh", r'"\$cat\.fraud_false_decline_desk"', "fraud"),
    ("deploy/setup.sh", r"schema \$cat\.fraud_false_decline_desk does not exist", "fraud"),
    # Docs that describe the GRANT examples per domain (the Genie integration grants USE SCHEMA on the domain schemas).
    ("docs/integration/g2-genie.md", r"`\$\{catalog\}`\.`fraud_false_decline_desk` TO", "fraud"),
]
# Left as written: this script and its codemod, and the test that feeds them literal one-schema names.
KEEP_FILES = ("scripts/collapse_schemas.py", "scripts/spread_schemas.py", "tests/unit/test_spread_schemas.py")
# Regions kept verbatim: the existing bundle targets stay as they were at the branch start (the disputes target's
# gateway models and the fins target's one schema, which go/fins-demo runs). A region runs from its start marker up to
# (not including) its end marker.
KEEP_BLOCKS = {
    "databricks.yml": [("  # The fraud demo's home from 2026-10-21", "  # The governed bank (fins_governed_bank)")],
}
SKIP_DIRS = C.SKIP_DIRS
SKIP_SUFFIXES = C.SKIP_SUFFIXES

NAME = r"[A-Za-z_][A-Za-z0-9_-]*"
# The one schema, not preceded by a name character and not the go/fins-demo bank_pmt schema (kept as written).
ONE_RE = re.compile(rf"(?<![A-Za-z0-9_-])(?<!bank_pmt\.){ONE}(?![A-Za-z0-9_-])")
# What follows the schema when an object name does: .name, `.`name, \.name, /name.
DOT_RE = re.compile(rf"(?:`?\.|\\\.|/)`?(?P<name>{NAME})")
# An interpolated name: .{VAR}, or `.`{VAR}.
INTERP_RE = re.compile(r"`?\.`?\{(?P<var>[^}]+)\}")
# The second item of a quoted pair: "fraud_false_decline_desk", "gate_run".
PAIR_RE = re.compile(rf"[\"']\s*,\s*[\"'](?P<name>{NAME})[\"']")


class Unplaced(Exception):
    pass


def owner(name):
    """The schema that owns object `name` in the governed layout."""
    if name in OWNER:
        return OWNER[name]
    if name in EXTRA:
        return EXTRA[name]
    for prefix, schema in PREFIX:
        if name.startswith(prefix):
            return schema
    raise Unplaced(f"object {name!r} is in no schema map (add it to EXTRA or PREFIX with a reason)")


def spread_text(text):
    """Rewrite every reference that names an object or an interpolated variable. Bare schemas stay for spread_bare."""
    out, pos = [], 0
    for m in ONE_RE.finditer(text):
        end = m.end()
        dot = DOT_RE.match(text, end)
        if dot:
            # A dotted name must be known (an unknown one fails); a quoted pair with an unknown name is bare.
            schema = owner(dot.group("name"))
        else:
            ip = INTERP_RE.match(text, end)
            pair = PAIR_RE.match(text, end)
            if ip:
                if ip.group("var") not in INTERP:
                    raise Unplaced(f"interpolated name {{{ip.group('var')}}} has no placement in INTERP")
                schema = INTERP[ip.group("var")]
            elif pair and (pair.group("name") in OWNER or pair.group("name") in EXTRA
                           or pair.group("name").startswith(tuple(p for p, _ in PREFIX))):
                schema = owner(pair.group("name"))
            else:
                continue
        out.append(text[pos:m.start()])
        out.append(schema)
        pos = end
    out.append(text[pos:])
    return "".join(out)


def spread_bare(rel, text, original):
    """Place the bare references left after spread_text: BARE_FILE for the whole file, then BARE_LINE rules."""
    if rel in BARE_FILE:
        text = ONE_RE.sub(BARE_FILE[rel], text)
    for path, rx, target in BARE_LINE:
        if path != rel:
            continue
        if not re.search(rx, original):
            raise Unplaced(f"{rel}: bare-reference rule matches nothing in the original text (stale): {rx}")
        text = re.sub(rx, lambda m: m.group(0).replace(ONE, target), text)
    return text


def remaining(text):
    """Lines that still name the one schema after both passes."""
    return [(i, line) for i, line in enumerate(text.split("\n"), 1) if ONE_RE.search(line)]


def tracked():
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout.split("\n")
    for rel in out:
        if not rel or rel in KEEP_FILES or rel.startswith(SKIP_DIRS) or rel.endswith(SKIP_SUFFIXES):
            continue
        yield rel


def _protect(rel, text):
    regions = []
    for start, end in KEEP_BLOCKS.get(rel, ()):
        i = text.find(start)
        j = text.find(end, i + 1) if i >= 0 else -1
        if i < 0 or j < 0:
            raise Unplaced(f"{rel}: kept region {start!r} not found (stale KEEP_BLOCKS entry)")
        regions.append(text[i:j])
        text = text[:i] + f"@@KEPT{len(regions) - 1}@@" + text[j:]
    return text, regions


def spread_file(rel, text):
    """The spread of one file's text. Raises Unplaced, or Unplaced listing each reference left after both passes."""
    protected, regions = _protect(rel, text)
    new = spread_bare(rel, spread_text(protected), protected)
    left = remaining(new)
    if left:
        raise Unplaced("\n".join(f"{rel}:{i}: unplaced reference: {line.strip()[:160]}" for i, line in left))
    for n, region in enumerate(regions):
        new = new.replace(f"@@KEPT{n}@@", region)
    return new


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    ap.add_argument("paths", nargs="*", help="limit to these path prefixes (default: every tracked file)")
    a = ap.parse_args()
    changed, failures = 0, []
    for rel in tracked():
        if a.paths and not rel.startswith(tuple(a.paths)):
            continue
        p = ROOT / rel
        try:
            text = p.read_text()
        except (UnicodeDecodeError, FileNotFoundError, IsADirectoryError):
            continue
        if ONE not in text:
            continue
        try:
            new = spread_file(rel, text)
        except Unplaced as e:
            failures.append(str(e) if "unplaced reference" in str(e) else f"{rel}: {e}")
            continue
        if new != text:
            changed += 1
            if a.check:
                print(rel)
            else:
                p.write_text(new)
    if failures:
        print("\n".join(failures), file=sys.stderr)
        print(f"{len(failures)} unplaced; add each to EXTRA, PREFIX, INTERP, BARE_FILE or BARE_LINE with its reason",
              file=sys.stderr)
        return 2
    print(f"{'would change' if a.check else 'changed'} {changed} files", file=sys.stderr)
    return 1 if (a.check and changed) else 0


if __name__ == "__main__":
    sys.exit(main())
