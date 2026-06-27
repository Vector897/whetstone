"""Whetstone API — FastAPI application entry point."""
from __future__ import annotations
import json
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel

from . import config, state, db, llm
from . import skills as skills_profile
from . import tts as gemini_tts
from .engines import adversary, scoring, redteam, desensitize, orchestrator
from .engines import perplexity as px
from .data import cellar, edgar, bigquery as bq, bigquery_litigation

# ── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(title="Whetstone API", version="0.2")
app.add_middleware(
    CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"],
)
FRONTEND = Path(__file__).resolve().parents[2] / "frontend" / "index.html"


@app.on_event("startup")
def startup():
    db.init()
    bq.ensure_table()   # no-op if GCP_PROJECT not set


# ── Helpers ───────────────────────────────────────────────────────────────────

def load_scenario(scenario_id: str) -> dict:
    f = config.SCENARIO_DIR / f"{scenario_id}.json"
    if f.exists():
        return json.loads(f.read_text(encoding="utf-8"))
    for p in config.SCENARIO_DIR.glob("*.json"):
        data = json.loads(p.read_text(encoding="utf-8"))
        if data.get("id") == scenario_id:
            return data
    raise HTTPException(404, f"Scenario not found: {scenario_id}")


# ── Static ────────────────────────────────────────────────────────────────────

@app.get("/")
def index():
    return FileResponse(FRONTEND)


@app.get("/intro.mp4")
def intro_video():
    path = FRONTEND.parent / "intro.mp4"
    if path.exists():
        return FileResponse(str(path), media_type="video/mp4")
    return Response(status_code=404)


@app.get("/demo.png")
def demo_image():
    path = FRONTEND.parent / "demo.png"
    if path.exists():
        return FileResponse(str(path), media_type="image/png")
    return Response(status_code=404)


# ── Health & meta ─────────────────────────────────────────────────────────────

@app.get("/api/health")
def health():
    return {
        "ok": True,
        "key_configured": bool(
            config.GEMINI_API_KEY or config.OPENROUTER_API_KEY or config.GCP_PROJECT
        ),
        "corpus_size": db.corpus_count(),
        "voice": {
            "gemini_configured": bool(config.GEMINI_API_KEY),
            "tts_model": config.TTS_MODEL,
            "tts_voice_user": config.TTS_VOICE_USER,
            "tts_voice_adv": config.TTS_VOICE_ADV,
        },
        "gcp": {
            "project": config.GCP_PROJECT or None,
            "vertex_ai": llm.vertex_available(),
            "bigquery": bq.active(),
            "judge_model": config.JUDGE_MODEL,
            "vertex_location": config.VERTEX_LOCATION,
        },
    }


@app.get("/api/voice/status")
def voice_status():
    return {
        "ready": bool(config.GEMINI_API_KEY),
        "tts_model": config.TTS_MODEL,
        "tts_voice_user": config.TTS_VOICE_USER,
        "tts_voice_adv": config.TTS_VOICE_ADV,
        "hint": None if config.GEMINI_API_KEY else "Set GEMINI_API_KEY in .env for Gemini TTS.",
    }


@app.get("/api/scenarios")
def list_scenarios():
    out = []
    for p in config.SCENARIO_DIR.glob("*.json"):
        d = json.loads(p.read_text(encoding="utf-8"))
        out.append({
            "id": d["id"], "arena": d.get("arena"), "clause_name": d.get("clause_name"),
            "difficulty": d.get("difficulty"), "background": d.get("background"),
            "user_role": d.get("user_role"), "user_goals": d.get("user_goals"),
            "jurisdiction": d.get("jurisdiction"),
        })
    return sorted(out, key=lambda x: {"negotiation_table": 0, "litigation": 1, "hot_seat": 2, "difficult_client": 3}.get(x.get("arena",""), 9))


# ── Session ───────────────────────────────────────────────────────────────────

class StartReq(BaseModel):
    scenario_id: str
    lawyer_id: str = "junior_demo"
    persona: str = "Hardball"
    difficulty: int | None = None   # None = auto (adaptive)


@app.post("/api/session")
def start_session(req: StartReq):
    sc = load_scenario(req.scenario_id)
    s = state.new_session(
        req.scenario_id, sc, req.lawyer_id,
        persona=req.persona, difficulty=req.difficulty,
    )
    bq_context = None
    if sc.get("arena") == "litigation":
        bq_context = bigquery_litigation.get_litigation_context(sc, s["id"])
        s["bq_context"] = bq_context
    state.save(s)
    payload = {
        "session_id": s["id"],
        "difficulty": s["difficulty"],
        "persona": s["persona"],
        "scenario": {
            "id": sc["id"], "arena": sc.get("arena"),
            "clause_name": sc["clause_name"], "background": sc["background"],
            "user_role": sc["user_role"], "user_goals": sc.get("user_goals"),
            "jurisdiction": sc.get("jurisdiction"),
        },
    }
    if bq_context:
        payload["bq_context"] = bq_context
    return payload


class TurnReq(BaseModel):
    session_id: str
    message: str


@app.post("/api/turn")
def turn(req: TurnReq):
    row = db.session_get(req.session_id)
    if not row:
        raise HTTPException(404, "Session not found")
    s = state.get(req.session_id, scenario=load_scenario(row["scenario_id"]))
    if not s:
        raise HTTPException(404, "Session not found")
    if s["finished"]:
        raise HTTPException(400, "Session already finished — start a new one")
    try:
        result = adversary.respond(s, req.message)
    except RuntimeError as exc:
        raise HTTPException(502, f"LLM error: {exc}") from exc
    except ValueError as exc:
        raise HTTPException(502, f"LLM response error: {exc}") from exc

    # ── Perplexity: if user cited a legal authority, ground the adversary response ──
    perplexity_note = None
    if px.user_cites_authority(req.message):
        sc = s["scenario"]
        context = f"{sc.get('clause_name','')} — {sc.get('jurisdiction','')}"
        try:
            addendum = px.generate_adversary_legal_rebuttal(
                req.message, result.get("reply", ""), context)
            if addendum:
                result["reply"] = result["reply"].rstrip() + "\n\n" + addendum
                perplexity_note = addendum
        except Exception:  # noqa: BLE001
            pass
    result["perplexity_grounded"] = perplexity_note is not None
    result["perplexity_note"] = perplexity_note
    state.save(s)
    return result


class ScoreReq(BaseModel):
    session_id: str


@app.post("/api/score")
def score_round(req: ScoreReq):
    row = db.session_get(req.session_id)
    if not row:
        raise HTTPException(404, "Session not found")
    s = state.get(req.session_id, scenario=load_scenario(row["scenario_id"]))
    if not s:
        raise HTTPException(404, "Session not found")
    if not s["transcript"]:
        raise HTTPException(400, "No transcript to score yet")
    result = scoring.score(s)
    result["session_id"] = req.session_id          # expose for HITL override
    state.record_progress(s["lawyer_id"], result.get("dimension_scores", {}))
    # Persist per-session overall score for growth tracking
    db.session_result_add(
        lawyer_id=s["lawyer_id"],
        session_id=req.session_id,
        scenario_id=row["scenario_id"],
        overall_score=result.get("overall_score", 0),
        six_dim_scores=result.get("six_dim_scores", {}),
        dimension_scores=result.get("dimension_scores", {}),
    )
    state.save(s)
    return result


@app.get("/api/transcript/{session_id}")
def get_transcript(session_id: str):
    s = state.get(session_id)
    if not s:
        raise HTTPException(404, "Session not found")
    return {"transcript": s["transcript"], "turn": s["turn"],
            "finished": s["finished"], "score": s.get("score")}


# ── Red / Blue team ───────────────────────────────────────────────────────────

class DebateReq(BaseModel):
    scenario_id: str
    rounds: int = 2


@app.post("/api/redteam/debate")
def redteam_debate(req: DebateReq):
    sc = load_scenario(req.scenario_id)
    return redteam.run_debate(sc, rounds=max(1, min(req.rounds, 3)))


class DebugReq(BaseModel):
    scenario_id: str
    transcript: list
    finding: str


@app.post("/api/redteam/grade")
def redteam_grade(req: DebugReq):
    sc = load_scenario(req.scenario_id)
    return redteam.grade_debug(sc, req.transcript, req.finding)


# ── HITL — Score override ─────────────────────────────────────────────────────

class OverrideReq(BaseModel):
    session_id:  str
    rubric_id:   str
    verdict:     str          # "MET" | "UNMET" | "0" | "1" | "2"
    reason:      str = ""
    reviewer_id: str = "senior"


@app.post("/api/score/override")
def score_override(req: OverrideReq):
    if not db.session_get(req.session_id):
        raise HTTPException(404, "Session not found")
    db.override_add(req.session_id, req.rubric_id, req.verdict,
                    req.reason, req.reviewer_id)
    return {"ok": True, "overrides": db.overrides_get(req.session_id)}


@app.get("/api/score/overrides/{session_id}")
def get_overrides(session_id: str):
    return {"overrides": db.overrides_get(session_id)}


# ── Agent registry ────────────────────────────────────────────────────────────

@app.get("/api/agents")
def list_agents():
    return {"agents": orchestrator.agent_info()}


# ── Voice (Gemini TTS) ───────────────────────────────────────────────────────

class TtsReq(BaseModel):
    text: str
    role: str = "adv"  # "user" | "adv"


@app.post("/api/tts")
def text_to_speech(req: TtsReq):
    if not req.text.strip():
        raise HTTPException(400, "Empty text")
    try:
        wav, mime = gemini_tts.synthesize(req.text, role=req.role)
    except RuntimeError as exc:
        raise HTTPException(502, str(exc)) from exc
    return Response(content=wav, media_type=mime)


# ── Desensitisation ───────────────────────────────────────────────────────────

class DesensReq(BaseModel):
    text: str


@app.post("/api/desensitize")
def desens(req: DesensReq):
    return desensitize.desensitize(req.text)


# ── Dashboard (senior lawyer) ─────────────────────────────────────────────────

@app.get("/api/dashboard/{lawyer_id}")
def dashboard(lawyer_id: str):
    return {
        "lawyer_id": lawyer_id,
        "progress": state.get_progress(lawyer_id),
        "dimensions": state.DIMENSIONS,
        "coach_notes": state.get_coach_notes(lawyer_id),
        "recommended_difficulty": db.recommended_difficulty(lawyer_id),
    }


@app.get("/api/skills/{lawyer_id}")
def human_skills(lawyer_id: str):
    progress = state.get_progress(lawyer_id)
    return skills_profile.human_skills_profile(lawyer_id, progress)


class NoteReq(BaseModel):
    lawyer_id: str
    note: str = ""
    task: str = ""
    style_prompt: str = ""


@app.post("/api/dashboard/note")
def add_note(req: NoteReq):
    state.add_coach_note(req.lawyer_id, {
        "note": req.note, "task": req.task, "style_prompt": req.style_prompt})
    return {"ok": True, "notes": state.get_coach_notes(req.lawyer_id)}


# ── Corpus / data layer ───────────────────────────────────────────────────────

@app.get("/api/corpus/search")
def corpus_search(clause_type: str = "liability_cap", limit: int = 5):
    # Prefer BigQuery when GCP is configured, fall back to SQLite
    results = bq.search(clause_type, limit) or db.corpus_search(clause_type, limit)
    return {"results": results, "source": "bigquery" if bq.active() else "sqlite"}


@app.post("/api/corpus/build/edgar")
def build_edgar(clause_type: str = "liability_cap"):
    return edgar.build_corpus(clause_types=[clause_type], max_per_type=10)


@app.post("/api/corpus/build/cuad")
def build_cuad():
    from .data import cuad
    return cuad.build_corpus(max_per_type=8)


# ── Cellar / EU law ───────────────────────────────────────────────────────────

@app.get("/api/cellar")
def cellar_list():
    return cellar.list_cached()


@app.get("/api/cellar/{key}")
def cellar_get(key: str):
    art = cellar.get_article(key)
    if not art:
        raise HTTPException(404, f"EU law not found: {key}")
    return art


@app.get("/api/cellar/scenario/{scenario_id}")
def cellar_for_scenario(scenario_id: str):
    return cellar.get_scenario_laws(scenario_id)


# ── Hint & Sample Analysis ────────────────────────────────────────────────────

@app.get("/api/hint/{session_id}")
def get_hint(session_id: str):
    row = db.session_get(session_id)
    if not row:
        raise HTTPException(404, "Session not found")
    s = state.get(session_id, scenario=load_scenario(row["scenario_id"]))
    if not s:
        raise HTTPException(404, "Session not found")
    hint_text = scoring.generate_hint(s)
    return {"hint": hint_text, "turn": s.get("turn", 0)}


@app.get("/api/sample_analysis/{session_id}")
def get_sample_analysis(session_id: str):
    row = db.session_get(session_id)
    if not row:
        raise HTTPException(404, "Session not found")
    s = state.get(session_id, scenario=load_scenario(row["scenario_id"]))
    if not s:
        raise HTTPException(404, "Session not found")
    sample = scoring.generate_sample_analysis(s)
    return sample


# ── Growth Tracking ───────────────────────────────────────────────────────────

@app.get("/api/growth/{lawyer_id}")
def growth(lawyer_id: str):
    return db.growth_get(lawyer_id)


@app.get("/api/bigquery/litigation/{scenario_id}")
def bq_litigation_for_scenario(scenario_id: str):
    sc = load_scenario(scenario_id)
    if sc.get("arena") != "litigation":
        raise HTTPException(400, "Scenario is not a litigation arena")
    return bigquery_litigation.get_litigation_context(sc)
