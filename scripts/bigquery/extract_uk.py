"""Fetch UK case law from Find Case Law Atom API."""
from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from xml.etree import ElementTree

import httpx

from .config import STAGING_DIR, UK_CASE_LIMIT

ATOM = "http://www.w3.org/2005/Atom"
TNA = "https://caselaw.nationalarchives.gov.uk"
NS = {"atom": ATOM, "tna": TNA}


def _text(el: ElementTree.Element | None) -> str:
    return (el.text or "").strip() if el is not None else ""


def _parse_date(value: str | None) -> str | None:
    if not value:
        return None
    return value[:10]


def _fetch_body_xml(xml_url: str) -> str:
    try:
        r = httpx.get(xml_url, timeout=30, follow_redirects=True)
        r.raise_for_status()
        root = ElementTree.fromstring(r.content)
        parts: list[str] = []
        for node in root.iter():
            if node.text and node.text.strip():
                parts.append(node.text.strip())
            if node.tail and node.tail.strip():
                parts.append(node.tail.strip())
        text = re.sub(r"\s+", " ", " ".join(parts)).strip()
        return text[:15000] if text else ""
    except Exception:  # noqa: BLE001
        return ""


def extract_uk(limit: int | None = None) -> tuple[list[dict], list[dict]]:
    limit = limit or UK_CASE_LIMIT
    loaded_at = datetime.now(timezone.utc).isoformat()
    cases: list[dict] = []
    legal_texts: list[dict] = []

    per_page = min(limit, 50)
    pages = (limit + per_page - 1) // per_page
    fetched = 0

    for page in range(1, pages + 1):
        r = httpx.get(
            "https://caselaw.nationalarchives.gov.uk/atom.xml",
            params={"limit": per_page, "page": page},
            timeout=30,
        )
        r.raise_for_status()
        root = ElementTree.fromstring(r.content)

        for entry in root.findall("atom:entry", NS):
            if fetched >= limit:
                break

            title = _text(entry.find("atom:title", NS))
            published = _parse_date(_text(entry.find("atom:published", NS)))
            doc_id = _text(entry.find("tna:uri", NS)) or _text(entry.find("atom:id", NS))

            citation = None
            slug = None
            for ident in entry.findall("tna:identifier", NS):
                if ident.get("type") == "ukncn":
                    citation = ident.text
                if ident.get("type") == "fclid":
                    slug = ident.text

            page_url = None
            xml_url = None
            for link in entry.findall("atom:link", NS):
                href = link.get("href", "")
                if link.get("type") == "application/akn+xml":
                    xml_url = href
                elif link.get("rel") == "alternate" and "data.xml" not in href:
                    page_url = href

            court = _text(entry.find("atom:author/atom:name", NS))
            case_id = f"uk-{doc_id}" if doc_id else f"uk-{fetched}"
            body = _fetch_body_xml(xml_url) if xml_url else ""

            cases.append({
                "case_id": case_id,
                "jurisdiction": "UK",
                "court": court,
                "title": title,
                "decided_date": published,
                "outcome": None,
                "has_oral_argument": False,
                "source_url": page_url,
                "source": "Find Case Law (National Archives)",
                "loaded_at": loaded_at,
            })

            legal_texts.append({
                "doc_id": f"{case_id}-judgment",
                "case_id": case_id,
                "jurisdiction": "UK",
                "doc_type": "judgment",
                "celex_or_citation": citation,
                "title": title,
                "text": body or "(XML body unavailable — see source_url)",
                "language": "en",
                "court": court,
                "published_date": published,
                "source_url": page_url,
                "source": "Find Case Law (National Archives)",
                "loaded_at": loaded_at,
            })
            fetched += 1

        if fetched >= limit:
            break

    return cases, legal_texts


def write_staging(cases: list[dict], legal_texts: list[dict], staging_dir=None) -> None:
    staging_dir = staging_dir or STAGING_DIR
    staging_dir.mkdir(parents=True, exist_ok=True)
    (staging_dir / "uk_cases.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in cases),
        encoding="utf-8",
    )
    (staging_dir / "uk_legal_texts.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in legal_texts),
        encoding="utf-8",
    )
    print(f"  UK: {len(cases)} cases → {staging_dir}")
