"""GAPS 2026-10-22 P1-9: the case card leaked raw feature names ("amount sum 24h lowers risk") and an encoded
"Merchant type 0". The UI's plain-words table is keyed by `MODEL_FEATURES` in ui/lib/contract.ts; this test holds
that list to the model's own feature vector in src/features/definitions.py, and the vitest suite holds every
listed feature to a plain-words line, a desk label and a decoded value."""

import ast
import re

from .conftest import APP_DIR, REPO_ROOT

CONTRACT = APP_DIR / "src" / "fraud_false_decline_demo" / "ui" / "lib" / "contract.ts"
DEFINITIONS = REPO_ROOT / "src" / "features" / "definitions.py"


def model_features() -> list[str]:
    tree = ast.parse(DEFINITIONS.read_text())
    node = next(n for n in tree.body if isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "FEATURES" for t in n.targets))
    return [name for name, _ in ast.literal_eval(node.value)]


def ui_features() -> list[str]:
    m = re.search(r"export const MODEL_FEATURES = \[(.*?)\] as const;", CONTRACT.read_text(), re.S)
    assert m, "contract.ts must export MODEL_FEATURES"
    return re.findall(r'"([a-z0-9_]+)"', m.group(1))


def test_ui_feature_list_is_the_model_feature_vector():
    assert ui_features() == model_features()


def test_ui_decodes_the_model_encodings_in_order():
    # mcc_group and payment_channel arrive as the model's integer codes (definitions.py ENCODINGS).
    text = CONTRACT.read_text()
    segments = (REPO_ROOT / "src" / "common" / "segments.py").read_text()
    groups_m = re.search(r"^MCC_GROUPS = (\[.*?\])", segments, re.M)
    channels_m = re.search(r"^CHANNELS = (\{.*?\})", segments, re.M)
    assert groups_m and channels_m, "segments.py defines MCC_GROUPS and CHANNELS"
    groups = ast.literal_eval(groups_m.group(1))
    channels = list(ast.literal_eval(channels_m.group(1)))
    assert f"const MCC_GROUP_BY_CODE = {groups!r}".replace("'", '"') in text
    assert channels == ["pos", "online", "mobile"], "CHANNEL_BY_CODE in contract.ts follows this order"
