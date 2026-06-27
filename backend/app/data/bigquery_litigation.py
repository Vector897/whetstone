"""BigQuery litigation corpus — SCOTUS oral arguments + UK judgments for adversary grounding."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any

from .. import config

try:
    from google.cloud import bigquery as bq
    from google.oauth2 import service_account
    _GCP_LIBS = True
except ImportError:
    bq = None  # type: ignore
    service_account = None  # type: ignore
    _GCP_LIBS = False

_SESSION_CACHE: dict[str, dict[str, Any]] = {}

_US_FALLBACK: dict[str, Any] = {
    "mode": "us",
    "case_id": "2019_18-877",
    "case_title": "Allen v. Cooper (sovereign immunity / damages)",
    "source": "fallback",
    "justice_questions": [
        "Where in the statute do you find authority for that proposition?",
        "Your theory would extend liability further than any prior case — what limits it?",
    ],
    "opening_exchanges": [],
}

_UK_FALLBACK: dict[str, Any] = {
    "mode": "uk",
    "case_id": "uk-fallback-contract",
    "case_title": "Contract breach — materiality and termination (illustrative)",
    "citation": "[Illustrative English law principles]",
    "source": "fallback",
    "court": "England & Wales",
    "challenge_lines": [
        "The question is whether the breach went to the root of the contract so as to entitle termination.",
        "Was the terminating party itself in breach, or had it waived the right to rely on the breach?",
        "Damages must be assessed on ordinary contractual principles — what loss flows from the breach?",
    ],
    "judgment_excerpt": (
        "Whether a breach is repudiatory depends on the breach's effect on the commercial purpose of "
        "the contract. The court asks whether the innocent party has been deprived of substantially "
        "the whole benefit it intended to obtain."
    ),
}


def _is_uk_scenario(scenario: dict) -> bool:
    bq_cfg = scenario.get("bigquery") or {}
    if bq_cfg.get("corpus") == "uk":
        return True
    j = (scenario.get("jurisdiction") or "").lower()
    return any(k in j for k in ("uk", "england", "wales", "english law"))


def _table(name: str) -> str:
    project = config.GCP_PROJECT_ID or os.getenv("GOOGLE_CLOUD_PROJECT", "")
    return f"`{project}.{config.BQ_DATASET}.{name}`"


@lru_cache(maxsize=1)
def _client() -> bq.Client:
    project = config.GCP_PROJECT_ID or os.getenv("GOOGLE_CLOUD_PROJECT", "")
    creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    if creds_path and Path(creds_path).exists():
        creds = service_account.Credentials.from_service_account_file(creds_path)
        return bq.Client(project=project, credentials=creds, location=config.BQ_LOCATION)
    return bq.Client(project=project, location=config.BQ_LOCATION)


def _query(sql: str, params: list[bq.ScalarQueryParameter] | None = None) -> list[dict]:
    job_config = bq.QueryJobConfig(query_parameters=params or [], use_query_cache=True)
    return [dict(row) for row in _client().query(sql, job_config=job_config).result()]


def _keyword_pattern(scenario: dict) -> str:
    bq_cfg = scenario.get("bigquery") or {}
    default = ["contract", "breach", "termination", "damages"] if _is_uk_scenario(scenario) else ["liability", "damages"]
    keywords = bq_cfg.get("keywords") or default
    return "|".join(re.escape(k.lower()) for k in keywords[:8])


def _uk_challenge_lines(text: str) -> list[str]:
    sentences = re.split(r"(?<=[.!?])\s+", text or "")
    keys = ("breach", "contract", "terminat", "damages", "obligation", "party", "repudiator", "material")
    lines: list[str] = []
    for s in sentences:
        clean = re.sub(r"\s+", " ", s).strip()
        if len(clean) < 45 or len(clean) > 320:
            continue
        low = clean.lower()
        if any(k in low for k in keys):
            lines.append(clean)
        if len(lines) >= 8:
            break
    return lines


def _pick_uk_judgment(scenario: dict) -> dict | None:
    legal_t = _table("legal_texts")
    rows = _query(
        f"""
        SELECT doc_id, case_id, title, celex_or_citation, text, source_url, court,
               LENGTH(text) AS text_len
        FROM {legal_t}
        WHERE jurisdiction = 'UK'
          AND doc_type = 'judgment'
          AND LENGTH(text) > 800
          AND REGEXP_CONTAINS(LOWER(text), @pattern)
          AND REGEXP_CONTAINS(LOWER(text), r'contract|breach|termination|repudiator')
        ORDER BY
          CASE
            WHEN REGEXP_CONTAINS(LOWER(court), r'chancery|commercial|business|property|kings bench|administrative|civil division|court of appeal') THEN 0
            ELSE 1
          END,
          text_len DESC
        LIMIT 1
        """,
        [bq.ScalarQueryParameter("pattern", "STRING", _keyword_pattern(scenario))],
    )
    return rows[0] if rows else None


def _pick_us_case(scenario: dict) -> dict | None:
    hint = (scenario.get("bigquery") or {}).get("case_id_hint")
    cases_t = _table("cases")
    utt_t = _table("utterances")

    if hint:
        rows = _query(
            f"SELECT case_id, title FROM {cases_t} WHERE case_id = @case_id LIMIT 1",
            [bq.ScalarQueryParameter("case_id", "STRING", hint)],
        )
        if rows:
            return rows[0]

    rows = _query(
        f"""
        SELECT u.case_id, c.title, COUNT(*) AS hits
        FROM {utt_t} u
        LEFT JOIN {cases_t} c ON c.case_id = u.case_id
        WHERE REGEXP_CONTAINS(LOWER(u.text), @pattern)
        GROUP BY u.case_id, c.title
        ORDER BY hits DESC
        LIMIT 1
        """,
        [bq.ScalarQueryParameter("pattern", "STRING", _keyword_pattern(scenario))],
    )
    return rows[0] if rows else None


def _us_excerpts(case_id: str) -> tuple[list[dict], list[str]]:
    utt_t = _table("utterances")
    cid = bq.ScalarQueryParameter("case_id", "STRING", case_id)

    opening = _query(
        f"""
        SELECT turn_index, speaker_role, side, text
        FROM {utt_t}
        WHERE case_id = @case_id
        ORDER BY turn_index
        LIMIT 24
        """,
        [cid],
    )
    questions = _query(
        f"""
        SELECT text
        FROM {utt_t}
        WHERE case_id = @case_id AND speaker_role = 'justice'
          AND LENGTH(text) > 40
        ORDER BY turn_index
        LIMIT 10
        """,
        [cid],
    )
    exchanges = [
        {
            "turn": r.get("turn_index"),
            "role": r.get("speaker_role"),
            "side": r.get("side"),
            "text": (r.get("text") or "").strip()[:500],
        }
        for r in opening
        if r.get("text")
    ]
    q_texts = [r["text"].strip() for r in questions if r.get("text")]
    return exchanges, q_texts


def _fetch_uk_context(scenario: dict) -> dict[str, Any]:
    picked = _pick_uk_judgment(scenario)
    if not picked:
        return {**_UK_FALLBACK, "available": False, "error": "No matching UK judgment in BigQuery"}

    text = (picked.get("text") or "").strip()
    return {
        "mode": "uk",
        "available": True,
        "case_id": picked.get("case_id") or picked.get("doc_id"),
        "doc_id": picked.get("doc_id"),
        "case_title": picked.get("title") or "UK judgment",
        "citation": picked.get("celex_or_citation"),
        "court": picked.get("court"),
        "source_url": picked.get("source_url"),
        "source": f"BigQuery {config.BQ_DATASET} · UK judgments",
        "judgment_excerpt": text[:2500],
        "challenge_lines": _uk_challenge_lines(text),
    }


def _fetch_us_context(scenario: dict) -> dict[str, Any]:
    picked = _pick_us_case(scenario)
    if not picked:
        return {**_US_FALLBACK, "available": False, "error": "No matching SCOTUS case in BigQuery"}

    case_id = picked["case_id"]
    exchanges, questions = _us_excerpts(case_id)
    return {
        "mode": "us",
        "available": True,
        "case_id": case_id,
        "case_title": picked.get("title") or case_id.replace("_", " "),
        "source": f"BigQuery {config.BQ_DATASET} · SCOTUS oral arguments",
        "opening_exchanges": exchanges[:12],
        "justice_questions": questions[:8],
        "bq_hits": picked.get("hits"),
    }


def get_litigation_context(scenario: dict, session_id: str | None = None) -> dict[str, Any]:
    cache_key = f"{session_id}:{scenario.get('id')}" if session_id else None
    if cache_key and cache_key in _SESSION_CACHE:
        return _SESSION_CACHE[cache_key]

    if not (config.GCP_PROJECT_ID or os.getenv("GOOGLE_CLOUD_PROJECT")):
        base = _UK_FALLBACK if _is_uk_scenario(scenario) else _US_FALLBACK
        ctx = {**base, "available": False, "error": "GCP_PROJECT_ID not configured"}
    else:
        try:
            ctx = _fetch_uk_context(scenario) if _is_uk_scenario(scenario) else _fetch_us_context(scenario)
        except Exception as exc:  # noqa: BLE001
            base = _UK_FALLBACK if _is_uk_scenario(scenario) else _US_FALLBACK
            ctx = {**base, "available": False, "error": str(exc)}

    if cache_key:
        _SESSION_CACHE[cache_key] = ctx
    return ctx


def format_for_prompt(ctx: dict[str, Any]) -> str:
    if ctx.get("mode") == "uk":
        lines = [
            f"REFERENCE — UK judgment excerpt ({ctx.get('citation') or ctx.get('case_id', '')}):",
            f"Title: {ctx.get('case_title', '')}",
            f"Court: {ctx.get('court', 'England & Wales')}",
            "",
            "Use this for English-law reasoning tone — do NOT treat as binding on TechStart v DataCraft:",
            (ctx.get("judgment_excerpt") or "")[:1200],
            "",
            "Challenge lines mirroring English contract-judgment analysis (adapt, do not quote verbatim every turn):",
        ]
        for line in ctx.get("challenge_lines") or []:
            lines.append(f'  • "{line[:280]}"')
    else:
        lines = [
            f"REFERENCE CASE (SCOTUS oral argument — {ctx.get('case_id', 'unknown')}):",
            f"Title: {ctx.get('case_title', '')}",
            "",
            "Sample justice challenging lines (mirror this Socratic pressure style):",
        ]
        for q in ctx.get("justice_questions") or []:
            lines.append(f'  • Justice: "{q[:280]}"')
        lines.append("")
        lines.append("Opening exchange rhythm:")
        for ex in (ctx.get("opening_exchanges") or [])[:6]:
            side = f" ({ex['side']})" if ex.get("side") else ""
            lines.append(f"  [{ex.get('turn')}] {ex.get('role')}{side}: {(ex.get('text') or '')[:200]}")

    if not ctx.get("available"):
        lines.append(f"\n(BigQuery fallback: {ctx.get('error', 'unavailable')})")
    return "\n".join(lines)
