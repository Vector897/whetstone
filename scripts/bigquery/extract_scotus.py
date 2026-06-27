"""Download and normalize US Supreme Court oral argument data (ConvoKit format)."""
from __future__ import annotations

import json
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlretrieve

from .config import RAW_DIR, SCOTUS_LABEL, SCOTUS_ZIP_URL, STAGING_DIR

SIDE_MAP = {0: "respondent", 1: "petitioner", 2: "amicus", 3: "unknown", None: None}
ROLE_MAP = {"J": "justice", "A": "advocate", "U": "unknown"}


def _side_label(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, str):
        return value
    return SIDE_MAP.get(value)


def _zip_member(zf: zipfile.ZipFile, suffix: str) -> str:
    for name in zf.namelist():
        if name.endswith(suffix):
            return name
    raise FileNotFoundError(f"No member ending with {suffix} in {SCOTUS_LABEL}.zip")


def download_scotus(raw_dir: Path | None = None) -> Path:
    """Download ConvoKit zip if missing. Returns zip path (no full extract)."""
    raw_dir = raw_dir or RAW_DIR
    raw_dir.mkdir(parents=True, exist_ok=True)
    zip_path = raw_dir / f"{SCOTUS_LABEL}.zip"
    if not zip_path.exists():
        print(f"Downloading SCOTUS {SCOTUS_LABEL} …")
        urlretrieve(SCOTUS_ZIP_URL, zip_path)
    return zip_path


def extract_scotus(corpus_zip: Path | None = None) -> tuple[list[dict], int]:
    """Parse ConvoKit zip in-stream; write utterances incrementally."""
    zip_path = corpus_zip or download_scotus()
    loaded_at = datetime.now(timezone.utc).isoformat()
    staging_dir = STAGING_DIR
    staging_dir.mkdir(parents=True, exist_ok=True)
    utt_path = staging_dir / "scotus_utterances.jsonl"

    print(f"Reading {zip_path.name} in-stream (no full extract) …")

    with zipfile.ZipFile(zip_path) as zf:
        speakers = json.loads(zf.read(_zip_member(zf, "speakers.json")))
        conversations = json.loads(zf.read(_zip_member(zf, "conversations.json")))
        utt_member = _zip_member(zf, "utterances.jsonl")

        conv_items = conversations.values() if isinstance(conversations, dict) else conversations
        case_meta: dict[str, dict] = {}
        for conv in conv_items:
            case_id = conv.get("case_id")
            if not case_id:
                continue
            case_meta.setdefault(case_id, {
                "case_id": case_id,
                "jurisdiction": "US",
                "court": "Supreme Court of the United States",
                "title": case_id.replace("_", " "),
                "decided_date": None,
                "outcome": (
                    "petitioner" if conv.get("win_side") == 1
                    else "respondent" if conv.get("win_side") == 0
                    else None
                ),
                "has_oral_argument": True,
                "source_url": f"https://www.oyez.org/cases/{case_id.replace('_', '/')}",
                "source": f"ConvoKit {SCOTUS_LABEL}",
                "loaded_at": loaded_at,
            })

        cases = list(case_meta.values())
        turn_by_conv: dict[str, int] = {}
        utterance_count = 0

        with zf.open(utt_member) as src, utt_path.open("w", encoding="utf-8") as out:
            for raw_line in src:
                row = json.loads(raw_line.decode("utf-8"))
                meta = row.get("meta") or {}
                conv_id = row.get("conversation_id", "")
                turn_by_conv[conv_id] = turn_by_conv.get(conv_id, 0) + 1
                record = {
                    "utterance_id": row["id"],
                    "case_id": meta.get("case_id") or conv_id,
                    "conversation_id": conv_id,
                    "turn_index": turn_by_conv[conv_id],
                    "speaker_id": row.get("speaker"),
                    "speaker_role": ROLE_MAP.get(meta.get("speaker_type"), "unknown"),
                    "side": _side_label(meta.get("side")),
                    "text": (row.get("text") or "").strip(),
                    "reply_to_id": row.get("reply_to"),
                    "timestamp_sec": meta.get("timestamp"),
                    "source": f"ConvoKit {SCOTUS_LABEL}",
                    "loaded_at": loaded_at,
                }
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                utterance_count += 1
                if utterance_count % 250_000 == 0:
                    print(f"    … {utterance_count:,} utterances parsed")

    return cases, utterance_count


def write_staging(cases: list[dict], utterance_count: int, staging_dir: Path | None = None) -> None:
    staging_dir = staging_dir or STAGING_DIR
    staging_dir.mkdir(parents=True, exist_ok=True)
    (staging_dir / "scotus_cases.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in cases),
        encoding="utf-8",
    )
    print(f"  SCOTUS: {len(cases)} cases, {utterance_count:,} utterances → {staging_dir}")
