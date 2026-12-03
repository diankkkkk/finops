"""Job task: create the portfolio agent's three UC function tools in schema fraud (FR-6).

read_segment_metrics and replay_routing are SQL table functions from src/schema/functions. The body of
the pure Python function draft_routing_proposal is src/agent/card.py itself (standard library only, no
table access), so the card the agent drafts and the card the tests check are one file. ${catalog} is
substituted from the bundle variable. CREATE OR REPLACE: run apply_grants_gate2 after this job, since
EXECUTE for the agent SP is granted there and nowhere else.
"""
import sys
from pathlib import Path

# spark_python_task on DBR 19 runs without __file__, so the job passes the bundle root as --root.
ROOT = Path(sys.argv[sys.argv.index("--root") + 1]) if "--root" in sys.argv else Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from src.common import config  # noqa: E402

FUNCTIONS = ROOT / "src" / "schema" / "functions"
CARD = ROOT / "src" / "agent" / "card.py"
SQL_FILES = ("read_segment_metrics.sql", "replay_routing.sql")
DRAFT_ARGS = "pattern_json STRING, replay_json STRING, current_rows_json STRING, deciding_source STRING, decline_threshold DOUBLE"
DRAFT_COMMENT = ("FR-6. Pure Python, no table access: renders the proposal card and the proposed routing rows from "
                 "read_segment_metrics and replay_routing outputs. Every number comes from those inputs.")


def draft_body():
    body = CARD.read_text()
    if "$$" in body:
        raise ValueError("card.py cannot contain $$ (the function body delimiter)")
    return body + "\nreturn draft_routing_proposal(pattern_json, replay_json, current_rows_json, deciding_source, decline_threshold)\n"


def statements(catalog):
    out = [(FUNCTIONS / f).read_text().replace("${catalog}", catalog).rstrip().removesuffix(";") for f in SQL_FILES]
    out.append(f"CREATE OR REPLACE FUNCTION `{catalog}`.`fraud`.`draft_routing_proposal`({DRAFT_ARGS})\n"
               f"RETURNS STRING\nLANGUAGE PYTHON\nCOMMENT '{DRAFT_COMMENT}'\nAS $$\n{draft_body()}$$")
    return out


def main():
    args = config.parser(__doc__).parse_args()
    catalog = config.check_catalog(args)
    from pyspark.sql import SparkSession

    spark = SparkSession.builder.getOrCreate()
    for stmt in statements(catalog):
        spark.sql(stmt)
        print("CREATED " + stmt.split("(", 1)[0].split()[-1])


if __name__ == "__main__":
    main()
