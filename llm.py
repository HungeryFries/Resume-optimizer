"""Provider-agnostic LLM client for structured JSON responses."""

from __future__ import annotations

import json
import os
import re
import time
from functools import lru_cache
from typing import Any

from dotenv import load_dotenv

load_dotenv()

_DIR = os.path.dirname(__file__)
PROMPTS_DIR = os.path.join(_DIR, "prompts")

# Fallback chain when primary Gemini model is overloaded / unavailable
_GEMINI_FALLBACKS = [
    "gemini-flash-lite-latest",
    "gemini-3.1-flash-lite",
    "gemini-flash-latest",
]

_GEMINI_CLIENT = None


@lru_cache(maxsize=32)
def load_prompt(name: str) -> str:
    path = os.path.join(PROMPTS_DIR, name)
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def _extract_json(text: str) -> dict[str, Any]:
    """Parse JSON from LLM response, handling fenced code blocks."""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence:
        text = fence.group(1).strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            return json.loads(text[start : end + 1])
        raise


def _provider() -> str:
    return os.getenv("LLM_PROVIDER", "gemini").lower()


def _get_gemini_client():
    global _GEMINI_CLIENT
    if _GEMINI_CLIENT is None:
        from google import genai
        api_key = os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        _GEMINI_CLIENT = genai.Client(api_key=api_key)
    return _GEMINI_CLIENT


def chat(prompt: str, system: str = "", *, fast: bool = False, model: str | None = None) -> str:
    """Send a prompt to the configured LLM provider and return raw text."""
    provider = _provider()
    if provider == "anthropic":
        return _chat_anthropic(prompt, system)
    if provider == "gemini":
        return _chat_gemini(prompt, system, model=model, fast=fast)
    if provider == "ollama":
        return _chat_ollama(prompt, system)
    return _chat_openai(prompt, system)


def chat_json(
    prompt: str,
    system: str = "",
    *,
    fast: bool = False,
    model: str | None = None,
) -> dict[str, Any]:
    """Send a prompt and parse a JSON object from the response."""
    raw = chat(prompt, system, fast=fast, model=model)
    return _extract_json(raw)


def _is_retryable(exc: Exception) -> bool:
    text = str(exc).lower()
    code = getattr(exc, "code", None) or getattr(exc, "status_code", None)
    if code in (429, 500, 503, 504):
        return True
    return any(
        token in text
        for token in ("503", "429", "unavailable", "high demand", "resource_exhausted", "overloaded")
    )


def _gemini_models(override: str | None = None, fast: bool = False) -> list[str]:
    if override:
        return [override]
    if fast:
        primary = os.getenv("INGEST_GEMINI_MODEL", "gemini-flash-lite-latest")
    else:
        primary = os.getenv("GEMINI_MODEL", "gemini-flash-latest")
    models = [primary]
    for m in _GEMINI_FALLBACKS:
        if m not in models:
            models.append(m)
    extra = os.getenv("GEMINI_FALLBACK_MODELS", "")
    for m in extra.split(","):
        m = m.strip()
        if m and m not in models:
            models.append(m)
    return models


def _chat_gemini(
    prompt: str,
    system: str,
    *,
    model: str | None = None,
    fast: bool = False,
) -> str:
    from google.genai import types

    client = _get_gemini_client()
    config_kwargs: dict[str, Any] = {"temperature": 0.2}
    if system:
        config_kwargs["system_instruction"] = system
    config = types.GenerateContentConfig(**config_kwargs)

    models = _gemini_models(model, fast=fast)
    max_attempts = int(os.getenv("GEMINI_MAX_RETRIES", "2" if fast else "3"))
    last_error: Exception | None = None

    for gemini_model in models:
        for attempt in range(max_attempts):
            try:
                response = client.models.generate_content(
                    model=gemini_model,
                    contents=prompt,
                    config=config,
                )
                if gemini_model != models[0]:
                    print(f"  (used fallback model: {gemini_model})")
                return response.text or ""
            except Exception as exc:
                last_error = exc
                if not _is_retryable(exc):
                    raise
                wait = min(2 ** attempt, 8 if fast else 20)
                print(
                    f"  Gemini busy ({gemini_model}, attempt {attempt + 1}/{max_attempts}): "
                    f"retrying in {wait}s..."
                )
                time.sleep(wait)
        if not fast:
            print(f"  Switching Gemini model after failures: {gemini_model}")

    assert last_error is not None
    raise last_error


def _chat_ollama(prompt: str, system: str) -> str:
    from openai import OpenAI

    client = OpenAI(
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
        api_key="ollama",
    )
    model = os.getenv("OLLAMA_MODEL", "llama3.2")
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.2,
    )
    return response.choices[0].message.content or ""


def _chat_openai(prompt: str, system: str) -> str:
    from openai import OpenAI

    client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    model = os.getenv("OPENAI_MODEL", "gpt-4o")
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": prompt})
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=0.2,
    )
    return response.choices[0].message.content or ""


def _chat_anthropic(prompt: str, system: str) -> str:
    from anthropic import Anthropic

    client = Anthropic(api_key=os.getenv("ANTHROPIC_API_KEY"))
    model = os.getenv("ANTHROPIC_MODEL", "claude-sonnet-4-20250514")
    kwargs: dict[str, Any] = {
        "model": model,
        "max_tokens": 4096,
        "temperature": 0.2,
        "messages": [{"role": "user", "content": prompt}],
    }
    if system:
        kwargs["system"] = system
    response = client.messages.create(**kwargs)
    return response.content[0].text
