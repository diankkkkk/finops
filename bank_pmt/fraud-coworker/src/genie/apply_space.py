"""Apply the closing Genie space (src/genie/space.json) to its workspace. Idempotent.

The committed file is the source of truth for the space the app's "Ask about this" panel and the demo close
use. It names exactly one space id (ours, never the peer fraud space). Example SQL bodies live in
src/genie/sql/*.sql and `${catalog}` is substituted at apply time, so a fresh deploy rebuilds the same space.

  python src/genie/apply_space.py --profile disputes-demo --catalog C --catalog-guard C           # update if it differs
  python src/genie/apply_space.py --profile disputes-demo --catalog C --catalog-guard C --check   # report only
  python src/genie/apply_space.py --profile fins-demo --catalog C --catalog-guard C --create WAREHOUSE_ID  # new

C is the bundle variable `catalog`.

Runs as the caller, who needs CAN EDIT on the space. Prints GENIE_SPACE_OK when the live space equals the file.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.common import config  # noqa: E402

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "space.json"
# The governed bank's space, created 2026-11-02 with --create WAREHOUSE_ID. A new workspace repeats that, then replaces this, space.json's
# space_id and the target's genie_space_id with the printed id. Until then the update and check paths refuse to run.
SPACE_ID = "01f1d70a094a1c72a68eaf8793d9f7fe"


def lines(text):
    """The serialized-space string-array form: split at newlines, each element keeps its newline but the last."""
    parts = text.splitlines(keepends=True)
    if parts and parts[-1].endswith("\n"):
        parts[-1] = parts[-1][:-1]
    return parts


def build(catalog, path=CONFIG):
    """(space_id, title, description, serialized_space dict) with SQL files inlined and the catalog substituted."""
    cfg = json.loads(path.read_text())
    if cfg["space_id"] != SPACE_ID:
        raise SystemExit(f"space.json names {cfg['space_id']}, not {SPACE_ID}; refusing to touch another space")
    space = cfg["serialized_space"]
    for ti in space["instructions"]["text_instructions"]:
        ti["content"] = lines("".join(ti["content"]))  # the service stores one element per line
    for ex in space["instructions"]["example_question_sqls"]:
        sql = (path.parent / ex.pop("sql_file")).read_text()
        ex["sql"] = lines(sql.rstrip("\n"))
    text = json.dumps(space).replace("${catalog}", catalog)
    return cfg["space_id"], cfg["title"], cfg["description"], json.loads(text)


def canonical(space):
    return json.dumps(space, sort_keys=True)


def main(argv=None):
    ap = config.parser(__doc__)
    ap.add_argument("--profile", required=True)
    ap.add_argument("--check", action="store_true", help="report the difference only")
    ap.add_argument("--create", metavar="WAREHOUSE_ID", default="",
                    help="create the space on a workspace that has none (go/fins-demo), then put the printed id in "
                         "SPACE_ID, space.json and the target's genie_space_id")
    args = ap.parse_args(argv)
    catalog = config.check_catalog(args)

    from databricks.sdk import WorkspaceClient
    space_id, title, description, want = build(catalog)
    if space_id == "pending-genie" and not args.create:
        raise SystemExit("SPACE_ID is the pending-genie placeholder: create the space first with --create WAREHOUSE_ID")
    w = WorkspaceClient(profile=args.profile)
    if args.create:
        made = w.genie.create_space(args.create, json.dumps(want), title=title, description=description)
        print(f"GENIE_SPACE_CREATED {made.space_id}; set it as SPACE_ID, in space.json and as genie_space_id")
        return 0
    live = w.genie.get_space(space_id, include_serialized_space=True)
    have = json.loads(live.serialized_space) if live.serialized_space else {}
    same = (canonical(have) == canonical(want) and live.title == title and live.description == description)
    if same:
        print(f"GENIE_SPACE_OK {space_id} equals src/genie/space.json")
        return 0
    if args.check:
        print(f"GENIE_SPACE_DIFFERS {space_id}: title {live.title == title}, description "
              f"{live.description == description}, serialized_space {canonical(have) == canonical(want)}")
        return 1
    w.genie.update_space(space_id, serialized_space=json.dumps(want), title=title, description=description)
    after = w.genie.get_space(space_id, include_serialized_space=True)
    # The service normalizes some fields (ids, ordering); success is that a second --check finds nothing to change.
    print(f"GENIE_SPACE_UPDATED {space_id} (etag {after.etag}); run with --check to confirm")
    return 0


if __name__ == "__main__":
    sys.exit(main())
