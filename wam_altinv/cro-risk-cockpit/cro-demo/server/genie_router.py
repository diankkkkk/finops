"""genie_router.py — LLM-based router that picks the right domain Genie space.

The Risk Cockpit owns 5 Genie spaces:

  - market     · trading book, VaR, ETFs, factor risk
  - liquidity  · LCR/NSFR/HQLA/IRRBB/FR 2052a daily
  - capital    · CET1/RWA/CCAR
  - oprisk     · op loss events, KRIs, SMA capital, submission status
  - wide       · cross-domain catch-all (used as low-confidence fallback)

For each NL question, this module calls Llama 3.3 70B on the cockpit's
workspace serving endpoint and asks it to classify the question into one
of {market, liquidity, capital, oprisk, mixed}, with a confidence score
and one-clause reason. Confidence < `FALLBACK_THRESHOLD` (or `mixed`)
routes to `wide`.

Caller is responsible for:
  - keeping conv_id→space mapping stable across turns (don't re-route an
    existing conversation — see chat.py for the lookup)
  - surfacing the returned `SpaceChoice` to the UI badge
"""
from __future__ import annotations
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

import requests as _req

FALLBACK_THRESHOLD = 0.6
ROUTER_MODEL       = "databricks-meta-llama-3-3-70b-instruct"

_SPACES_JSON = Path(__file__).parent.parent / "genie_spaces.json"


@dataclass
class SpaceChoice:
    name: str            # market | liquidity | capital | oprisk | wide
    space_id: str
    confidence: float
    reason: str
    fell_back: bool      # True when low-confidence/mixed → wide fallback


_SPACE_IDS: dict[str, str] = {}


def load_spaces() -> dict[str, str]:
    """Lazy-load space-id mapping. Cached for the life of the process."""
    global _SPACE_IDS
    if not _SPACE_IDS:
        if not _SPACES_JSON.exists():
            raise RuntimeError(
                f"genie_spaces.json missing at {_SPACES_JSON} — "
                "run setup_genie_space.py first."
            )
        _SPACE_IDS = json.loads(_SPACES_JSON.read_text())
    return _SPACE_IDS


# Friendly labels for the UI badge
SPACE_LABELS = {
    "market":    "Market Risk Genie",
    "liquidity": "Liquidity & ALM Genie",
    "capital":   "Capital & CCAR Genie",
    "oprisk":    "Op Risk & Compliance Genie",
    "wide":      "Wide (cross-domain) Genie",
}


ROUTER_SYSTEM_PROMPT = """You route risk-domain questions to one of 4 Genie spaces. Return JSON ONLY.

Spaces:
  market    — funds, positions, VaR/ES, ETFs, factor risk, trade book, risk signals, news, sector/issuer/rating materialized views, DV01/CS01
  liquidity — LCR/NSFR/HQLA, funding sources, cashflow ladder, IRRBB (EVE/NII/repricing/NMD), intraday peaks, FR 2052a *daily schedule values*, funding concentrations
  capital   — CET1/Tier1/Total Capital *ratios as the question's subject*, RWA decomposition, CCAR scenarios + projections, capital actions plan, stress capital impact, CCAR submission history
  oprisk    — op loss events (Basel 7), KRIs, SMA/BIA capital, FR 2052a *submission on-time track record*

PRECEDENCE RULES (apply BEFORE choosing a space — these override the descriptions above):

  P1. ANY of {"IRRBB", "EVE", "ΔEVE", "delta EVE", "Economic Value of Equity",
      "NII", "Net Interest Income", "repricing gap", "NMD", "non-maturity deposit",
      "rate shock", "PAR_UP", "PAR_DN", "STEEPENER", "FLATTENER"}
      → liquidity. ALWAYS. Even if "CET1" appears (CET1 is just the IRRBB yardstick).
      DO NOT route to capital just because "% of CET1" is in the question.

  P2. ANY of {"LCR", "NSFR", "HQLA", "funding mix", "cashflow ladder", "intraday",
              "FR 2052a daily", "Fedwire", "CHIPS"} → liquidity.

  P3. ANY of {"CCAR scenario", "CCAR projection", "trough CET1", "9 quarter",
              "Severely Adverse", "Adverse projection", "PPNR", "capital actions",
              "stress capital", "CCAR submission"} → capital.

  P4. "CET1 ratio" / "Tier1 ratio" / "RWA" *without* any liquidity/IRRBB keyword
      → capital.

  P5. ANY of {"Basel 7", "op loss", "KRI", "key risk indicator", "SMA capital",
              "BIA capital", "Internal Fraud", "External Fraud", "BCP",
              "submission on-time", "submission status"} → oprisk.

  P6. ANY of {"VaR", "ES", "Expected Shortfall", "CVaR", "DV01", "CS01",
              "fund_id", "by sector", "by rating", "by issuer", "ETF",
              "risk signal", "signal lineage"} → market.

  P7. "mixed" ONLY if the question explicitly correlates two distinct domains
      (e.g. "compare CCAR trough to liquidity LCR trend"). Do NOT mark as mixed
      just because a metric from one domain is used as a unit in another.

Output schema (ONLY this JSON, nothing else):
  {"space": "<market|liquidity|capital|oprisk|mixed>",
   "confidence": <0.0-1.0>,
   "reason": "<which precedence rule fired, e.g. 'P1: IRRBB → liquidity'>"}

Calibration:
  - If a precedence rule fired, confidence >= 0.85.
  - If you matched on space description only (no precedence rule), confidence <= 0.7.
  - confidence < 0.6 → caller falls back to the wide space.
"""


def _llm_classify(host: str, token: str, question: str) -> Optional[dict]:
    """Returns parsed router JSON or None on any failure."""
    if not (host and token):
        return None
    if not host.startswith("http"):
        host = f"https://{host}"

    url = f"{host.rstrip('/')}/serving-endpoints/{ROUTER_MODEL}/invocations"
    body = {
        "messages": [
            {"role": "system", "content": ROUTER_SYSTEM_PROMPT},
            {"role": "user",   "content": question},
        ],
        "max_tokens": 120,
        "temperature": 0.0,
    }
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    try:
        r = _req.post(url, headers=headers, json=body, timeout=8)
        r.raise_for_status()
        raw = r.json()["choices"][0]["message"]["content"].strip()
    except Exception as e:
        print(f"[genie_router] LLM classify failed: {e}")
        return None

    # Be tolerant of triple-backticks or trailing prose.
    raw = raw.strip()
    if raw.startswith("```"):
        # strip ``` and optional 'json' tag
        raw = raw.strip("`")
        if raw.lower().startswith("json"):
            raw = raw[4:].lstrip()
    # Take the first {...} block if there's extra text.
    if not raw.startswith("{"):
        try:
            raw = raw[raw.index("{"): raw.rindex("}") + 1]
        except ValueError:
            return None
    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"[genie_router] JSON parse failed: {e}. Raw: {raw[:200]}")
        return None


# In-memory LRU cache for router decisions. The router's job is deterministic
# given the question text (temperature=0), so identical questions can skip the
# ~500 ms Llama round-trip. Bounded so memory doesn't grow unbounded; LRU
# eviction handles forgetting.
_ROUTER_CACHE: dict[str, SpaceChoice] = {}
_ROUTER_CACHE_MAX = 256


def _cache_get(key: str) -> Optional[SpaceChoice]:
    return _ROUTER_CACHE.get(key)


def _cache_put(key: str, choice: SpaceChoice) -> None:
    if len(_ROUTER_CACHE) >= _ROUTER_CACHE_MAX:
        # Drop ~1/8 of the oldest entries when full (cheap pseudo-LRU).
        for k in list(_ROUTER_CACHE)[: _ROUTER_CACHE_MAX // 8]:
            _ROUTER_CACHE.pop(k, None)
    _ROUTER_CACHE[key] = choice


def _cache_key(question: str) -> str:
    """Normalize so paraphrase-equivalent questions share a cache entry."""
    return " ".join(question.lower().split())[:300]


def pick_space(question: str, llm_host: str, llm_token: str) -> SpaceChoice:
    """Pick a Genie space for the question. Always returns a valid choice —
    on any failure, falls back to the wide space with confidence=0.0."""
    spaces = load_spaces()
    wide_id = spaces.get("wide", "")

    # Cache lookup — skips the ~500 ms Llama call for repeat questions.
    ck = _cache_key(question)
    cached = _cache_get(ck)
    if cached is not None:
        # Return a shallow copy so the caller's mutations don't poison the cache.
        return SpaceChoice(
            name=cached.name, space_id=cached.space_id,
            confidence=cached.confidence, reason=f"{cached.reason} (cached)",
            fell_back=cached.fell_back,
        )

    parsed = _llm_classify(llm_host, llm_token, question)
    if not parsed:
        # Don't cache router-unavailable — we want to retry next turn.
        return SpaceChoice(
            name="wide", space_id=wide_id,
            confidence=0.0, reason="router unavailable",
            fell_back=True,
        )

    name       = str(parsed.get("space", "mixed")).lower()
    confidence = float(parsed.get("confidence", 0.0) or 0.0)
    reason     = str(parsed.get("reason", ""))[:140]

    # Mixed or low-confidence → fall back to wide.
    if name == "mixed" or name not in {"market", "liquidity", "capital", "oprisk"} \
            or confidence < FALLBACK_THRESHOLD:
        choice = SpaceChoice(
            name="wide", space_id=wide_id,
            confidence=confidence,
            reason=reason or f"router said '{name}'",
            fell_back=True,
        )
        _cache_put(ck, choice)
        return choice

    space_id = spaces.get(name, "")
    if not space_id:
        # Router picked a space we don't have an id for — degrade to wide.
        choice = SpaceChoice(
            name="wide", space_id=wide_id,
            confidence=confidence,
            reason=f"no id for '{name}' — falling back",
            fell_back=True,
        )
        _cache_put(ck, choice)
        return choice

    choice = SpaceChoice(
        name=name, space_id=space_id,
        confidence=confidence, reason=reason,
        fell_back=False,
    )
    _cache_put(ck, choice)
    return choice


# In-memory conv_id → space_name mapping. Keeps multi-turn conversations
# pinned to the space that started them — re-routing mid-conversation would
# 403 on Genie's /conversations/{id}/messages endpoint anyway.
_CONV_SPACE: dict[str, str] = {}


def remember_conversation(conv_id: str, space_name: str) -> None:
    if conv_id:
        _CONV_SPACE[conv_id] = space_name


def conversation_space(conv_id: str) -> Optional[str]:
    return _CONV_SPACE.get(conv_id) if conv_id else None
