"""FR-6: the three UC function statements. The Python function body is card.py, so running the body as a
function gives the same card as the module. Creating and calling them in the workspace is AC-9."""
import json
import re
import textwrap

from src.agent import card as C
from src.agent import replay_reference as rr
from src.schema import create_functions as F
from tests.unit.test_card_copy import CURRENT, HERO, PATTERN
from tests.unit.test_replay_reference import CUR, END, ROWS, START


def test_three_functions_in_schema_fraud_with_the_catalog_substituted():
    stmts = F.statements("cat")
    names = [re.search(r"CREATE OR REPLACE FUNCTION `cat`\.`fraud`\.`(\w+)`", s).group(1) for s in stmts]
    assert names == ["read_segment_metrics", "replay_routing", "draft_routing_proposal"]
    assert not [s for s in stmts if "${catalog}" in s or s.rstrip().endswith(";")]
    assert "LANGUAGE PYTHON" in stmts[2] and "'" not in F.DRAFT_COMMENT


def test_python_body_is_card_py_and_renders_the_same_card():
    body = F.statements("cat")[2].split("AS $$\n", 1)[1].removesuffix("$$")
    assert body.startswith(F.CARD.read_text())
    src = "def udf(pattern_json, replay_json, current_rows_json, deciding_source, decline_threshold):\n" + textwrap.indent(body, "    ")
    scope = {}
    exec(compile(src, "draft_routing_proposal", "exec"), scope)
    replay = rr.replay(ROWS, CUR, HERO, "issuer_inhouse", 612.37, 612.37, START, END)
    args = (json.dumps(PATTERN), json.dumps(replay), json.dumps(CURRENT), "issuer_inhouse", 612.37)
    assert scope["udf"](*args) == C.draft_routing_proposal(*args)
