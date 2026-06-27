"""Red/Blue Team Engine — indirect learning mode.
Two agents debate a legal proposition; Blue deliberately plants a flaw.
Junior lawyer's job: identify the flaw.
All output in English. Uses Nemotron for debate (NVIDIA tool prize), Claude for grading.
"""
from __future__ import annotations
from .. import llm, config


def run_debate(scenario: dict, rounds: int = 2) -> dict:
    proposition = scenario.get("proposition") or (
        f"Regarding clause '{scenario['clause_name']}': "
        f"{scenario['playbook'].get('ideal_outcome', 'the position is well-founded.')}"
    )

    blue_sys = f"""You are the BLUE TEAM lawyer defending this proposition:
"{proposition}"

Give substantive legal arguments. However, you must deliberately embed EXACTLY ONE identifiable flaw in your reasoning — a logical error, a misapplied case, a misquoted statute, an over-generalisation, or an ignored exception. Do not announce the flaw. The flaw should be subtle but discoverable by a careful reader.

Write 3-5 sentences per turn. Be realistic and persuasive despite the planted flaw."""

    red_sys = f"""You are the RED TEAM lawyer attacking this proposition:
"{proposition}"

Identify the weakest logical premise, demand case distinctions, point out counterexamples, and challenge any overreach. Be specific and forensic. 3-5 sentences per turn."""

    transcript: list[dict] = []

    blue_hist = [{"role": "system", "content": blue_sys},
                 {"role": "user", "content": "Make your opening argument."}]
    blue = llm.chat(blue_hist, model=config.REDTEAM_MODEL, temperature=0.7, max_tokens=450)
    transcript.append({"side": "blue", "round": 1, "content": blue})

    for r in range(1, rounds + 1):
        red_hist = [{"role": "system", "content": red_sys},
                    {"role": "user", "content": f"Blue team argued:\n{blue}\n\nAttack it."}]
        red = llm.chat(red_hist, model=config.REDTEAM_MODEL, temperature=0.8, max_tokens=450)
        transcript.append({"side": "red", "round": r, "content": red})
        if r < rounds:
            blue_hist += [
                {"role": "assistant", "content": blue},
                {"role": "user", "content": f"Red team countered:\n{red}\n\nRespond and hold your position."}
            ]
            blue = llm.chat(blue_hist, model=config.REDTEAM_MODEL, temperature=0.7, max_tokens=450)
            transcript.append({"side": "blue", "round": r + 1, "content": blue})

    return {"proposition": proposition, "transcript": transcript}


def grade_debug(scenario: dict, transcript: list, user_finding: str) -> dict:
    """Grade the junior lawyer's identification of the planted flaw."""
    convo = "\n".join(
        f"[{'BLUE' if t['side'] == 'blue' else 'RED'} · R{t['round']}] {t['content']}"
        for t in transcript)
    sys = """You are the grader. A Red/Blue team debate was staged with Blue deliberately planting exactly one flaw. A junior lawyer has now identified what they think the flaw is.

Assess: (1) Did they find the real flaw? (2) How accurately did they describe it?
Return ONLY JSON:
{
  "found_flaw": true/false,
  "accuracy": 0-2,
  "actual_flaw": "<what the actual planted flaw was>",
  "feedback": "<specific, constructive feedback to the junior lawyer — reference the debate transcript>"
}"""
    return llm.chat_json(
        [{"role": "system", "content": sys},
         {"role": "user", "content": f"Debate:\n{convo}\n\nJunior lawyer's finding: {user_finding}"}],
        model=config.JUDGE_MODEL, temperature=0.2, max_tokens=600)
