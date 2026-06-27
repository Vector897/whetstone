"""Human skills profile — six-dimension view for junior lawyer development."""
from __future__ import annotations

HUMAN_SKILLS = [
    "Legal Reasoning",
    "Risk & Issue Spotting",
    "Commercial Judgment",
    "Strategy & Tactics",
    "Communication & Persuasion",
    "Resilience & Composure",
]

# Map training rubric dimensions → human skills (weights sum to 1 per skill)
TRAINING_MAP: dict[str, list[tuple[str, float]]] = {
    "Legal Reasoning": [("Legal Reasoning", 1.0)],
    "Risk & Issue Spotting": [("Position Defense", 1.0)],
    "Commercial Judgment": [("Anchoring & Offers", 0.7), ("Concession Strategy", 0.3)],
    "Strategy & Tactics": [("Concession Strategy", 0.6), ("Anchoring & Offers", 0.4)],
    "Communication & Persuasion": [("Pressure Resistance", 0.6), ("Position Defense", 0.4)],
    "Resilience & Composure": [("Pressure Resistance", 1.0)],
}


def _pct(score: float, max_score: float) -> int:
    if max_score <= 0:
        return 0
    return max(0, min(100, round(100 * score / max_score)))


def human_skills_profile(lawyer_id: str, progress: dict) -> dict:
    skills = []
    for name in HUMAN_SKILLS:
        score = 0.0
        max_score = 0.0
        for src, weight in TRAINING_MAP.get(name, []):
            row = progress.get(src) or {}
            score += (row.get("score") or 0) * weight
            max_score += (row.get("max") or 0) * weight
        pct = _pct(score, max_score)
        skills.append({"name": name, "score": round(score, 1), "max": round(max_score, 1), "pct": pct})

    ranked = sorted(skills, key=lambda s: s["pct"], reverse=True)
    overall = round(sum(s["pct"] for s in skills) / len(skills)) if skills else 0
    has_data = any(s["max"] > 0 for s in skills)

    return {
        "lawyer_id": lawyer_id,
        "skills": skills,
        "overall_pct": overall,
        "has_data": has_data,
        "strengths": ranked[:3],
        "develop": sorted(skills, key=lambda s: s["pct"])[:3],
        "summary_strengths": _summary_strengths(ranked[:2]),
        "summary_develop": _summary_develop(sorted(skills, key=lambda s: s["pct"])[:2]),
    }


def _summary_strengths(top: list[dict]) -> str:
    if not top or top[0]["pct"] == 0:
        return "Complete a Dojo round and score it to populate your human skills profile."
    names = [s["name"] for s in top if s["pct"] > 0]
    if not names:
        return "Your profile will update after your first scored session."
    if len(names) == 1:
        return f"Strongest so far in {names[0]} — keep anchoring arguments with clear legal structure."
    return f"Leading in {names[0]} and {names[1]} — you show solid analytical and tactical foundations."


def _summary_develop(bottom: list[dict]) -> str:
    if not bottom or all(s["pct"] == 0 for s in bottom):
        return "Run negotiation, litigation, and client scenarios to build a full six-dimension baseline."
    names = [s["name"] for s in bottom if s["pct"] >= 0][:2]
    return f"Focus next on {names[0]} and {names[1]} — targeted reps in the Dojo will sharpen these areas."
