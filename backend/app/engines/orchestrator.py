"""Multi-Agent Orchestrator for Whetstone.

Explicit agent registry + Coach Agent that runs after scoring.

Agent graph (sequential, each agent receives the previous agent's output):
  [User turn] → Adversary Agent → [Concession?] → Referee Agent (×3, majority)
  [End of session] → Scorer Agent → Coach Agent → [Dashboard update]

All agent definitions reference a model slug and a role description so the
orchestrator can log which agent produced which output for auditability.
"""
from __future__ import annotations
from .. import llm, config

# ── Agent registry ────────────────────────────────────────────────────────────

AGENTS: dict[str, dict] = {
    "adversary": {
        "model":       config.ADVERSARY_MODEL,
        "role":        "Opposing counsel / senior partner / hostile client (arena-dependent)",
        "temperature": 0.75,
        "max_tokens":  800,
    },
    "referee": {
        "model":       config.JUDGE_MODEL,
        "role":        "Independent concession gate referee (CoT + majority vote)",
        "temperature": 0.0,
        "max_tokens":  600,
    },
    "scorer": {
        "model":       config.JUDGE_MODEL,
        "role":        "Analytic rubric scorer with evidence-anchoring (CoT)",
        "temperature": 0.15,
        "max_tokens":  3200,
    },
    "coach": {
        "model":       config.JUDGE_MODEL,
        "role":        "Personalised training coach — synthesises score into a targeted improvement plan",
        "temperature": 0.4,
        "max_tokens":  1000,
    },
    "redteam": {
        "model":       config.REDTEAM_MODEL,
        "role":        "Red/Blue team debate participants",
        "temperature": 0.75,
        "max_tokens":  450,
    },
}


def agent_info() -> dict:
    """Return the agent registry (for /api/health or debug endpoints)."""
    return {name: {"role": a["role"], "model": a["model"]} for name, a in AGENTS.items()}


# ── Coach Agent ───────────────────────────────────────────────────────────────

def run_coach(session: dict, score_result: dict) -> dict:
    """
    Coach Agent — runs after scoring.
    Synthesises the rubric verdicts, turning point, and dimension scores into:
      - A prioritised list of 3 specific drills
      - A 'next scenario' recommendation
      - A motivational framing note
    Returns a dict that is merged into the score result as 'coach_plan'.
    """
    cfg     = AGENTS["coach"]
    sc      = session["scenario"]
    dims    = score_result.get("dimension_scores", {})
    weakest = sorted(dims.items(), key=lambda kv: (kv[1].get("score", 0) /
                     max(kv[1].get("max", 1), 1))
    )
    weakest_txt = "\n".join(
        f"  • {d}: {v.get('score', 0)}/{v.get('max', 0)} pts"
        for d, v in weakest[:3]
    )

    tp  = score_result.get("turning_point", {})
    sys = f"""You are the Whetstone Coach — a world-class legal training coach.
A junior lawyer just completed a training session. Your job is to turn the scoring data into a
concrete, actionable improvement plan. Be specific, empathetic, and realistic.

SCENARIO: {sc.get('clause_name', '')} | Arena: {sc.get('arena', '')}
OVERALL SCORE: {score_result.get('overall_score', 0)}/100
SUMMARY: {score_result.get('summary', '')}
ATTRIBUTION: {score_result.get('attribution', '')}

WEAKEST DIMENSIONS (top 3):
{weakest_txt}

TURNING POINT: Turn {tp.get('turn', '?')} — {tp.get('what_happened', '')}
STRONGER PLAY SUGGESTED: {tp.get('stronger_play', '')}

Produce a JSON coaching plan:
{{
  "headline": "One punchy sentence summarising this session's key lesson",
  "drills": [
    {{
      "title": "Drill name (≤6 words)",
      "dimension": "<one of the 5 dimensions>",
      "instruction": "Specific practice instruction (2-3 sentences)",
      "why": "Why this drill addresses the weakness observed today"
    }}
  ],
  "next_scenario": {{
    "arena": "negotiation_table | hot_seat | difficult_client",
    "rationale": "Why this arena targets the identified weakness"
  }},
  "encouragement": "One genuine, specific encouraging note (not generic praise)"
}}

Rules:
- drills must be exactly 3 items
- Each drill must reference something specific from today's session
- next_scenario must be different from today's arena if possible
- Do NOT be vague — "practice more" is not a drill"""

    try:
        result = llm.chat_json(
            [{"role": "system", "content": sys},
             {"role": "user", "content": "Generate the coaching plan for this session."}],
            model=cfg["model"],
            temperature=cfg["temperature"],
            max_tokens=cfg["max_tokens"],
            retries=1,
        )
        result["_agent"] = "coach"
        return result
    except Exception as exc:  # noqa: BLE001
        return {
            "_agent": "coach",
            "headline": "Keep practising — every session builds skill.",
            "drills": [],
            "next_scenario": {"arena": "negotiation_table", "rationale": "Coach unavailable."},
            "encouragement": f"Coach agent error: {exc}",
        }
