"""Fetch EU legal texts (Cellar seed + SPARQL when available)."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone

import httpx

from .config import CELLAR_SPARQL, EU_DOC_LIMIT, EU_SEED_DOCS, STAGING_DIR
def _fetch_cellar_titles(celex_ids: list[str]) -> dict[str, str]:
    """Best-effort live SPARQL title lookup."""
    titles: dict[str, str] = {}
    for celex in celex_ids:
        query = f"""PREFIX cdm:<http://publications.europa.eu/ontology/cdm#>
SELECT ?title WHERE {{
  ?work cdm:resource_legal_id_celex "{celex}" .
  ?work cdm:expression_title ?title .
  FILTER(LANG(?title)="en")
}} LIMIT 1"""
        try:
            r = httpx.get(
                CELLAR_SPARQL,
                params={"query": query, "format": "application/sparql-results+json"},
                timeout=20,
            )
            bindings = r.json().get("results", {}).get("bindings", [])
            if bindings:
                titles[celex] = bindings[0]["title"]["value"]
        except Exception:  # noqa: BLE001
            pass
    return titles


def extract_eu() -> list[dict]:
    loaded_at = datetime.now(timezone.utc).isoformat()
    celex_ids = list({d["celex_or_citation"] for d in EU_SEED_DOCS})
    live_titles = _fetch_cellar_titles(celex_ids[:EU_DOC_LIMIT])

    docs: list[dict] = []
    for seed in EU_SEED_DOCS[:EU_DOC_LIMIT]:
        celex = seed["celex_or_citation"]
        title = live_titles.get(celex, seed["title"])
        docs.append({
            "doc_id": seed["doc_id"],
            "case_id": None,
            "jurisdiction": "EU",
            "doc_type": seed["doc_type"],
            "celex_or_citation": celex,
            "title": title,
            "text": seed["text"],
            "language": seed["language"],
            "court": None,
            "published_date": None,
            "source_url": f"https://eur-lex.europa.eu/legal-content/EN/TXT/?uri=CELEX:{celex}",
            "source": seed["source"],
            "loaded_at": loaded_at,
        })

    # Sample CJEU-style judgments via EUR-Lex search (HTML fallback).
    try:
        r = httpx.get(
            "https://eur-lex.europa.eu/search.html",
            params={
                "scope": "EURLEX",
                "type": "advanced",
                "DTS_SUBDOM": "EU_CASE_LAW",
                "lang": "en",
                "sortOne": "DD",
                "sortOneOrder": "desc",
            },
            timeout=25,
            follow_redirects=True,
        )
        # Parse result links when search page responds.
        for m in re.finditer(r'href="(/legal-content/EN/TXT/\?uri=CELEX:(6\d+))"', r.text):
            if len(docs) >= EU_DOC_LIMIT:
                break
            path, celex = m.group(1), m.group(2)
            if any(d["celex_or_citation"] == celex for d in docs):
                continue
            docs.append({
                "doc_id": f"eu-judgment-{celex}",
                "case_id": None,
                "jurisdiction": "EU",
                "doc_type": "judgment",
                "celex_or_citation": celex,
                "title": f"CJEU / EU case law {celex}",
                "text": "(Full text — fetch via EUR-Lex or Cellar REST in production pipeline)",
                "language": "en",
                "court": "Court of Justice of the EU",
                "published_date": None,
                "source_url": f"https://eur-lex.europa.eu{path}",
                "source": "EUR-Lex search",
                "loaded_at": loaded_at,
            })
    except Exception as exc:  # noqa: BLE001
        print(f"  EUR-Lex search skipped: {exc}")

    return docs


def write_staging(docs: list[dict], staging_dir=None) -> None:
    staging_dir = staging_dir or STAGING_DIR
    staging_dir.mkdir(parents=True, exist_ok=True)
    path = staging_dir / "eu_legal_texts.jsonl"
    path.write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in docs),
        encoding="utf-8",
    )
    print(f"  EU: {len(docs)} documents → {path}")
