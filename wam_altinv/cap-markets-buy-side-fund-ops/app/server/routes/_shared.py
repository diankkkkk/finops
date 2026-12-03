"""Shared infrastructure for all route modules."""

import re
import time
import json
import logging
import aiohttp
from contextvars import ContextVar
from pydantic import BaseModel
from server.sql_client import execute_sql
from server.config import USE_LAKEBASE, CATALOG, SCHEMA
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Lightweight server-side response cache (avoids re-querying Lakebase when
# multiple browser tabs or quick refreshes hit the same endpoint).
# ---------------------------------------------------------------------------
_response_cache: dict[str, tuple[float, object]] = {}
CACHE_TTL = 300  # seconds (5 min — demo data doesn't change frequently)
MAX_CACHE_SIZE = 200  # evict oldest entries when exceeded

def _cache_get(key: str):
    entry = _response_cache.get(key)
    if entry is not None and time.time() - entry[0] < CACHE_TTL:
        return entry[1]
    return None

def _cache_set(key: str, value: object):
    # Evict oldest entries if cache is too large
    if len(_response_cache) >= MAX_CACHE_SIZE:
        oldest_key = min(_response_cache, key=lambda k: _response_cache[k][0])
        del _response_cache[oldest_key]
    _response_cache[key] = (time.time(), value)


def _cache_clear():
    """Clear all cached responses — used after data refresh."""
    _response_cache.clear()


# ---------------------------------------------------------------------------
# Fully qualified table prefix
# ---------------------------------------------------------------------------
FQ = f"{CATALOG}.{SCHEMA}"


# ---------------------------------------------------------------------------
# Query engine toggle: per-request override via X-Query-Engine header
# ---------------------------------------------------------------------------
_query_engine: ContextVar[str] = ContextVar('query_engine', default='lakebase')


# ---------------------------------------------------------------------------
# AI Model toggle: per-request override via X-AI-Model header
# ---------------------------------------------------------------------------
_ai_model: ContextVar[str] = ContextVar('ai_model', default='databricks-claude-sonnet-4-6')

AI_MODELS = {
    "databricks-claude-sonnet-4-6": {"label": "Claude Sonnet 4.6", "provider": "Anthropic"},
    "databricks-claude-opus-4-6": {"label": "Claude Opus 4.6", "provider": "Anthropic"},
    "databricks-gpt-5-4": {"label": "GPT-5.4", "provider": "OpenAI"},
    "databricks-gpt-5-4-mini": {"label": "GPT-5.4 Mini", "provider": "OpenAI"},
    "databricks-gemini-2-5-pro": {"label": "Gemini 2.5 Pro", "provider": "Google"},
    "databricks-gemini-2-5-flash": {"label": "Gemini 2.5 Flash", "provider": "Google"},
    # Open-source models served via Databricks Foundation Model API (pay-per-token)
    "databricks-meta-llama-3-3-70b-instruct": {"label": "Llama 3.3 70B", "provider": "Meta"},
    "databricks-llama-4-maverick": {"label": "Llama 4 Maverick", "provider": "Meta"},
    "databricks-qwen3-next-80b-a3b-instruct": {"label": "Qwen3-Next 80B", "provider": "Alibaba"},
    "databricks-gpt-oss-120b": {"label": "GPT-OSS 120B", "provider": "OpenAI (open weights)"},
}


# ---------------------------------------------------------------------------
# Query helper: use Lakebase or SQL Warehouse based on engine preference
# ---------------------------------------------------------------------------
async def run_query(query_lakebase: str, query_warehouse: Optional[str] = None) -> list[dict]:
    """Execute a query against Lakebase or SQL Warehouse.

    The engine is determined by the per-request context variable _query_engine,
    set from the X-Query-Engine header. Default is 'lakebase'.
    """
    engine = _query_engine.get()

    if engine == 'lakebase' and USE_LAKEBASE:
        try:
            from server.lakebase_client import is_available, execute_query
            if is_available():
                return await execute_query(query_lakebase)
        except Exception as e:
            logger.warning(f"Lakebase query failed, falling back to SQL Warehouse: {e}")

    # SQL Warehouse (explicit choice or fallback)
    return await execute_sql(query_warehouse or query_lakebase)


# ---------------------------------------------------------------------------
# Genie Chat models
# ---------------------------------------------------------------------------
class GenieStartRequest(BaseModel):
    content: str

class GenieMessageRequest(BaseModel):
    conversation_id: str
    content: str


# ---------------------------------------------------------------------------
# Input sanitization helper
# ---------------------------------------------------------------------------
VALID_FILTER_PATTERN = re.compile(r'^[a-zA-Z0-9_ \-.,&/()]+$')


# ---------------------------------------------------------------------------
# Brand constants
# ---------------------------------------------------------------------------
BRAND_NAME = "Summit Harbor Capital"
BRAND_PARENT = "Summit Harbor Group"


# ---------------------------------------------------------------------------
# Foundation Model API streaming
# ---------------------------------------------------------------------------

DEFAULT_LLM_MODEL = "databricks-claude-sonnet-4-6"

# Shared aiohttp session for LLM API calls
_llm_session: Optional[aiohttp.ClientSession] = None


async def _get_llm_session() -> aiohttp.ClientSession:
    global _llm_session
    if _llm_session is None or _llm_session.closed:
        _llm_session = aiohttp.ClientSession()
    return _llm_session


def _extract_delta_text(content) -> str:
    """Normalize a streaming delta's `content` into answer text.

    Most models send `content` as a plain string. Reasoning models served via
    FMAPI (e.g. GPT-OSS) instead send a list of typed parts, where the
    chain-of-thought arrives as {"type": "reasoning", ...} and only the final
    answer as {"type": "text", "text": "..."} (or as plain strings on separate
    chunks). We stream the answer text only and drop reasoning parts.
    """
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for part in content:
            if isinstance(part, str):
                out.append(part)
            elif isinstance(part, dict) and part.get("type") == "text":
                out.append(part.get("text", ""))
            # reasoning / summary parts are intentionally skipped
        return "".join(out)
    return ""


async def _stream_from_fmapi(
    messages: list,
    model: Optional[str] = None,
    max_tokens: int = 1000,
    temperature: float = 0.3,
):
    """Core SSE streaming generator for the Databricks Foundation Model API.

    Uses the per-request _ai_model context var if no model is explicitly passed.
    """
    from server.config import get_workspace_host, get_auth_headers

    # Use context var model (set from X-AI-Model header) if not explicitly provided
    if model is None:
        model = _ai_model.get()

    host = get_workspace_host()
    auth_headers = get_auth_headers()
    url = f"{host}/serving-endpoints/{model}/invocations"

    headers = {**auth_headers, "Content-Type": "application/json"}
    payload = {
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
    }

    try:
        session = await _get_llm_session()
        async with session.post(url, json=payload, headers=headers) as response:
            if response.status != 200:
                error_text = await response.text()
                logger.error(f"LLM API error ({response.status}): {error_text[:200]}")
                yield f"data: {json.dumps({'error': f'LLM API error: {response.status}'})}\n\n"
                return

            async for line in response.content:
                decoded = line.decode("utf-8").strip()
                if not decoded:
                    continue
                if decoded.startswith("data: "):
                    data_str = decoded[6:]
                    if data_str == "[DONE]":
                        yield "data: [DONE]\n\n"
                        return
                    try:
                        chunk = json.loads(data_str)
                        choices = chunk.get("choices", [])
                        if not choices:
                            continue
                        delta = choices[0].get("delta", {})
                        content = _extract_delta_text(delta.get("content", ""))
                        if content:
                            yield f"data: {json.dumps({'content': content})}\n\n"
                    except (json.JSONDecodeError, IndexError, KeyError):
                        continue
        yield "data: [DONE]\n\n"
    except Exception as e:
        logger.error(f"LLM streaming error: {e}")
        yield f"data: {json.dumps({'error': str(e)})}\n\n"
        yield "data: [DONE]\n\n"


async def stream_llm_response(
    system_prompt: str,
    user_prompt: str,
    model: Optional[str] = None,
    max_tokens: int = 1000,
    temperature: float = 0.3,
):
    """Stream response from Databricks Foundation Model API."""
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    async for chunk in _stream_from_fmapi(messages, model, max_tokens, temperature):
        yield chunk


async def stream_llm_chat(
    messages: list,
    model: Optional[str] = None,
    max_tokens: int = 1000,
    temperature: float = 0.3,
):
    """Stream response from Databricks FMAPI with a full message list (multi-turn)."""
    async for chunk in _stream_from_fmapi(messages, model, max_tokens, temperature):
        yield chunk

def safe_filter(value: str, allowed_values: Optional[list[str]] = None) -> str:
    if allowed_values and value not in allowed_values:
        raise ValueError(f"Invalid filter value: {value}")
    if not VALID_FILTER_PATTERN.match(value):
        raise ValueError(f"Invalid characters in filter: {value}")
    return value.replace("'", "''")
