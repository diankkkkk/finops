"""The repo's governance docs say one thing (parent notes, 2026-10-22): the three-layer sentence, verbatim, in
every doc that describes governance, and none of the pre-10/21 wording that put the app SP in the approvers
group or gave it a write on the routing path.
"""
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

GOVERNANCE_SENTENCE = (
    "Three layers: the approval broker (exact digest, approver distinct from proposer), the UC grant (MODIFY on "
    "fraud.rule_version to fraud-demo-approvers, which has no service principals), and the Lakebase role (only the "
    "approver's OBO role may upsert the active row). T5 tries the agent SP and the app SP against all three."
)

GOVERNANCE_DOCS = ["README.md", "docs/BUILD-SPEC.md", "docs/build-history/prd_gate2.md", "docs/architecture/README.md"]
# History keeps the schema names it was written with (scripts/collapse_schemas.py skips these folders on purpose), so a
# history doc is not held to the current sentence's names. The wording checks below still run on it.
HISTORY = ("docs/history/", "docs/rehearsals/", "docs/reviews/", "docs/build-history/")

# Wording from before parent note 7 (2026-10-21) and the 2026-10-22 decisions. Each one says a service principal
# is in fraud-demo-approvers or writes the routing path.
STALE = [
    "The app SP holds `MODIFY` only through the approvers group",
    "Membership in the approvers group (Q3), for `fraud.rule_version`",
    "dispatch, app SP via approvers group",
    "with Spencer and the app SP now",
    "Marc Leprince (does Marc need adding to the workspace first?) and the app SP",
    "The app SP joins the group at app deploy",
    "The app SP's Lakebase role is the only role with `INSERT` and `UPDATE`",
    "The app SP role gets `SELECT`, `INSERT` and `UPDATE` on `routing.segment_routing_active`",
    "`RoutingDispatcher.dispatch` runs as the app SP",
    "Layer 2 does not stop the app SP",
]


def text(rel: str) -> str:
    return (ROOT / rel).read_text()


@pytest.mark.parametrize("doc", GOVERNANCE_DOCS)
def test_governance_sentence_is_verbatim_in_every_governance_doc(doc):
    if doc.startswith(HISTORY):
        pytest.skip(f"{doc} is history: it keeps the names it was written with")
    assert GOVERNANCE_SENTENCE in text(doc), f"{doc} describes governance without the three-layer sentence"


def test_governance_sentence_follows_the_writing_rules():
    assert "—" not in GOVERNANCE_SENTENCE
    assert "fraud-demo-approvers" in GOVERNANCE_SENTENCE and "no service principals" in GOVERNANCE_SENTENCE


@pytest.mark.parametrize("doc", GOVERNANCE_DOCS)
def test_no_doc_puts_a_service_principal_in_the_approvers_group(doc):
    body = text(doc)
    found = [s for s in STALE if s in body]
    assert not found, f"{doc} still has pre-10/22 governance wording: {found}"


# D14 amendment (2026-10-22): one bundle target per workspace; disputes is the live target; demo retires at the
# old workspace's expiry. Wording that says `demo` is the only target, or deploys to it, is stale.
STALE_D14 = [
    "one target `demo`",
    "one target demo",
    "exactly one key, `demo`",
    "bundle deploy -t demo",
    "bundle validate -t demo",
    "root bundle target demo",
    "target `demo`, with",
]


@pytest.mark.parametrize("doc", GOVERNANCE_DOCS)
def test_no_doc_says_demo_is_the_only_or_live_target(doc):
    body = text(doc)
    found = [s for s in STALE_D14 if s in body]
    assert not found, f"{doc} still has pre-D14-amendment target wording: {found}"


# T5 bar (2026-10-22): all six refusals, the agent SP and the app SP against all three layers. Wording that sets a
# narrower bar (one principal, two layers) is stale.
STALE_T5 = [
    "A planted direct write from the agent's principal is refused by the broker and by the UC grant",
    "The app shows both refusals",
]


@pytest.mark.parametrize("doc", GOVERNANCE_DOCS)
def test_no_doc_sets_a_t5_bar_below_six_refusals(doc):
    body = text(doc)
    found = [s for s in STALE_T5 if s in body]
    assert not found, f"{doc} still has a pre-six-refusals T5 bar: {found}"


@pytest.mark.parametrize("doc", GOVERNANCE_DOCS)
def test_grant_files_the_docs_name_exist(doc):
    paths = set(re.findall(r"`(src/schema/[\w./-]+\.(?:sql|py))`", text(doc)))
    missing = sorted(p for p in paths if not (ROOT / p).exists())
    assert not missing, f"{doc} names grant files that do not exist: {missing}"


# W4: the as-built diagram names the live pieces of 2026-10-22, and every .mmd has its rendered SVG and PNG.
AS_BUILT_NODES = [
    "live mode",
    "Portfolio agent",
    "Genie G1",
    "G3",
    "feed_simulator",
    "segment_metrics_eval",
    "injector_pick",
    "approver OBO role",
    "no service principals",
]


@pytest.mark.parametrize("node", AS_BUILT_NODES)
def test_as_built_diagram_names_live_pieces(node):
    assert node in text("docs/architecture/as-built.mmd")


@pytest.mark.parametrize("mmd", sorted((ROOT / "docs/architecture").glob("*.mmd")), ids=lambda p: p.stem)
def test_every_diagram_is_rendered(mmd):
    for ext in (".svg", ".png"):
        assert mmd.with_suffix(ext).exists(), f"{mmd.name}: run docs/architecture/render.sh"


# W5: the hand-built 16:9 slide figure. 1920x1080, beats 1 to 4 called out, live and simulated marked, sentence verbatim.
SLIDE = "docs/architecture/as-built-16x9.svg"


def slide_text() -> str:
    return " ".join(re.sub(r"<[^>]+>", " ", text(SLIDE)).replace("&apos;", "'").split())


def test_slide_figure_is_16x9():
    assert 'viewBox="0 0 1920 1080"' in text(SLIDE)
    head = (ROOT / SLIDE).with_suffix(".png").read_bytes()[:24]
    width, height = int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")
    assert width * 9 == height * 16, f"as-built-16x9.png is {width}x{height}: run docs/architecture/render-16x9.sh"


@pytest.mark.parametrize("label", ["The decline", "The compare", "The agent", "The approval",
                                   "live in the workspace", "simulated", "built, not live yet"])
def test_slide_figure_calls_out_beats_and_live_vs_simulated(label):
    assert label in slide_text()


def test_slide_figure_carries_the_governance_sentence_and_no_em_dash():
    assert GOVERNANCE_SENTENCE in slide_text()
    assert "—" not in text(SLIDE)


# W6: COPY-REQUESTS.md. Each request is sourced in this repo, cited paths exist, and no number is filled
# without the run_id behind it.
COPY = "docs/build-history/COPY-REQUESTS.md"
RUN_ID = re.compile(r"job-[\w-]+|run_id[:= ]+`?[\w-]{6,}")


def copy_requests() -> list[str]:
    return re.split(r"\n(?=### CR-\d+\.)", text(COPY).split("## Filled")[0])[1:]


def test_copy_requests_each_carry_a_proposal_and_a_source():
    requests = copy_requests()
    assert requests, f"{COPY} has no CR sections"
    for cr in requests:
        name = cr.split("\n", 1)[0]
        assert "**Proposed" in cr, f"{name}: no proposed text"
        assert "**Source:**" in cr or "**Why and source:**" in cr, f"{name}: no source"


def test_copy_requests_cite_paths_that_exist():
    cited = set(re.findall(r"`((?:src|app|docs|tests)/[\w./$-]+?)(?::\d+)?`", text(COPY)))
    missing = sorted(p for p in cited if not (ROOT / p).exists())
    assert not missing, f"{COPY} cites paths that do not exist: {missing}"


def test_copy_requests_fill_numbers_only_with_a_run_id():
    body = text(COPY)
    assert "—" not in body
    if not COPY.startswith(HISTORY):  # build-history keeps its names; the sentence check is for the live docs only
        assert GOVERNANCE_SENTENCE in body
    key = body.split("## Number key")[1].split("## Requests")[0]
    for row in [r for r in key.splitlines() if r.startswith("| `{")]:
        filled = row.rstrip(" |").rsplit("|", 1)[1].strip()
        assert filled == "pending" or RUN_ID.search(filled), f"filled without a run_id: {row}"
    for line in body.split("## Filled")[1].splitlines():
        if re.search(r"\d", line):
            assert RUN_ID.search(line), f"filled without a run_id: {line}"
