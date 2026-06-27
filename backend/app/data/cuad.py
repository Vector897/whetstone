"""CUAD (Contract Understanding Atticus Dataset) loader.
Downloads via HuggingFace datasets (offline-capable after first run).
Stores clause examples in local SQLite corpus.
"""
from __future__ import annotations
from .. import db

# Clause category mapping: CUAD category → our clause_type
CUAD_MAP = {
    "Limitation Of Liability": "liability_cap",
    "Cap On Liability": "liability_cap",
    "Liquidated Damages": "liability_cap",
    "Indemnification - General": "indemnification",
    "Indemnity To Counterparty": "indemnification",
    "Termination For Convenience": "termination",
    "Most Favored Nation": "termination",
    "Force Majeure": "force_majeure",
    "Ip Ownership Assignment": "ip_assignment",
    "License Grant": "ip_assignment",
    "Data Breach Notification": "data_protection",
    "Privacy/Data": "data_protection",
}


def build_corpus(max_per_type: int = 10) -> dict:
    """Load CUAD dataset from HuggingFace and store relevant clauses in corpus."""
    try:
        from datasets import load_dataset  # type: ignore
        ds = load_dataset("theatticusproject/cuad-qa", split="train", trust_remote_code=True)
    except Exception as e:  # noqa: BLE001
        return {"status": "error", "error": str(e),
                "hint": "Run: pip install datasets && confirm internet access"}

    counts: dict[str, int] = {}
    for item in ds:
        title = str(item.get("title", "")).strip()
        clause_type = CUAD_MAP.get(title)
        if not clause_type:
            continue
        for ans in (item.get("answers") or {}).get("text", []):
            if not ans or len(ans) < 40:
                continue
            cid = f"cuad_{hash(ans[:80]):x}"[:20]
            db.corpus_insert(
                cid=cid,
                source="CUAD",
                clause_type=clause_type,
                text=ans[:800],  # cap at 800 chars
                metadata={"cuad_category": title, "contract": item.get("context", "")[:100]},
            )
            counts[clause_type] = counts.get(clause_type, 0) + 1
            if counts[clause_type] >= max_per_type:
                break  # enough for this type

    return {"status": "ok", "counts": counts, "total": db.corpus_count()}
