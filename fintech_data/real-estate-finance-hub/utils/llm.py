"""Claude access via Databricks Foundation Model serving.

Uses the workspace's hosted Claude endpoint (databricks-claude-sonnet-4-6) over
the OpenAI-compatible serving API. No external Anthropic key needed — the app's
service principal (or local profile) authenticates. All calls degrade gracefully.
"""
import os
import json
import requests

from databricks.sdk.core import Config
import config


def _cfg():
    profile = os.environ.get("DATABRICKS_CONFIG_PROFILE")
    return Config(profile=profile) if profile else Config()


def _endpoint_url(model):
    cfg = _cfg()
    host = cfg.host.rstrip("/")
    headers = dict(cfg.authenticate())  # includes Authorization bearer
    headers["Content-Type"] = "application/json"
    return f"{host}/serving-endpoints/{model}/invocations", headers


def chat_raw(messages, system=None, max_tokens=700, temperature=0.2,
             tools=None, model=None):
    """Return the raw assistant message dict (supports tool calls). None on error."""
    model = model or config.LLM_ENDPOINT
    try:
        url, headers = _endpoint_url(model)
        msgs = []
        if system:
            msgs.append({"role": "system", "content": system})
        msgs.extend(messages)
        payload = {"messages": msgs, "max_tokens": max_tokens, "temperature": temperature}
        if tools:
            payload["tools"] = tools
        r = requests.post(url, headers=headers, json=payload, timeout=90)
        r.raise_for_status()
        data = r.json()
        return data["choices"][0]["message"]
    except Exception as e:  # noqa
        print(f"[llm.chat_raw] {type(e).__name__}: {str(e)[:200]}")
        return None


def chat_text(messages, system=None, max_tokens=700, temperature=0.2, model=None,
              fallback="The AI assistant is temporarily unavailable. Please try again."):
    msg = chat_raw(messages, system=system, max_tokens=max_tokens,
                   temperature=temperature, model=model)
    if not msg:
        return fallback
    return (msg.get("content") or "").strip() or fallback


def ask(user_text, system=None, **kw):
    return chat_text([{"role": "user", "content": user_text}], system=system, **kw)


def extract_json(text):
    """Pull the first JSON object out of a model response."""
    if not text:
        return {}
    text = text.strip()
    if text.startswith("```"):
        text = text.split("```")[1]
        text = text[4:] if text.lower().startswith("json") else text
    try:
        return json.loads(text)
    except Exception:
        a, b = text.find("{"), text.rfind("}")
        if a >= 0 and b > a:
            try:
                return json.loads(text[a:b + 1])
            except Exception:
                return {}
    return {}
