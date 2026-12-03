"""The closing Genie space as code (src/genie/space.json, src/genie/sql, src/genie/apply_space.py).

The file parses and names only our space (the one the app's Genie panel uses), every example SQL file exists and
uses the `${catalog}` placeholder, every table an example reads is a space table, every sample question has a
trusted SQL, the closing questions read only tables the readers group can SELECT, and the built space has the
shape the service stores (so apply is idempotent)."""
import json
import re
from pathlib import Path

import pytest

from src.genie import apply_space as a

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "src" / "genie" / "space.json"
GENIE_PY = ROOT / "app" / "src" / "fraud_false_decline_demo" / "backend" / "ai" / "genie.py"
GRANTS = ROOT / "src" / "schema" / "grants" / "gate2_grants.sql"
# The closing questions (new 2026-10-22) must work for Marc and every other reader, so they read only the
# readers group's SELECT set. The chargeback examples read tables only Spencer can read today (see the README).
CLOSING_SQL = {"over_declines_by_source", "routing_change_and_approver", "approved_change_good_customers_and_fraud",
               "hero_catch_held", "approved_change_interchange_kept", "hero_false_declines_weekly"}
TABLE = re.compile(r"\$\{catalog\}\.(\w+\.\w+)")


@pytest.fixture(scope="module")
def cfg():
    return json.loads(CONFIG.read_text())


def examples(cfg):
    return cfg["serialized_space"]["instructions"]["example_question_sqls"]


def test_names_only_our_space_and_the_app_default(cfg):
    assert cfg["space_id"] == a.SPACE_ID
    assert f'DEFAULT_SPACE = "{a.SPACE_ID}"' in GENIE_PY.read_text()
    assert CONFIG.read_text().count('"space_id"') == 1


def test_build_refuses_another_space(tmp_path, cfg):
    other = dict(cfg, space_id="0" * 32)
    p = tmp_path / "space.json"
    p.write_text(json.dumps(other))
    with pytest.raises(SystemExit, match="refusing"):
        a.build("c", path=p)


def test_every_example_sql_file_exists_and_uses_the_catalog_placeholder(cfg):
    for ex in examples(cfg):
        sql = (CONFIG.parent / ex["sql_file"]).read_text()
        assert "${catalog}." in sql and not re.search(r"\b\w+_catalog\.", sql), ex["sql_file"]


def test_example_tables_are_space_tables(cfg):
    tables = {t["identifier"].removeprefix("${catalog}.") for t in cfg["serialized_space"]["data_sources"]["tables"]}
    for ex in examples(cfg):
        used = set(TABLE.findall((CONFIG.parent / ex["sql_file"]).read_text()))
        assert used and used <= tables, (ex["sql_file"], used - tables)


def test_every_sample_question_has_a_trusted_sql(cfg):
    trusted = {ex["question"][0] for ex in examples(cfg)}
    for q in cfg["serialized_space"]["config"]["sample_questions"]:
        assert q["question"][0] in trusted, q["question"][0]


def test_closing_questions_read_only_reader_granted_tables(cfg):
    granted = set(re.findall(r"GRANT SELECT ON TABLE `\$\{catalog\}`\.`(\w+)`\.`(\w+)` TO `\$\{readers_group\}`",
                             GRANTS.read_text()))
    granted = {f"{s}.{t}" for s, t in granted}
    names = {Path(ex["sql_file"]).stem for ex in examples(cfg)}
    assert CLOSING_SQL <= names
    for name in CLOSING_SQL:
        used = set(TABLE.findall((CONFIG.parent / "sql" / f"{name}.sql").read_text()))
        assert used <= granted, (name, used - granted)


def test_ids_are_unique_hex_and_collections_sorted(cfg):
    s = cfg["serialized_space"]
    groups = [s["config"]["sample_questions"], s["instructions"]["text_instructions"],
              s["instructions"]["example_question_sqls"], s["instructions"]["join_specs"],
              *s["instructions"]["sql_snippets"].values()]
    ids = [x["id"] for g in groups for x in g]
    assert len(ids) == len(set(ids)) and all(re.fullmatch(r"[0-9a-f]{32}", i) for i in ids)
    for g in groups[:4]:
        assert [x["id"] for x in g] == sorted(x["id"] for x in g)
    tables = [t["identifier"] for t in s["data_sources"]["tables"]]
    assert tables == sorted(tables)
    assert len(s["instructions"]["text_instructions"]) == 1  # the service allows one


def test_build_inlines_sql_and_splits_lines_like_the_service():
    _, _, _, space = a.build("demo_catalog")
    assert "${catalog}" not in json.dumps(space)
    ti = space["instructions"]["text_instructions"][0]["content"]
    assert len(ti) > 1 and all(x.endswith("\n") for x in ti[:-1]) and not ti[-1].endswith("\n")
    for ex in space["instructions"]["example_question_sqls"]:
        assert "sql_file" not in ex and ex["sql"] and not ex["sql"][-1].endswith("\n")


def instruction(cfg):
    return "".join(cfg["serialized_space"]["instructions"]["text_instructions"][0]["content"])


# The questions about "the approved change" (CR-15 questions 2, 3 and 5). GAPS 2026-10-24 P1-8: they answer for the
# latest approval only; the append-only audit keeps every rehearsal approval.
LATEST_CHANGE_SQL = ("routing_change_and_approver", "approved_change_good_customers_and_fraud", "approved_change_interchange_kept")
LATEST = ("SELECT proposal_id FROM ${catalog}.fraud_ops.routing_change_audit\n"
          "  WHERE executed_at >= COALESCE((SELECT max(started_at) FROM ${catalog}.fraud_ops.demo_run WHERE presenter IS NULL), TIMESTAMP '1900-01-01 00:00:00')\n"
          "  ORDER BY executed_at DESC LIMIT 1")


def test_approved_change_questions_read_the_latest_approval_only(cfg):
    for name in LATEST_CHANGE_SQL:
        sql = (CONFIG.parent / "sql" / f"{name}.sql").read_text()
        assert LATEST in sql and "JOIN latest l ON l.proposal_id" in sql, name
    text = instruction(cfg)
    assert "the latest approved proposal" in text and "latest executed_at (the approval time)" in text
    assert "never list, count or add up earlier approvals" in text
    # DEMO-OPS 2026-10-24: the close answers for the current demo run only, and says where that run starts.
    assert "the current demo run is the row of fraud_ops.demo_run with the latest started_at and no presenter" in text
    assert "executed_at at or after that started_at" in text


# The app's segment words (contract.ts SEGMENT_TENURE holders, SEGMENT_CHANNEL, SEGMENT_BORDER, MCC_GROUP_LABEL).
CONTRACT = ROOT / "app" / "src" / "fraud_false_decline_demo" / "ui" / "lib" / "contract.ts"
NAMED_SQL = ("over_declines_by_source", *LATEST_CHANGE_SQL)


def app_words():
    ts = CONTRACT.read_text()
    holders = dict(re.findall(r'(T\d): \{ years: "[^"]+", holders: "([^"]+)" \}', ts))
    channel = dict(re.findall(r'(\w): "([^"]+)"', re.search(r"SEGMENT_CHANNEL[^{]*\{([^}]*)\}", ts).group(1)))
    mcc = dict(re.findall(r'(\w+): "([^"]+)"', re.search(r"MCC_GROUP_LABEL[^{]*\{([^}]*)\}", ts).group(1)))
    return holders, channel, mcc


def test_segments_are_named_in_the_apps_plain_words(cfg):
    """GAPS 2026-10-24 P2-9: answers name segments in words, never a raw code, in the words the app prints."""
    from src.common import segments

    holders, channel, mcc = app_words()
    assert set(holders) == {b[0] for b in segments.TENURE_BANDS} and set(mcc) == set(segments.MCC_GROUPS)
    assert set(channel) == set(segments.CHANNELS.values())
    text = instruction(cfg)
    assert "Never print a raw segment code" in text
    for code in segments.HERO_SEGMENTS:
        words = f"{holders[code[:2]]}, {channel[code[2]]}, cross-border {mcc[code[4:]]}"
        assert f"{code} is {words}" in text, code
    for name in NAMED_SQL:
        sql = (CONFIG.parent / "sql" / f"{name}.sql").read_text()
        assert "AS segment_name" in sql, name
        for t, w in holders.items():
            assert f"'{t}' THEN '{w}'" in sql or f"ELSE '{w}'" in sql, (name, t)
        for c, w in channel.items():
            assert f"'{c}' THEN '{w}'" in sql or f"ELSE '{w}'" in sql, (name, c)
        assert not re.search(r"'(5y\+|1-5y|<1y|pos)'", sql), name


def test_no_em_or_en_dashes():
    for p in [CONFIG, *sorted((CONFIG.parent / "sql").glob("*.sql")), CONFIG.parent / "apply_space.py"]:
        assert "—" not in p.read_text() and "–" not in p.read_text(), p.name
