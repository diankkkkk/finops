"""Mosaic AI Foundation Model client (OpenAI-compatible).

Two uses:
  * AML investigation summary — grounded strictly in retrieved aggregates.
  * Ask-Genie graceful fallback — answers over curated SQL results.
Never invents evidence; always defers final disposition to a human.
"""
from openai import OpenAI
from .config import get_workspace_host, get_oauth_token, SERVING_ENDPOINT


def _client() -> OpenAI:
    return OpenAI(api_key=get_oauth_token(),
                  base_url=f"{get_workspace_host()}/serving-endpoints")


def _chat(system: str, user: str, max_tokens: int = 700) -> str:
    kwargs = dict(
        model=SERVING_ENDPOINT,
        messages=[{"role": "system", "content": system},
                  {"role": "user", "content": user}],
        max_tokens=max_tokens,
    )
    try:
        resp = _client().chat.completions.create(temperature=0.2, **kwargs)
    except Exception:
        # Some newer endpoints (e.g. Claude Sonnet 5) reject the temperature param.
        resp = _client().chat.completions.create(**kwargs)
    return resp.choices[0].message.content


def investigate_aml(facts: str) -> str:
    system = (
        "You are the AML investigation copilot inside Atlas Global Bank's Tokenized "
        "Deposit Control Tower. You assist a financial-crime analyst. You NEVER decide "
        "the disposition — deterministic rules produced the score; you explain the "
        "typology and recommend a human next step. Use ONLY the figures provided; do "
        "not invent counterparties, amounts, or facts not present. Be regulator-aware "
        "(BSA/AML, SAR). Output exactly three short sections: **Assessment**, "
        "**Likely typology**, **Recommended next action**. Keep under 170 words. End "
        "with the line: HUMAN REVIEW REQUIRED — this is a decision-support summary, not a filing."
    )
    return _chat(system, facts, max_tokens=650)


def answer_over_data(question: str, evidence: str) -> str:
    system = (
        "You are the analytics copilot for Atlas Global Bank's Tokenized Deposit "
        "Control Tower. Answer the executive's question using ONLY the query results "
        "provided as EVIDENCE. Cite concrete figures. If the evidence does not contain "
        "the answer, say so plainly. Do not invent numbers. Be concise (under 160 words), "
        "specific, and business-readable. Where relevant, note whether activity looks "
        "benign or warrants review, but never overstate certainty."
    )
    return _chat(system, f"Question: {question}\n\nEVIDENCE:\n{evidence}", max_tokens=650)
