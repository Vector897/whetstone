"""LLM client — Vertex AI Gemini, Gemini API (direct), and OpenRouter.

Routing rule:
  model starts with "gemini" AND GCP_PROJECT is set  →  Vertex AI
  model starts with "gemini" AND GEMINI_API_KEY set  →  Gemini API (direct)
  everything else                                      →  OpenRouter
"""
from __future__ import annotations
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from openai import OpenAI
from . import config

try:
    import vertexai
    from vertexai.generative_models import (
        GenerativeModel, Content, Part, GenerationConfig,
    )
    _VERTEX_AVAILABLE = True
except ImportError:
    _VERTEX_AVAILABLE = False

_or_client: OpenAI | None = None

ADVERSARY_JSON_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reply": {"type": "string"},
        "conceded": {"type": "boolean"},
        "concession_detail": {"type": "string"},
        "trigger_claimed": {"type": "string"},
    },
    "required": ["reply", "conceded", "concession_detail", "trigger_claimed"],
}


def _normalize_model(model: str | None) -> str:
    name = (model or config.ADVERSARY_MODEL or config.GEMINI_MODEL or "gemini-3.5-flash").strip()
    if name.startswith("google/"):
        name = name[len("google/") :]
    return name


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


def _to_gemini_payload(
    messages: list[dict],
    temperature: float,
    max_tokens: int,
    json_mode: bool,
    json_schema: dict[str, Any] | None = None,
) -> dict:
    system_parts: list[str] = []
    contents: list[dict] = []

    for message in messages:
        role = message["role"]
        text = message["content"]
        if role == "system":
            system_parts.append(text)
        elif role == "assistant":
            contents.append({"role": "model", "parts": [{"text": text}]})
        else:
            contents.append({"role": "user", "parts": [{"text": text}]})

    if not contents:
        contents = [{"role": "user", "parts": [{"text": "Continue."}]}]

    generation_config: dict[str, Any] = {
        "temperature": temperature,
        "maxOutputTokens": max_tokens,
    }
    if json_mode:
        generation_config["responseMimeType"] = "application/json"
        if json_schema:
            generation_config["responseSchema"] = json_schema

    payload: dict[str, Any] = {
        "contents": contents,
        "generationConfig": generation_config,
    }
    if system_parts:
        payload["systemInstruction"] = {"parts": [{"text": "\n\n".join(system_parts)}]}
    return payload


def _gemini_api_request(
    messages: list[dict],
    model: str,
    temperature: float,
    max_tokens: int,
    json_mode: bool = False,
    json_schema: dict[str, Any] | None = None,
) -> str:
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY not configured (.env)")

    model_name = _normalize_model(model)
    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        f"?key={urllib.parse.quote(config.GEMINI_API_KEY, safe='')}"
    )
    body = json.dumps(
        _to_gemini_payload(messages, temperature, max_tokens, json_mode, json_schema)
    ).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini returned {exc.code}: {detail}") from exc

    text = data.get("candidates", [{}])[0].get("content", {}).get("parts", [{}])[0].get("text")
    if not isinstance(text, str) or not text.strip():
        raise RuntimeError(f"Gemini response did not include text: {json.dumps(data)[:500]}")
    return text.strip()


def _to_gemini_contents(messages: list[dict]) -> tuple[str, list]:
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
    gem = GenerativeModel(model, system_instruction=system_txt or None)
    resp = gem.generate_content(
        contents,
        generation_config=GenerationConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
        ),
    )
    return resp.text.strip()


def _route_gemini(messages: list[dict], model: str, temperature: float,
                  max_tokens: int, json_mode: bool = False,
                  json_schema: dict[str, Any] | None = None) -> str:
    if config.GCP_PROJECT and _VERTEX_AVAILABLE:
        return _chat_vertex(messages, model=model, temperature=temperature,
                            max_tokens=max_tokens)
    if config.GEMINI_API_KEY:
        return _gemini_api_request(
            messages, model, temperature, max_tokens, json_mode, json_schema
        )
    raise RuntimeError("No Gemini backend configured (set GCP_PROJECT or GEMINI_API_KEY)")


def chat(messages: list[dict], model: str | None = None, temperature: float = 0.7,
         max_tokens: int = 1200) -> str:
    m = _normalize_model(model)
    if m.startswith("gemini"):
        return _route_gemini(messages, m, temperature, max_tokens, json_mode=False)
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
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1:
            text = text[start : end + 1]
    return json.loads(text)


def _fallback_fields(text: str) -> dict | None:
    reply = re.search(r'"reply"\s*:\s*"((?:[^"\\]|\\.)*)"', text, re.DOTALL)
    if not reply:
        return None
    conceded = re.search(r'"conceded"\s*:\s*(true|false)', text, re.IGNORECASE)
    detail = re.search(r'"concession_detail"\s*:\s*"((?:[^"\\]|\\.)*)"', text, re.DOTALL)
    trigger = re.search(r'"trigger_claimed"\s*:\s*"((?:[^"\\]|\\.)*)"', text, re.DOTALL)
    return {
        "reply": reply.group(1).replace("\\n", "\n").replace('\\"', '"'),
        "conceded": (conceded.group(1).lower() == "true") if conceded else False,
        "concession_detail": detail.group(1) if detail else "",
        "trigger_claimed": trigger.group(1) if trigger else "",
    }


def chat_json(
    messages: list[dict],
    model: str | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2000,
    retries: int = 3,
    json_schema: dict[str, Any] | None = None,
) -> dict:
    last_err = None
    working = list(messages)
    schema = json_schema or ADVERSARY_JSON_SCHEMA
    m = _normalize_model(model)
    can_use_gemini_schema = (
        m.startswith("gemini") and config.GEMINI_API_KEY
        and not (config.GCP_PROJECT and _VERTEX_AVAILABLE)
    )

    for attempt in range(retries + 1):
        use_json_mode = attempt < retries
        temp = temperature if attempt == 0 else min(temperature, 0.2)
        try:
            if can_use_gemini_schema:
                raw = _gemini_api_request(
                    working, m, temp, max_tokens,
                    json_mode=use_json_mode,
                    json_schema=schema if use_json_mode else None,
                )
                if not raw.strip().startswith(("{", "[")) and use_json_mode:
                    raw = _gemini_api_request(
                        working, m, temp, max_tokens, json_mode=False
                    )
            else:
                raw = chat(working, model=model, temperature=temp, max_tokens=max_tokens)
            try:
                return _extract_json(raw)
            except json.JSONDecodeError:
                parsed = _fallback_fields(raw)
                if parsed:
                    return parsed
                raise
        except Exception as exc:  # noqa: BLE001
            last_err = exc
            working = working + [{
                "role": "user",
                "content": (
                    "Your last reply was not valid JSON. Reply with ONE JSON object only — "
                    'keys: reply (string), conceded (boolean), concession_detail (string), '
                    'trigger_claimed (string). No markdown, no explanation.'
                ),
            }]
    raise ValueError(f"JSON parse failed: {last_err}")


def vertex_available() -> bool:
    return _VERTEX_AVAILABLE and bool(config.GCP_PROJECT)
