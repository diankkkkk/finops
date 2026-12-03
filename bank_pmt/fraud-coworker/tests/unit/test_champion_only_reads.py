"""GAPS P0-1 guard: a candidate T4 run (--candidate-version, RETRAIN-PLAN) writes fraud_ops.t4_offline_result and
fraud_ops.t4_source_matrix like a champion run. Every reader that puts T4 numbers on screen or picks the beat 4 hero
keeps champion runs only, so an unpromoted candidate never reaches the demo."""
import re
from pathlib import Path

from src.sim import injector_pick

ROOT = Path(__file__).resolve().parents[1].parent
DATASOURCE = (ROOT / "app" / "src" / "fraud_false_decline_demo" / "backend" / "datasource.py").read_text()
CHAMPION_ONLY = "get_json_object(config, '$.candidate_version') IS NULL"


def sql(name):
    return re.search(rf'{name} = """(.*?)"""', DATASOURCE, re.S).group(1)


def test_app_t4_reads_are_champion_only():
    for name in ("_CASES_SQL", "_SOURCE_MATRIX_SQL", "_GATE_ROWS_SQL"):
        assert CHAMPION_ONLY in sql(name), name


def test_injector_t_star_is_champion_only():
    assert CHAMPION_ONLY in injector_pick.t_star_sql("c")


def test_every_app_reader_of_t4_results_is_covered():
    readers = re.findall(r'(_[A-Z0-9_]+_SQL) = """(?:(?!""").)*fraud_ops\.(?:t4_offline_result|gate_run)', DATASOURCE, re.S)
    # A reader gated on T5 rows (the AC-21 recorded refusal) reads no T4 result, so it needs no champion filter.
    t4_readers = {n for n in readers if "gate_id = 'T5'" not in sql(n)}
    assert t4_readers == {"_CASES_SQL", "_SOURCE_MATRIX_SQL", "_GATE_ROWS_SQL"}, readers
