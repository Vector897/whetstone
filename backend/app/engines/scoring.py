"""Scoring & Coaching Engine — evidence-anchored analytic rubric.
All output in English.
"""
from __future__ import annotations
from .. import llm, config
from . import grounding, orchestrator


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

    msg = [
        {"role": "system", "content": sys},
        {"role": "user", "content": "Full transcript:\n\n" + _transcript_text(session)},
    ]
    result = llm.chat_json(msg, model=config.JUDGE_MODEL, temperature=0.15, max_tokens=3200,
                           retries=2)
    result = grounding.validate_score_output(result)               # schema guard + score clamp
    result = grounding.verify_scoring_quotes(result, session["transcript"])  # quote grounding
    result["coach_plan"] = orchestrator.run_coach(session, result) # Coach Agent
    session["finished"] = True
    session["score"] = result
    return result
