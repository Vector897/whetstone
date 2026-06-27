"""Gemini text-to-speech — returns WAV bytes."""
from __future__ import annotations

import base64
import io
import json
import re
import urllib.error
import urllib.parse
import urllib.request
import wave

from . import config

# Strip markdown / bracket tags before speaking
_CLEAN = re.compile(r"\[.*?\]|\*\*|__|`|#{1,6}\s")


def _clean_for_speech(text: str) -> str:
    t = _CLEAN.sub("", text or "")
    return " ".join(t.split()).strip()


def _pcm_to_wav(pcm: bytes, rate: int = 24000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(rate)
        wf.writeframes(pcm)
    return buf.getvalue()


def _voice_for(role: str) -> str:
    if role == "user":
        return config.TTS_VOICE_USER
    return config.TTS_VOICE_ADV


def _truncate_for_tts(text: str, max_chars: int = 420) -> str:
    if len(text) <= max_chars:
        return text
    cut = text[:max_chars]
    for sep in (". ", "! ", "? ", "; "):
        i = cut.rfind(sep)
        if i > 100:
            return cut[: i + 1]
    return cut.rstrip() + "…"


def synthesize(text: str, role: str = "adv") -> tuple[bytes, str]:
    """Return (wav_bytes, mime_type). Raises RuntimeError on failure."""
    if not config.GEMINI_API_KEY:
        raise RuntimeError("GEMINI_API_KEY not configured")

    clean = _clean_for_speech(text)
    if not clean:
        raise RuntimeError("Nothing to speak")

    voice = _voice_for(role)
    model = config.TTS_MODEL
    prompt = _truncate_for_tts(clean)

    url = (
        f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        f"?key={urllib.parse.quote(config.GEMINI_API_KEY, safe='')}"
    )
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseModalities": ["AUDIO"],
            "speechConfig": {
                "voiceConfig": {
                    "prebuiltVoiceConfig": {"voiceName": voice},
                }
            },
        },
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=90) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Gemini TTS {exc.code}: {detail[:400]}") from exc

    parts = data.get("candidates", [{}])[0].get("content", {}).get("parts", [])
    raw_b64 = None
    mime = "audio/wav"
    for part in parts:
        inline = part.get("inlineData") or part.get("inline_data")
        if inline and inline.get("data"):
            raw_b64 = inline["data"]
            mime = inline.get("mimeType") or inline.get("mime_type") or mime
            break
    if not raw_b64:
        raise RuntimeError(f"Gemini TTS returned no audio: {json.dumps(data)[:300]}")

    pcm = base64.b64decode(raw_b64)
    if pcm[:4] == b"RIFF":
        return pcm, "audio/wav"
    return _pcm_to_wav(pcm), "audio/wav"
