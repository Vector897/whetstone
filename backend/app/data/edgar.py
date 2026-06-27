"""SEC EDGAR Full-Text Search API client.
Based on https://tldrfiling.com/blog/sec-edgar-full-text-search-api
Builds a local SQLite corpus of real contract clause snippets from EX-10 filings.
"""
from __future__ import annotations
import hashlib
import httpx
from .. import db

EFTS_URL = "https://efts.sec.gov/LATEST/search-index"
EDGAR_BASE = "https://www.sec.gov"
HEADERS = {"User-Agent": "Whetstone hackathon-demo@vector897.dev"}
TIMEOUT = 20

# Clause types and their EDGAR search queries
CLAUSE_QUERIES: dict[str, list[str]] = {
    "liability_cap": [
        '"limitation of liability" "aggregate liability" "months of fees"',
        '"liability cap" "in no event shall" "direct damages"',
    ],
    "force_majeure": [
        '"force majeure" "impossibility of performance" "beyond reasonable control"',
        '"force majeure event" "terminate" "notice"',
    ],
    "indemnification": [
        '"indemnify and hold harmless" "third-party claims" "intellectual property"',
        '"indemnification" "losses, damages" "reasonable attorney"',
    ],
    "termination": [
        '"termination for convenience" "30 days written notice" "material breach"',
        '"right to terminate" "cure period" "notice of termination"',
    ],
    "ip_assignment": [
        '"intellectual property" "work for hire" "assign and transfer"',
        '"all right, title and interest" "improvements" "inventions"',
    ],
    "data_protection": [
        '"data processing agreement" "controller" "processor" "personal data"',
        '"data breach notification" "72 hours" "supervisory authority"',
    ],
}


def search_clauses(clause_type: str, max_results: int = 10,
                   start_date: str = "2021-01-01",
                   end_date: str = "2024-12-31") -> list[dict]:
    """Search EDGAR EFTS for contract clauses. Returns snippet dicts."""
    queries = CLAUSE_QUERIES.get(clause_type, [f'"{clause_type}"'])
    results: list[dict] = []
    for q in queries:
        if len(results) >= max_results:
            break
        try:
            r = httpx.get(
                EFTS_URL,
                params={
                    "q": q,
                    "forms": "EX-10",
                    "dateRange": "custom",
                    "startdt": start_date,
                    "enddt": end_date,
                },
                headers=HEADERS,
                timeout=TIMEOUT,
            )
            data = r.json()
            for hit in data.get("hits", {}).get("hits", [])[:max_results]:
                src = hit.get("_source", {})
                hl = hit.get("highlight", {})
                snippet_parts = hl.get("period_of_report", []) or hl.get("file_date", [])
                # Prefer entity_name + form_type context
                snippet = " ".join(
                    hl.get("period_of_report", []) or
                    [src.get("entity_name", ""), src.get("form_type", "")]
                )
                # Use the actual highlighted text if available
                for field_hits in hl.values():
                    if field_hits:
                        snippet = " … ".join(field_hits[:2])
                        break
                if not snippet:
                    continue
                results.append({
                    "id": hashlib.md5(hit.get("_id", "").encode()).hexdigest()[:16],
                    "source": "SEC EDGAR",
                    "clause_type": clause_type,
                    "entity": src.get("entity_name", ""),
                    "form": src.get("form_type", "EX-10"),
                    "filed": src.get("file_date", ""),
                    "text": snippet,
                    "edgar_url": f"{EDGAR_BASE}{src.get('file_date','')}" if src.get("file_date") else "",
                })
        except Exception:  # noqa: BLE001
            continue
    return results


def build_corpus(clause_types: list[str] | None = None,
                 max_per_type: int = 15) -> dict:
    """Fetch EDGAR snippets and store in local SQLite corpus. Returns summary."""
    types = clause_types or list(CLAUSE_QUERIES.keys())
    counts: dict[str, int] = {}
    for ct in types:
        hits = search_clauses(ct, max_results=max_per_type)
        for h in hits:
            db.corpus_insert(
                cid=f"edgar_{h['id']}",
                source="SEC EDGAR",
                clause_type=ct,
                text=h["text"],
                metadata={"entity": h["entity"], "form": h["form"], "filed": h["filed"]},
            )
        counts[ct] = len(hits)
    return {"status": "ok", "counts": counts, "total": db.corpus_count()}
