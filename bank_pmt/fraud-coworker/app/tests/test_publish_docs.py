"""K4: the field-enablement brief and maintainer dossier render from the K1 manifest only, label the data
synthetic, and refuse or downgrade on planted digest, result, freshness and coverage failures."""

import datetime as dt
import json
import re

import pytest
from fins_coworker.publication import PublicationStatus, classify_evidence

from certification import publish_docs
from certification.generate_manifests import REPO_ROOT, _plants, stable_id
from tests.test_certification_manifest import NOW, ROWS, SHA, _wheel, manifest, repo, row  # noqa: F401

AS_OF = dt.datetime(2026, 10, 22, 0, 0, tzinfo=dt.timezone.utc)
COMPLETE = [
    row("T1", "delay_60ms", False, "2026-10-21T22:10:00.000Z", "job-111_111_111_111_111"),
    row("T1", "none", True, "2026-10-21T22:12:00.000Z", "job-222_222_222_222_222"),
    row("T2", "drop_reasons", False, "2026-10-21T22:38:37.286Z", "job-938_680_680_059_637"),
    row("T2", "none", True, "2026-10-21T22:39:58.786Z", "job-640_569_259_350_995"),
    row("T4P", "non_champion", False, "2026-10-21T22:41:00.000Z", "job-333_333_333_333_333"),
    row("T4P", "none", True, "2026-10-21T22:43:00.000Z", "job-444_444_444_444_444"),
    row("T4L", "shift_window", False, "2026-10-21T22:44:00.000Z", "job-555_555_555_555_555"),
    row("T4L", "none", True, "2026-10-21T22:45:00.000Z", "job-666_666_666_666_666"),
    row("RUNS", "regrant_group", False, "2026-10-21T22:46:00.000Z", "job-777_777_777_777_777"),
    row("RUNS", "auditor_writes", False, "2026-10-21T22:46:20.000Z", "job-777_777_777_777_778"),
    row("RUNS", "quorum_one", False, "2026-10-21T22:46:40.000Z", "job-777_777_777_777_779"),
    row("RUNS", "none", True, "2026-10-21T22:47:00.000Z", "job-888_888_888_888_888"),
    *ROWS,
]


def _write(tmp_path, m):
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(m.to_dict(), indent=1, sort_keys=True))
    return path


def _prose_numbers(text):
    """Digit runs outside code spans, code blocks and table rows (the table cells are manifest fields)."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    text = "\n".join(line for line in text.splitlines() if not line.startswith("|"))
    return re.findall(r"\d+(?:[.,]\d+)*", re.sub(r"`[^`]*`", "", text))


def test_profile_requires_every_declared_gate_and_plant():
    expected = {"static.kit-wheel"}
    for gate, plants in _plants(REPO_ROOT).items():
        expected.add(f"gate.{gate.lower()}.real")
        expected |= {f"gate.{gate.lower()}.plant.{stable_id(p).replace('.', '-')}" for p in plants}
        assert gate in publish_docs.GATES
        assert all(p in publish_docs.PLANTS for p in plants)
    assert {r.check_id for r in publish_docs.PROFILE.requirements} == expected


def test_docs_render_from_manifest_with_absent_gates_missing(repo, tmp_path):
    brief, dossier = publish_docs.render(_write(tmp_path, manifest(repo)), AS_OF)
    for doc in (brief, dossier):
        assert publish_docs.SYNTHETIC_LABEL in doc
        assert publish_docs.EM_DASH not in doc
        assert "## Evidence status: NOT CERTIFIED" in doc and "Evidence status: VERIFIED" not in doc
        assert "Required checks passed: 6 of 18." in doc
        assert "`gate.t1.real`" in doc and "`gate.t2.plant.drop-reasons`" in doc
        assert "| `gate.t4.real` | T4 | `none` | passed | `job-570.212.291.752.809` |" in doc
        assert "Evidence assessed at: `2026-10-22T00:00:00Z`" in doc
    assert "## How to use this in the field" in brief and "## Regenerate" in dossier


def test_prose_numbers_come_only_from_the_manifest(repo, tmp_path):
    m = manifest(repo)
    source = json.dumps(m.to_dict()) + "2026-10-22T00:00:00Z"
    brief, dossier = publish_docs.render(_write(tmp_path, m), AS_OF)
    profile_counts = {"6", "18"}  # passed and required counts in the summary line
    for doc in (brief, dossier):
        preface = doc.split("\n---\n")[0]  # the kit's fixed boilerplate below it names its own versions
        stray = [n for n in _prose_numbers(preface) if n not in source and n not in profile_counts]
        assert not stray, stray


def test_complete_evidence_renders_verified(repo, tmp_path):
    brief, dossier = publish_docs.render(_write(tmp_path, manifest(repo, COMPLETE)), AS_OF)
    for doc in (brief, dossier):
        assert "## Evidence status: VERIFIED" in doc and "#### Evidence status: VERIFIED" in doc
        assert "Required checks passed: 18 of 18." in doc and "Missing:" not in doc


def test_planted_gate_that_did_not_refuse_renders_failed(repo, tmp_path):
    rows = [r for r in COMPLETE if r["plant"] != "pan_row"]
    rows.append(row("T7", "pan_row", True, "2026-10-21T22:28:14.139Z", "job-777_284_736_235_719"))
    brief, _ = publish_docs.render(_write(tmp_path, manifest(repo, rows)), AS_OF)
    assert "## Evidence status: NOT CERTIFIED" in brief
    assert "- Failed: `gate.t7.plant.pan-row`, `gate.t7.real`." in brief


def test_old_evidence_renders_stale(repo, tmp_path):
    m = manifest(repo, COMPLETE)
    later = AS_OF + publish_docs.PROFILE.max_evidence_age + dt.timedelta(days=1)
    assert {c.status for c in classify_evidence(m, publish_docs.PROFILE, as_of=later)} == {PublicationStatus.STALE}
    brief, _ = publish_docs.render(_write(tmp_path, m), later)
    assert "## Evidence status: NOT CERTIFIED" in brief and "- Stale:" in brief


def _render_args(repo, tmp_path, manifest_path):
    rows = tmp_path / "rows.json"
    rows.write_text(json.dumps(ROWS))
    return ["render", "--manifest", str(manifest_path), "--repo", str(repo), "--app-wheel", str(_wheel(repo)),
            "--rows-json", str(rows), "--brief", str(tmp_path / "brief.md"), "--dossier", str(tmp_path / "dossier.md"),
            "--as-of", "2026-10-22T00:00:00Z"]


def test_planted_app_wheel_digest_mismatch_refuses_to_render(repo, tmp_path, capsys):
    args = _render_args(repo, tmp_path, _write(tmp_path, manifest(repo)))
    _wheel(repo).write_bytes(b"a different build")
    assert publish_docs.main(args) == 2
    assert "app wheel digest mismatch" in capsys.readouterr().err
    assert not (tmp_path / "brief.md").exists() and not (tmp_path / "dossier.md").exists()


def test_hand_edited_manifest_result_refuses_to_render(repo, tmp_path, capsys):
    payload = manifest(repo).to_dict()
    payload["checks"]["gate.t4.real"]["result"] = "failed"
    payload["result"] = "failed"  # shape-valid, so only the source check can catch it
    path = tmp_path / "manifest.json"
    path.write_text(json.dumps(payload))
    assert publish_docs.main(_render_args(repo, tmp_path, path)) == 2
    assert "does not match the gate rows" in capsys.readouterr().err
    assert not (tmp_path / "brief.md").exists()


def test_check_passes_on_render_and_fails_on_a_hand_edit(repo, tmp_path, capsys):
    path = _write(tmp_path, manifest(repo))
    assert publish_docs.main(_render_args(repo, tmp_path, path)) == 0
    check = ["check", "--manifest", str(path), "--brief", str(tmp_path / "brief.md"),
             "--dossier", str(tmp_path / "dossier.md")]
    assert publish_docs.main(check) == 0
    dossier = tmp_path / "dossier.md"
    dossier.write_text(dossier.read_text().replace("NOT CERTIFIED", "VERIFIED", 1))
    assert publish_docs.main(check) == 1
    assert "drift" in capsys.readouterr().err


def test_committed_docs_match_the_committed_manifest():
    assert publish_docs.main(["check"]) == 0
