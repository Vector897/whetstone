"""LLM client — OpenRouter (primary) + Vertex AI Gemini (GCP integration).

Routing rule:
  model starts with "gemini" AND GCP_PROJECT is set  →  Vertex AI
  everything else                                      →  OpenRouter
"""
from __future__ import annotations
import json
import re
from typing import Any
from openai import OpenAI
from . import config

# ── Optional Vertex AI import ─────────────────────────────────────────────────

try:
    import vertexai
    from vertexai.generative_models import (
        GenerativeModel, Content, Part, GenerationConfig,
    )
    _VERTEX_AVAILABLE = True
except ImportError:
    _VERTEX_AVAILABLE = False

# ── OpenRouter client ─────────────────────────────────────────────────────────

_or_client: OpenAI | None = None


def _openrouter() -> OpenAI:
    global _or_client
    if _or_client is None:
        if not config.OPENROUTER_API_KEY:
            raise RuntimeError("OPENROUTER_API_KEY not configured (.env)")
        _or_client = OpenAI(
            api_key=config.OPENROUTER_API_KEY,
            base_url=config.OPENROUTER_BASE_URL,
            default_headers={
                "HTTP-Referer": "https://github.com/Vector897/whetstone",
                "X-Title": "Whetstone",
            },
        )
    return _or_client


# ── Vertex AI Gemini ──────────────────────────────────────────────────────────

def _to_gemini_contents(messages: list[dict]) -> tuple[str, list]:
    """Split system instruction from user/model turns."""
    system_parts: list[str] = []
    contents = []
    for m in messages:
        role = m.get("role", "")
        text = m.get("content", "")
        if role == "system":
            system_parts.append(text)
        elif role == "user":
            contents.append(Content(role="user", parts=[Part.from_text(text)]))
        elif role in ("assistant", "model"):
            contents.append(Content(role="model", parts=[Part.from_text(text)]))
    return "\n\n".join(system_parts), contents


def _chat_vertex(messages: list[dict], model: str, temperature: float = 0.7,
                 max_tokens: int = 1200) -> str:
    if not _VERTEX_AVAILABLE:
        raise RuntimeError(
            "google-cloud-aiplatform not installed — "
            "pip install google-cloud-aiplatform>=1.60"
        )
    vertexai.init(project=config.GCP_PROJECT, location=config.VERTEX_LOCATION)
    system_txt, contents = _to_gemini_contents(messages)
    gem = GenerativeModel(
        model,
        system_instruction=system_txt or None,
    )
    resp = gem.generate_content(
        contents,
        generation_config=GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        ),
    )
    return resp.text.strip()


# ── Unified interface ─────────────────────────────────────────────────────────

def chat(messages: list[dict], model: str | None = None, temperature: float = 0.7,
         max_tokens: int = 1200) -> str:
    """Route to Vertex AI Gemini when model starts with 'gemini' and GCP is configured."""
    m = model or config.ADVERSARY_MODEL
    if m.startswith("gemini") and config.GCP_PROJECT:
        return _chat_vertex(messages, model=m, temperature=temperature,
                            max_tokens=max_tokens)
    resp = _openrouter().chat.completions.create(
        model=m, messages=messages, temperature=temperature, max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def _extract_json(text: str) -> Any:
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    if not text.startswith("{") and not text.startswith("["):
        s, e = text.find("{"), text.rfind("}")
        if s != -1 and e != -1:
            text = text[s:e + 1]
    return json.loads(text)


def chat_json(messages: list[dict], model: str | None = None,
              temperature: float = 0.3, max_tokens: int = 2000,
              retries: int = 1) -> dict:
    """Call chat() and parse result as JSON dict, retrying on parse failure."""
    last_err = None
    for _ in range(retries + 1):
        raw = chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)
        try:
            return _extract_json(raw)
        except Exception as e:  # noqa: BLE001
            last_err = e
            messages = messages + [{
                "role": "user",
                "content": "Previous response was not valid JSON. "
                           "Reply with a single valid JSON object only, no explanation.",
            }]
    raise ValueError(f"JSON parse failed after retries: {last_err}")


def vertex_available() -> bool:
    """True if Vertex AI is installed and GCP_PROJECT is configured."""
    return _VERTEX_AVAILABLE and bool(config.GCP_PROJECT)
