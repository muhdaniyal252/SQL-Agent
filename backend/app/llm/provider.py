"""LLM provider abstraction built on LiteLLM.

Exposes a single `generate()` that works across Gemini, OpenAI (GPT), and
Anthropic (Claude). Returns a parsed dict: {sql, explanation, visualization}.
"""
from __future__ import annotations

import json
import logging
import re

import litellm

from app.core.config import settings

logger = logging.getLogger(__name__)

# Map a friendly provider name + model to a LiteLLM model string.
_PROVIDER_PREFIX = {
    "gemini": "gemini/",
    "openai": "",          # LiteLLM accepts raw OpenAI model names (e.g. gpt-4o)
    "anthropic": "anthropic/",
}


def _litellm_model(provider: str, model: str) -> str:
    prefix = _PROVIDER_PREFIX.get(provider.lower(), "")
    if model.startswith(prefix) or "/" in model:
        return model
    return f"{prefix}{model}"


def _api_key_for(provider: str) -> str | None:
    return {
        "gemini": settings.gemini_api_key,
        "openai": settings.openai_api_key,
        "anthropic": settings.anthropic_api_key,
    }.get(provider.lower())


def _extract_json(text: str) -> dict:
    """Best-effort extraction of a JSON object from the model response."""
    text = text.strip()
    # Strip markdown code fences if present.
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    else:
        # Grab the first balanced-looking {...} block.
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1 and end > start:
            text = text[start : end + 1]
    return json.loads(text)


def generate(provider: str, model: str, messages: list[dict]) -> dict:
    """Call the LLM and return a normalized result dict.

    Raises RuntimeError on hard failures (missing key, API error).
    """
    api_key = _api_key_for(provider)
    model_str = _litellm_model(provider, model)

    kwargs: dict = {
        "model": model_str,
        "messages": messages,
        "temperature": 0.0,
    }
    if api_key:
        kwargs["api_key"] = api_key

    # Request JSON output where the provider supports it.
    try:
        kwargs_with_format = {**kwargs, "response_format": {"type": "json_object"}}
        response = litellm.completion(**kwargs_with_format)
    except Exception as exc:  # noqa: BLE001 -- some providers reject response_format
        logger.info("Retrying without response_format: %s", exc)
        response = litellm.completion(**kwargs)

    content = response["choices"][0]["message"]["content"]

    try:
        parsed = _extract_json(content)
    except Exception as exc:  # noqa: BLE001
        raise RuntimeError(f"LLM did not return valid JSON: {exc}\nRaw: {content[:500]}") from exc

    sql = (parsed.get("sql") or "").strip()
    if not sql:
        raise RuntimeError("LLM response did not contain a SQL query.")

    # `chart` is a Plotly spec ({traces, layout}) or null. Data fields inside
    # traces reference result column names; the frontend binds the real arrays.
    chart = parsed.get("chart")
    if not isinstance(chart, dict) or not chart.get("traces"):
        chart = None

    return {
        "sql": sql,
        "explanation": parsed.get("explanation", ""),
        "chart": chart,
    }
