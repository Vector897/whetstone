"""SQLite persistence layer. Replaces in-memory state — survives restarts."""
from __future__ import annotations
import json
import os
import sqlite3
import threading
from pathlib import Path

DB_PATH = Path(os.getenv("WHETSTONE_DB", str(Path(__file__).resolve().parents[2] / "data" / "whetstone.db")))
_local = threading.local()


def _conn() -> sqlite3.Connection:
    if not hasattr(_local, "conn"):
        DB_PATH.parent.mkdir(parents=True, exist_ok=True)
        _local.conn = sqlite3.connect(str(DB_PATH), check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
    return _local.conn


def init() -> None:
    _conn().executescript("""
    CREATE TABLE IF NOT EXISTS sessions (
        id          TEXT PRIMARY KEY,
        scenario_id TEXT NOT NULL,
        lawyer_id   TEXT NOT NULL,
        created_at  TEXT DEFAULT (datetime('now')),
        finished    INTEGER DEFAULT 0,
        turn        INTEGER DEFAULT 0,
        transcript  TEXT DEFAULT '[]',
        score       TEXT DEFAULT NULL,
        persona     TEXT DEFAULT 'Hardball',
        difficulty  INTEGER DEFAULT 2
    );
    CREATE TABLE IF NOT EXISTS session_results (
        id              INTEGER PRIMARY KEY AUTOINCREMENT,
        lawyer_id       TEXT NOT NULL,
        session_id      TEXT NOT NULL,
        scenario_id     TEXT NOT NULL,
        overall_score   REAL NOT NULL,
        six_dim_scores  TEXT DEFAULT '{}',
        dimension_scores TEXT DEFAULT '{}',
        created_at      TEXT DEFAULT (datetime('now'))
    );
    """)
    # Migrate existing DBs that predate the persona/difficulty columns
    for col, coldef in [("persona", "TEXT DEFAULT 'Hardball'"),
                        ("difficulty", "INTEGER DEFAULT 2")]:
        try:
            _conn().execute(f"ALTER TABLE sessions ADD COLUMN {col} {coldef}")
            _conn().commit()
        except Exception:
            pass  # column already exists
    _conn().executescript("""
    CREATE TABLE IF NOT EXISTS progress (
        lawyer_id   TEXT NOT NULL,
        dimension   TEXT NOT NULL,
        score       INTEGER DEFAULT 0,
        max_score   INTEGER DEFAULT 0,
        history     TEXT DEFAULT '[]',
        PRIMARY KEY (lawyer_id, dimension)
    );
    CREATE TABLE IF NOT EXISTS coach_notes (
        id           INTEGER PRIMARY KEY AUTOINCREMENT,
        lawyer_id    TEXT NOT NULL,
        note         TEXT DEFAULT '',
        task         TEXT DEFAULT '',
        style_prompt TEXT DEFAULT '',
        created_at   TEXT DEFAULT (datetime('now'))
    );
    CREATE TABLE IF NOT EXISTS corpus (
        id          TEXT PRIMARY KEY,
        source      TEXT NOT NULL,
        clause_type TEXT NOT NULL,
        text        TEXT NOT NULL,
        metadata    TEXT DEFAULT '{}'
    );
    CREATE TABLE IF NOT EXISTS score_overrides (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        session_id  TEXT NOT NULL,
        rubric_id   TEXT NOT NULL,
        verdict     TEXT NOT NULL,
        reason      TEXT DEFAULT '',
        reviewer_id TEXT DEFAULT 'senior',
        created_at  TEXT DEFAULT (datetime('now'))
    );
    """)


# ── Sessions ──────────────────────────────────────────────────────────────────

def session_create(sid: str, scenario_id: str, lawyer_id: str,
                   persona: str = "Hardball", difficulty: int = 2) -> None:
    _conn().execute(
        "INSERT OR REPLACE INTO sessions (id, scenario_id, lawyer_id, persona, difficulty) VALUES (?,?,?,?,?)",
        (sid, scenario_id, lawyer_id, persona, difficulty))
    _conn().commit()


def session_get(sid: str) -> dict | None:
    row = _conn().execute("SELECT * FROM sessions WHERE id=?", (sid,)).fetchone()
    if not row:
        return None
    d = dict(row)
    d["transcript"] = json.loads(d["transcript"] or "[]")
    d["score"] = json.loads(d["score"]) if d["score"] else None
    d["finished"] = bool(d["finished"])
    d["persona"]     = d.get("persona", "Hardball")
    d["difficulty"]  = int(d.get("difficulty", 2))
    return d


def session_update(sid: str, transcript: list, turn: int,
                   finished: bool = False, score: dict | None = None) -> None:
    _conn().execute(
        "UPDATE sessions SET transcript=?, turn=?, finished=?, score=? WHERE id=?",
        (json.dumps(transcript), turn, int(finished),
         json.dumps(score) if score else None, sid))
    _conn().commit()


# ── Progress ──────────────────────────────────────────────────────────────────

DIMENSIONS = ["Position Defense", "Concession Strategy", "Anchoring & Offers",
              "Pressure Resistance", "Legal Reasoning"]


def progress_add(lawyer_id: str, dim_scores: dict) -> dict:
    for dim, v in dim_scores.items():
        if dim not in DIMENSIONS:
            continue
        row = _conn().execute(
            "SELECT score, max_score, history FROM progress WHERE lawyer_id=? AND dimension=?",
            (lawyer_id, dim)).fetchone()
        if row:
            hist = json.loads(row["history"])
            hist.append(v.get("score", 0))
            _conn().execute(
                "UPDATE progress SET score=score+?, max_score=max_score+?, history=? "
                "WHERE lawyer_id=? AND dimension=?",
                (v.get("score", 0), v.get("max", 0), json.dumps(hist), lawyer_id, dim))
        else:
            _conn().execute(
                "INSERT INTO progress (lawyer_id, dimension, score, max_score, history) "
                "VALUES (?,?,?,?,?)",
                (lawyer_id, dim, v.get("score", 0), v.get("max", 0),
                 json.dumps([v.get("score", 0)])))
    _conn().commit()
    return progress_get(lawyer_id)


def progress_get(lawyer_id: str) -> dict:
    rows = _conn().execute(
        "SELECT dimension, score, max_score, history FROM progress WHERE lawyer_id=?",
        (lawyer_id,)).fetchall()
    out = {d: {"score": 0, "max": 0, "history": []} for d in DIMENSIONS}
    for r in rows:
        out[r["dimension"]] = {
            "score": r["score"], "max": r["max_score"],
            "history": json.loads(r["history"])}
    return out


# ── Coach Notes ───────────────────────────────────────────────────────────────

def note_add(lawyer_id: str, note: str, task: str, style_prompt: str) -> None:
    _conn().execute(
        "INSERT INTO coach_notes (lawyer_id, note, task, style_prompt) VALUES (?,?,?,?)",
        (lawyer_id, note, task, style_prompt))
    _conn().commit()


def notes_get(lawyer_id: str) -> list:
    rows = _conn().execute(
        "SELECT note, task, style_prompt, created_at FROM coach_notes "
        "WHERE lawyer_id=? ORDER BY created_at DESC LIMIT 50", (lawyer_id,)).fetchall()
    return [dict(r) for r in rows]


# ── Corpus ────────────────────────────────────────────────────────────────────

def corpus_insert(cid: str, source: str, clause_type: str, text: str,
                  metadata: dict | None = None) -> None:
    _conn().execute(
        "INSERT OR REPLACE INTO corpus (id, source, clause_type, text, metadata) "
        "VALUES (?,?,?,?,?)",
        (cid, source, clause_type, text, json.dumps(metadata or {})))
    _conn().commit()


def corpus_search(clause_type: str, limit: int = 10) -> list:
    rows = _conn().execute(
        "SELECT id, source, clause_type, text, metadata FROM corpus "
        "WHERE clause_type LIKE ? LIMIT ?",
        (f"%{clause_type}%", limit)).fetchall()
    return [{**dict(r), "metadata": json.loads(r["metadata"])} for r in rows]


def corpus_count() -> int:
    return _conn().execute("SELECT COUNT(*) FROM corpus").fetchone()[0]


def override_add(session_id: str, rubric_id: str, verdict: str,
                 reason: str = "", reviewer_id: str = "senior") -> None:
    _conn().execute(
        "INSERT INTO score_overrides (session_id, rubric_id, verdict, reason, reviewer_id) "
        "VALUES (?,?,?,?,?)",
        (session_id, rubric_id, verdict, reason, reviewer_id))
    _conn().commit()


def overrides_get(session_id: str) -> list[dict]:
    rows = _conn().execute(
        "SELECT rubric_id, verdict, reason, reviewer_id, created_at "
        "FROM score_overrides WHERE session_id=? ORDER BY created_at DESC",
        (session_id,)).fetchall()
    return [dict(r) for r in rows]


def session_result_add(lawyer_id: str, session_id: str, scenario_id: str,
                       overall_score: float, six_dim_scores: dict,
                       dimension_scores: dict) -> None:
    _conn().execute(
        "INSERT INTO session_results "
        "(lawyer_id, session_id, scenario_id, overall_score, six_dim_scores, dimension_scores) "
        "VALUES (?,?,?,?,?,?)",
        (lawyer_id, session_id, scenario_id, overall_score,
         json.dumps(six_dim_scores), json.dumps(dimension_scores)))
    _conn().commit()


def growth_get(lawyer_id: str, limit: int = 20) -> dict:
    """Return growth data: last N session overall scores + delta vs previous."""
    rows = _conn().execute(
        "SELECT session_id, scenario_id, overall_score, six_dim_scores, created_at "
        "FROM session_results WHERE lawyer_id=? ORDER BY created_at DESC LIMIT ?",
        (lawyer_id, limit)).fetchall()
    history = [
        {
            "session_id": r["session_id"],
            "scenario_id": r["scenario_id"],
            "overall_score": r["overall_score"],
            "six_dim_scores": json.loads(r["six_dim_scores"] or "{}"),
            "created_at": r["created_at"],
        }
        for r in rows
    ]
    history.reverse()  # chronological order

    current = history[-1]["overall_score"] if history else 0
    previous = history[-2]["overall_score"] if len(history) >= 2 else None
    delta_pct = round(((current - previous) / max(previous, 1)) * 100, 1) if previous is not None else None

    return {
        "history": history,
        "current_score": current,
        "previous_score": previous,
        "delta_pct": delta_pct,
        "sessions_count": len(history),
    }


def recommended_difficulty(lawyer_id: str) -> int:
    """Compute adaptive difficulty 1–3 from historical overall progress.
    1 = beginner (< 40% overall), 2 = standard (40–74%), 3 = hard (≥ 75%).
    """
    rows = _conn().execute(
        "SELECT score, max_score FROM progress WHERE lawyer_id=?", (lawyer_id,)
    ).fetchall()
    total_score = sum(r["score"] for r in rows)
    total_max   = sum(r["max_score"] for r in rows)
    if total_max == 0:
        return 1
    pct = 100 * total_score / total_max
    if pct >= 75:
        return 3
    if pct >= 40:
        return 2
    return 1
