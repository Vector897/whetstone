"""OpenRouter LLM 封装。统一 chat / JSON 解析 / CoT 开关。"""
from __future__ import annotations
import json
import re
from typing import Any
from openai import OpenAI
from . import config

_client: OpenAI | None = None


def client() -> OpenAI:
    global _client
    if _client is None:
        if not config.OPENROUTER_API_KEY:
            raise RuntimeError("OPENROUTER_API_KEY 未配置（检查 .env）")
        _client = OpenAI(
            api_key=config.OPENROUTER_API_KEY,
            base_url=config.OPENROUTER_BASE_URL,
            default_headers={
                "HTTP-Referer": "https://github.com/Vector897/whetstone",
                "X-Title": "Whetstone",
            },
        )
    return _client


def chat(messages: list[dict], model: str | None = None, temperature: float = 0.7,
         max_tokens: int = 1200) -> str:
    """返回文本。model 缺省走对手模型。"""
    resp = client().chat.completions.create(
        model=model or config.ADVERSARY_MODEL,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return (resp.choices[0].message.content or "").strip()


def _extract_json(text: str) -> Any:
    """从模型输出里抠出第一个 JSON 对象（容忍 ```json 包裹与前后噪声）。"""
    text = text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\}|\[.*?\])\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    # 退化：找第一个 { 到最后一个 }
    if not text.startswith("{") and not text.startswith("["):
        s, e = text.find("{"), text.rfind("}")
        if s != -1 and e != -1:
            text = text[s:e + 1]
    return json.loads(text)


def chat_json(messages: list[dict], model: str | None = None,
              temperature: float = 0.3, max_tokens: int = 2000,
              retries: int = 1) -> dict:
    """要求模型返回 JSON，解析为 dict。失败重试。"""
    last_err = None
    for _ in range(retries + 1):
        raw = chat(messages, model=model, temperature=temperature, max_tokens=max_tokens)
        try:
            return _extract_json(raw)
        except Exception as e:  # noqa: BLE001
            last_err = e
            messages = messages + [
                {"role": "user", "content": "上一条不是合法 JSON，请只输出一个合法 JSON 对象，不要解释。"}
            ]
    raise ValueError(f"JSON 解析失败: {last_err}")
