"""Desensitization engine.
Primary: Microsoft Presidio (if available) for high-recall NLP-based PII detection.
Fallback: regex patterns (always available, no model needed).
Returns spans for HITL review by senior lawyer.
"""
from __future__ import annotations
import re

# Presidio entity → display placeholder (matches regex fallback style)
_LABEL_MAP = {
    "EMAIL_ADDRESS": "EMAIL",
    "PHONE_NUMBER": "PHONE",
    "IBAN_CODE": "ACCOUNT",
    "CREDIT_CARD": "CARD",
    "IP_ADDRESS": "IP",
    "DATE_TIME": "DATE",
    "US_SSN": "SSN",
    "UK_NHS": "NHS",
    "PERSON": "NAME",
    "LOCATION": "ADDRESS",
    "ORGANIZATION": "PARTY",
}

# ── Presidio ─────────────────────────────────────────────────────────────────

def _presidio_redact(text: str) -> dict | None:
    try:
        from presidio_analyzer import AnalyzerEngine  # type: ignore

        analyzer = AnalyzerEngine()

        entities = [
            "PERSON", "EMAIL_ADDRESS", "PHONE_NUMBER", "CREDIT_CARD",
            "IBAN_CODE", "IP_ADDRESS", "LOCATION", "ORGANIZATION",
            "DATE_TIME", "US_SSN", "UK_NHS",
        ]
        results = analyzer.analyze(text=text, entities=entities, language="en")

        spans = []
        for r in sorted(results, key=lambda x: x.start):
            label = r.entity_type
            placeholder = f"[{_LABEL_MAP.get(label, label)}]"
            spans.append({
                "label":       label,
                "original":    text[r.start:r.end],
                "placeholder": placeholder,
                "start":       r.start,
                "end":         r.end,
                "score":       round(r.score, 2),
                "approved":    True,
                "engine":      "presidio",
            })
        redacted = text
        for s in sorted(spans, key=lambda x: -x["start"]):
            redacted = redacted[: s["start"]] + s["placeholder"] + redacted[s["end"] :]
        return {
            "redacted": redacted, "spans": spans,
            "count": len(spans), "needs_review": len(spans) > 0,
            "engine": "presidio",
        }
    except ImportError:
        return None


# ── Regex fallback ────────────────────────────────────────────────────────────

_PATTERNS = [
    ("EMAIL",   re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),    "[EMAIL]"),
    ("PHONE",   re.compile(r"(?<!\d)(?:\+?\d{1,3}[\s-]?)?(?:\(?\d{2,4}\)?[\s-]?)?\d{3,4}[\s-]?\d{4}(?!\d)"), "[PHONE]"),
    ("IBAN",    re.compile(r"\b[A-Z]{2}\d{2}[A-Z0-9]{10,30}\b"),                   "[ACCOUNT]"),
    ("SSN",     re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),                              "[SSN]"),
    ("MONEY",   re.compile(r"[£$€]\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:million|m|bn|billion))?", re.I), "[AMOUNT]"),
    ("DATE",    re.compile(r"\b\d{1,2}[/-]\d{1,2}[/-]\d{2,4}\b"),                 "[DATE]"),
    ("ORG",     re.compile(r"\b([A-Z][A-Za-z&.]+(?:\s+[A-Z][A-Za-z&.]+)*)\s+(?:Ltd|Limited|LLC|Inc|Corp|PLC|GmbH|LLP|Co)\b"), "[PARTY]"),
    ("IP",      re.compile(r"\b\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),            "[IP]"),
]


def _regex_redact(text: str) -> dict:
    matches = []
    for label, pat, ph in _PATTERNS:
        for m in pat.finditer(text):
            matches.append((m.start(), m.end(), label, m.group(0), ph))
    matches.sort(key=lambda x: (x[0], -(x[1] - x[0])))
    chosen, last_end = [], -1
    for s, e, label, orig, ph in matches:
        if s >= last_end:
            chosen.append((s, e, label, orig, ph))
            last_end = e
    redacted = text
    for s, e, label, orig, ph in sorted(chosen, key=lambda x: -x[0]):
        redacted = redacted[:s] + ph + redacted[e:]
    spans = [
        {"label": lb, "original": orig, "placeholder": ph,
         "start": s, "end": e, "score": 0.85, "approved": True, "engine": "regex"}
        for s, e, lb, orig, ph in chosen
    ]
    return {"redacted": redacted, "spans": spans, "count": len(spans),
            "needs_review": len(spans) > 0, "engine": "regex"}


# ── Public interface ──────────────────────────────────────────────────────────

def desensitize(text: str) -> dict:
    """Try Presidio first; fall back to regex."""
    result = _presidio_redact(text)
    return result if result is not None else _regex_redact(text)
