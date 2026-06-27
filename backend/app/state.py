"""Session & progress management — backed by SQLite via db.py."""
from __future__ import annotations
import uuid
from . import db

DIMENSIONS = db.DIMENSIONS


def new_session(scenario_id: str, scenario: dict, lawyer_id: str = "junior_demo",
                persona: str = "Hardball", difficulty: int | None = None) -> dict:
    sid = uuid.uuid4().hex[:12]
    lvl = difficulty if difficulty is not None else db.recommended_difficulty(lawyer_id)
    db.session_create(sid, scenario_id, lawyer_id, persona=persona, difficulty=lvl)
    return {
        "id": sid, "scenario_id": scenario_id,
        "scenario": scenario, "lawyer_id": lawyer_id,
        "persona": persona, "difficulty": lvl,
        "transcript": [], "turn": 0, "finished": False, "score": None,
    }


def get(sid: str, scenario: dict | None = None) -> dict | None:
    row = db.session_get(sid)
    if row is None:
        return None
    return {**row, "scenario": scenario or {},
            "persona": row.get("persona", "Hardball"),
            "difficulty": row.get("difficulty", 2)}


def save(session: dict) -> None:
    db.session_update(
        sid=session["id"],
        transcript=session["transcript"],
        turn=session["turn"],
        finished=session.get("finished", False),
        score=session.get("score"),
    )


def record_progress(lawyer_id: str, dim_scores: dict) -> dict:
    return db.progress_add(lawyer_id, dim_scores)


def get_progress(lawyer_id: str) -> dict:
    return db.progress_get(lawyer_id)


def add_coach_note(lawyer_id: str, note: dict) -> None:
    db.note_add(lawyer_id, note.get("note", ""), note.get("task", ""),
                note.get("style_prompt", ""))


def get_coach_notes(lawyer_id: str) -> list:
    return db.notes_get(lawyer_id)
