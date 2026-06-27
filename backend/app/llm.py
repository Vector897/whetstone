"""Gemini LLM 封装。统一 chat / JSON 解析。"""
from __future__ import annotations
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from typing import Any
from . import config


def _normalize_model(model: str | None) -> str:
    name = (model or config.ADVERSARY_MODEL or config.GEMINI_MODEL or "gemini-3.5-flash").strip()
    if name.startswith("google/"):
        name = name[len("google/") :]
    return name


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


def _gemini_request(
    messages: list[dict],
    model: str | None,
    temperature: float,
    max_tokens: int,
    json_mode: bool = False,
    json_schema: dict[str, Any] | None = None,
) -> str:
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY 未配置（检查 .env）")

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


def chat(messages: list[dict], model: str | None = None, temperature: float = 0.7,
         max_tokens: int = 1200) -> str:
    return _gemini_request(messages, model, temperature, max_tokens, json_mode=False)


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
    """Last-resort parser when json.loads fails on a nearly-valid object."""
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
    for attempt in range(retries + 1):
        use_json_mode = attempt < retries
        temp = temperature if attempt == 0 else min(temperature, 0.2)
        try:
            raw = _gemini_request(
                working,
                model,
                temp,
                max_tokens,
                json_mode=use_json_mode,
                json_schema=schema if use_json_mode else None,
            )
            if not raw or not raw.strip().startswith(("{", "[")):
                if use_json_mode:
                    raw = _gemini_request(
                        working, model, temp, max_tokens, json_mode=False
                    )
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
