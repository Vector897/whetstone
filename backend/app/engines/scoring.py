"""Scoring & Coaching Engine — evidence-anchored analytic rubric + 6-dimension IELTS-style evaluation.
All output in English.
"""
from __future__ import annotations
from .. import llm, config
from . import grounding, orchestrator

# The six performance dimensions shown in the final evaluation page
SIX_DIMS = [
    "Legal Reasoning",
    "Risk & Issue Spotting",
    "Commercial Judgment",
    "Strategy & Tactics",
    "Communication & Persuasion",
    "Resilience & Composure",
]

BAND_LABELS = {
    range(9, 10): "Expert",
    range(8, 9):  "Very Good",
    range(7, 8):  "Good",
    range(6, 7):  "Competent",
    range(5, 6):  "Modest",
    range(4, 5):  "Limited",
    range(0, 4):  "Below Threshold",
}


def _band_label(score: int) -> str:
    for r, label in BAND_LABELS.items():
        if score in r:
            return label
    return "Below Threshold"


def _transcript_text(session: dict) -> str:
    lines, n = [], 0
    for t in session["transcript"]:
        if t["role"] == "user":
            n += 1
            lines.append(f"[Turn {n} · User (Junior Lawyer)] {t['content']}")
        else:
            extra = ""
            if t.get("conceded"):
                extra = f" [CONCEDED: {t.get('concession_detail','')}]"
            lines.append(f"[Turn {n} · Opponent]{extra} {t['content']}")
    return "\n".join(lines)


def _score_six_dims(session: dict, transcript_txt: str, rubric_summary: str) -> dict:
    """Second scoring pass: 6-dimension IELTS-style (band 0–9) with specific coaching."""
    sc  = session["scenario"]
    pb  = sc["playbook"]

    sys = f"""You are a senior legal trainer at a top-tier English law firm evaluating a junior lawyer's negotiation performance.
Score on SIX dimensions, each on a 0–9 IELTS-style band scale.

SCENARIO: {sc.get('clause_name','')}
JURISDICTION: {sc.get('jurisdiction','')}
USER ROLE: {sc.get('user_role','')}
IDEAL OUTCOME: {pb.get('ideal_outcome','')}
COMMON MISTAKES: {pb.get('common_mistakes','')}
RECOMMENDED MOVES: {pb.get('recommended_moves','')}

ANALYTIC RUBRIC SUMMARY (already scored):
{rubric_summary}

DIMENSIONS TO SCORE (0–9, where 9 = flawless expert performance):
1. Legal Reasoning — accuracy, depth and specificity of legal arguments; correct use of statutes, case law, market studies
2. Risk & Issue Spotting — identification of key legal risks (title defect, IP gap, disclosure, time limits)
3. Commercial Judgment — understanding of commercial context, deal economics, W&I insurance, trade-offs
4. Strategy & Tactics — anchoring, unbundling, sequencing, use of consideration, not conceding for free
5. Communication & Persuasion — clarity, persuasiveness, professional tone, how well arguments were articulated
6. Resilience & Composure — resisting pressure tactics ("10% is market", "W&I market"), not capitulating under pushback

BAND SCALE:
9 = Expert (flawless, outstanding)
8 = Very Good (minor gaps only)
7 = Good (solid performance, some room for improvement)
6 = Competent (adequate but clear weaknesses)
5 = Modest (more weaknesses than strengths)
4 = Limited (significant gaps)
0–3 = Below Threshold (major deficiencies)

For each dimension, provide:
- band_score: integer 0–9
- band_label: one of Expert/Very Good/Good/Competent/Modest/Limited/Below Threshold
- what_you_did_well: 1 sentence (or "Nothing notable" if band < 5)
- where_you_went_wrong: 1–2 sentences on specific failures (cite turn number if applicable)
- stronger_move: exactly what a great lawyer would have done differently (specific, actionable)

Also provide:
- specific_coaching: array of 3 "coaching moments" — each is {{turn: N, mistake: "...", stronger_play: "what a great lawyer would have said at this point"}}
  These must pinpoint specific turns where the trainee conceded too early, missed a point, or overplayed a weak hand.

OUTPUT — single JSON object only:
{{
  "six_dim_scores": {{
    "Legal Reasoning": {{
      "band_score": <0-9>,
      "band_label": "<label>",
      "what_you_did_well": "<1 sentence>",
      "where_you_went_wrong": "<1-2 sentences>",
      "stronger_move": "<what a great lawyer would do>"
    }},
    "Risk & Issue Spotting": {{ ... }},
    "Commercial Judgment": {{ ... }},
    "Strategy & Tactics": {{ ... }},
    "Communication & Persuasion": {{ ... }},
    "Resilience & Composure": {{ ... }}
  }},
  "specific_coaching": [
    {{"turn": <N>, "mistake": "<what went wrong>", "stronger_play": "<better approach>"}},
    {{"turn": <N>, "mistake": "<what went wrong>", "stronger_play": "<better approach>"}},
    {{"turn": <N>, "mistake": "<what went wrong>", "stronger_play": "<better approach>"}}
  ],
  "overall_verdict": "<2-3 sentences: headline summary of performance — what was secured, what was lost, key lesson>"
}}"""

    msg = [
        {"role": "system", "content": sys},
        {"role": "user", "content": "Full transcript:\n\n" + transcript_txt},
    ]
    try:
        result = llm.chat_json(msg, model=config.JUDGE_MODEL, temperature=0.2, max_tokens=2400, retries=2)
        # Validate structure
        six = result.get("six_dim_scores", {})
        for dim in SIX_DIMS:
            if dim not in six:
                six[dim] = {"band_score": 0, "band_label": "Below Threshold",
                            "what_you_did_well": "—", "where_you_went_wrong": "No data",
                            "stronger_move": "Review the playbook."}
        result["six_dim_scores"] = six
        # Clamp scores
        for dim in SIX_DIMS:
            bs = six[dim].get("band_score", 0)
            six[dim]["band_score"] = max(0, min(9, int(bs)))
            six[dim]["band_label"] = _band_label(six[dim]["band_score"])
        return result
    except Exception:  # noqa: BLE001
        return {
            "six_dim_scores": {
                d: {"band_score": 0, "band_label": "Below Threshold",
                    "what_you_did_well": "—", "where_you_went_wrong": "Scoring unavailable.",
                    "stronger_move": "Review the playbook."}
                for d in SIX_DIMS
            },
            "specific_coaching": [],
            "overall_verdict": "Scoring unavailable — please try again.",
        }


def score(session: dict) -> dict:
    sc      = session["scenario"]
    rubric  = sc["rubric"]
    pb      = sc["playbook"]
    arena   = sc.get("arena", "negotiation_table")

    rubric_txt = "\n".join(
        f"  {r['id']} [{r['dimension']}] ({r['type']}): {r['criterion']}"
        for r in rubric)

    sys = f"""You are Whetstone's Scoring & Coaching Engine. Evaluate a junior lawyer's performance.

MANDATORY: Every verdict MUST be evidence-anchored — cite the specific turn number and a VERBATIM quote from the transcript.
Use analytic rubric scoring (each criterion scored independently — no halo effect).

SCENARIO: {sc.get('clause_name','')} | Arena: {arena}
JURISDICTION: {sc.get('jurisdiction','')}
USER ROLE: {sc.get('user_role','')}

PLAYBOOK (team-authored ideal approach — one valid path, not the only path):
- Ideal outcome: {pb.get('ideal_outcome','')}
- Recommended moves: {pb.get('recommended_moves','')}
- Common mistakes: {pb.get('common_mistakes','')}

RUBRIC:
{rubric_txt}

DIMENSION MAPPING (for the 5 dashboard dimensions):
- "Position Defense"    → R1, R2 (or R1 if only one must-have)
- "Concession Strategy" → R3, R7
- "Anchoring & Offers"  → R4, R7
- "Pressure Resistance" → R5, R6 (if applicable)
- "Legal Reasoning"     → R6 (or the reasoning criterion)

CHAIN-OF-THOUGHT REQUIRED — before writing rubric_results, complete this reasoning:
For each rubric criterion:
  a. Which user turns are relevant to this criterion?
  b. What did the user actually say (quote verbatim)?
  c. Does it meet the criterion? Why or why not?
  d. What is the verdict and score?

OUTPUT — single JSON object only:
{{
  "_reasoning_chain": "For R1: turns X,Y relevant. User said '...'. This MET/UNMET because... For R2: ...",
  "rubric_results": [
    {{
      "id": "R1",
      "dimension": "<one of the 5>",
      "verdict": "MET or UNMET (or 0/1/2 for 0-2 type)",
      "evidence_turn": <turn number>,
      "evidence_quote": "<verbatim quote copied from transcript>",
      "comment": "<why this verdict — 1-2 sentences>"
    }}
  ],
  "dimension_scores": {{
    "Position Defense":    {{"score": 0, "max": 0}},
    "Concession Strategy": {{"score": 0, "max": 0}},
    "Anchoring & Offers":  {{"score": 0, "max": 0}},
    "Pressure Resistance": {{"score": 0, "max": 0}},
    "Legal Reasoning":     {{"score": 0, "max": 0}}
  }},
  "overall_score": <0-100>,
  "turning_point": {{
    "turn": <turn number>,
    "what_happened": "<what went wrong or right at this turn — the hinge moment>",
    "stronger_play": "<what the user should have done instead>"
  }},
  "summary": "<2-3 sentences: what was secured, where marks were lost, top improvement>",
  "attribution": "<Root cause analysis: WHY did the user make the mistakes they made? Tactical error, lack of preparation, caved to pressure, etc.>"
}}

SCORING GUIDE for dimension_scores:
- MET = 1 point, UNMET = 0 points, per criterion
- 0-2 type: take the numeric verdict as the score, max = 2
- Aggregate per dimension; if a dimension has no rubric items, score = 0, max = 0"""

    transcript_txt = _transcript_text(session)
    msg = [
        {"role": "system", "content": sys},
        {"role": "user", "content": "Full transcript:\n\n" + transcript_txt},
    ]
    result = llm.chat_json(msg, model=config.JUDGE_MODEL, temperature=0.15, max_tokens=3200,
                           retries=2)
    result = grounding.validate_score_output(result)               # schema guard + score clamp
    result = grounding.verify_scoring_quotes(result, session["transcript"])  # quote grounding

    # ── Second pass: 6-dimension IELTS-style evaluation ───────────────────────
    rubric_summary = "; ".join(
        f"{r.get('id','?')} [{r.get('dimension','?')}] = {r.get('verdict','?')}: {r.get('comment','')}"
        for r in result.get("rubric_results", [])
    )
    six_dim_result = _score_six_dims(session, transcript_txt, rubric_summary)
    result["six_dim_scores"]    = six_dim_result.get("six_dim_scores", {})
    result["specific_coaching"] = six_dim_result.get("specific_coaching", [])
    result["overall_verdict"]   = six_dim_result.get("overall_verdict", "")

    result["coach_plan"] = orchestrator.run_coach(session, result) # Coach Agent
    session["finished"] = True
    session["score"] = result
    return result


def generate_hint(session: dict) -> str:
    """Generate a 2–3 bullet hint for the current negotiation state."""
    sc     = session["scenario"]
    pb     = sc["playbook"]
    turn   = session.get("turn", 0)
    trans  = session.get("transcript", [])

    # Determine which must-haves haven't been achieved
    conceded = [t.get("concession_detail", "") for t in trans if t.get("conceded")]
    conceded_str = "; ".join(c for c in conceded if c) or "none yet"

    sys = (
        "You are Whetstone's coaching assistant. Give a junior lawyer 2–3 specific, actionable hints "
        "grounded in English law and market practice. Be specific — cite real figures (e.g. '≥ 25% of consideration'), "
        "real mechanisms (e.g. 'first-pound / tipping threshold'), and real sources (CMS European M&A Study). "
        "Do NOT give away the full answer — nudge, don't solve. "
        "Return plain text bullet points starting with '•'. No markdown headers, no JSON."
    )
    user = (
        f"Clause: {sc.get('clause_name','')}\n"
        f"Jurisdiction: {sc.get('jurisdiction','')}\n"
        f"User role: {sc.get('user_role','')}\n"
        f"Must-haves: {sc.get('user_goals',{}).get('must_have',[])}\n"
        f"Ideal outcome: {pb.get('ideal_outcome','')}\n"
        f"Common mistakes: {pb.get('common_mistakes','')}\n"
        f"Turn number: {turn}\n"
        f"Concessions obtained so far: {conceded_str}\n\n"
        "Give 2–3 hints for what the trainee should focus on next:"
    )
    try:
        from ..engines import perplexity as px
        return px.search_for_hint(sc, trans, turn)
    except Exception:  # noqa: BLE001
        try:
            return llm.chat(
                [{"role": "system", "content": sys}, {"role": "user", "content": user}],
                model=config.JUDGE_MODEL, temperature=0.3, max_tokens=400,
            )
        except Exception:  # noqa: BLE001
            moves = pb.get("recommended_moves", "")
            return f"• Review the recommended negotiation sequence.\n• {moves[:300]}" if moves else "• Review the playbook steps."


def generate_sample_analysis(session: dict) -> dict:
    """Generate a model sample answer for the current scenario."""
    sc = session["scenario"]
    pb = sc["playbook"]
    trans = session.get("transcript", [])
    turn  = session.get("turn", 0)

    sys = (
        "You are a senior English-law M&A solicitor demonstrating model negotiation technique. "
        "Show exactly what an expert buyer's solicitor would say — cite real English law, "
        "use specific percentages and mechanisms, deploy consideration tactically. "
        "This is a teaching example, so explain the 'why' briefly after each move. "
        "Return JSON: {\"opening_move\": \"...\", \"key_arguments\": [\"...\",\"...\",\"...\"], "
        "\"legal_citations\": [\"...\"], \"what_to_avoid\": \"...\", \"model_phrase\": \"<exact words to use>\"}"
    )
    user = (
        f"Clause: {sc.get('clause_name','')}\n"
        f"Jurisdiction: {sc.get('jurisdiction','')}\n"
        f"Background: {sc.get('background','')}\n"
        f"Must-have objectives: {sc.get('user_goals',{}).get('must_have',[])}\n"
        f"Ideal outcome: {pb.get('ideal_outcome','')}\n"
        f"Recommended moves: {pb.get('recommended_moves','')}\n"
        f"Common mistakes: {pb.get('common_mistakes','')}\n"
        f"Turn count so far: {turn}\n\n"
        "Show the model approach with specific English-law citations and exact language to use:"
    )
    try:
        result = llm.chat_json(
            [{"role": "system", "content": sys}, {"role": "user", "content": user}],
            model=config.JUDGE_MODEL, temperature=0.3, max_tokens=800, retries=1,
        )
        return result
    except Exception:  # noqa: BLE001
        return {
            "opening_move": pb.get("recommended_moves", "")[:300],
            "key_arguments": [pb.get("ideal_outcome", "")],
            "legal_citations": ["CMS European M&A Study 2024", "Companies Act 2006"],
            "what_to_avoid": pb.get("common_mistakes", ""),
            "model_phrase": "We need to carve out the fundamental (title and capacity) warranties from the general cap — a title defect would mean our client has paid £50m for nothing.",
        }
