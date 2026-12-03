"""Foundation Model API client (briefing + chat)."""
from __future__ import annotations

from typing import Iterable

from openai import OpenAI

from .config import get_oauth_token, get_workspace_host, SERVING_ENDPOINT


def get_llm_client() -> OpenAI:
    return OpenAI(
        api_key=get_oauth_token(),
        base_url=f"{get_workspace_host()}/serving-endpoints",
    )


def chat(prompt: str, system: str | None = None, max_tokens: int = 800) -> str:
    msgs = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.append({"role": "user", "content": prompt})
    resp = get_llm_client().chat.completions.create(
        model=SERVING_ENDPOINT,
        messages=msgs,
        max_tokens=max_tokens,
        temperature=0.3,
    )
    return resp.choices[0].message.content or ""


def chat_messages(
    messages: Iterable[dict],
    system: str | None = None,
    max_tokens: int = 800,
    endpoint: str | None = None,
) -> str:
    msgs: list[dict] = []
    if system:
        msgs.append({"role": "system", "content": system})
    msgs.extend(messages)
    try:
        resp = get_llm_client().chat.completions.create(
            model=endpoint or SERVING_ENDPOINT,
            messages=msgs,
            max_tokens=max_tokens,
            temperature=0.3,
        )
        return resp.choices[0].message.content or ""
    except Exception:
        # Fall back to the default endpoint if a non-default one is missing.
        if endpoint and endpoint != SERVING_ENDPOINT:
            resp = get_llm_client().chat.completions.create(
                model=SERVING_ENDPOINT,
                messages=msgs,
                max_tokens=max_tokens,
                temperature=0.3,
            )
            return resp.choices[0].message.content or ""
        raise
