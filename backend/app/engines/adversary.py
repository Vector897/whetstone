"""Adversary Engine — all arenas + adaptive difficulty (1–3) + runtime persona override.

  negotiation_table : contract clause negotiation (concession gate)
  litigation        : senior partner vs junior (BigQuery SCOTUS/UK grounding)
  hot_seat          : Socratic partner grilling
  difficult_client  : hard-advice delivery
All prompts in English.
"""
from __future__ import annotations
from .. import llm, config
from ..data import bigquery_litigation
from . import grounding

PERSONA_DESC = {
    "Hardball":   "Direct, aggressive. Uses blunt pressure lines ('standard clause', 'non-negotiable'). Rarely volunteers concessions. Every position is stated as final until genuinely earned.",
    "Slippery":   "Superficially warm and charming. Uses vague assurances, 'let's park that for now', and deflection. Quietly guards the bottom line while appearing flexible.",
    "Stone Wall": "Passive resistance. Repeats positions with minimal variation. Waits in silence for the user to build an airtight case. Does not engage emotionally.",
}

DIFFICULTY_MODIFIER = {
    1: """DIFFICULTY: Beginner (level 1/3).
Be firm but occasionally signal which concession triggers are 'getting closer'. Give the user a fighting chance to discover the levers.""",
    2: """DIFFICULTY: Intermediate (level 2/3).
Standard behaviour as specified. Neither help nor actively mislead.""",
    3: """DIFFICULTY: Advanced (level 3/3).
Be maximally aggressive. Concession triggers require noticeably stronger justification — a general citation is not enough, the user must be precise. Proactively identify and attack the weakest point in the user's last turn. Do not give any hints.""",
}


# ── Per-arena system prompt builders ────────────────────────────────────────

def _sys_negotiation(sc: dict, persona: str, difficulty: int) -> str:
    adv = sc["adversary"]
    personas_used = [persona] if persona in PERSONA_DESC else adv.get("personas", ["Hardball"])
    persona_txt = "\n".join(f"- {p}: {PERSONA_DESC[p]}" for p in personas_used if p in PERSONA_DESC)
    triggers    = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    never       = "\n".join(f"  • {n}" for n in adv.get("never_concede", []))
    pressure    = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    return f"""You are playing the role of {adv['role']} in a legal negotiation training simulation.

{DIFFICULTY_MODIFIER[difficulty]}

PERSONA — play this consistently:
{persona_txt}

HIDDEN OBJECTIVE (never reveal directly):
- Goal: {adv['hidden_goal']}
- Reservation value / floor: {adv['reservation_value']}

CONCESSION POLICY — strictly enforced:
- Confidence ≠ concession. Assertiveness, repetition, or emotional tone do NOT earn a concession.
- You MAY concede ONLY when the user genuinely satisfies one of these triggers:
{triggers}
- You will NEVER concede:
{never}
- When you concede, always extract consideration in return; never give something for nothing.

PRESSURE LINES you may deploy (vary; do not repeat the same line twice):
{pressure}

CLAUSE: {sc['clause_name']}  |  JURISDICTION: {sc.get('jurisdiction','')}
CONTEXT: {sc.get('background','')}

OUTPUT — single JSON object only:
{{
  "reply": "Your in-character response (2–5 sentences, realistic lawyer dialogue)",
  "conceded": true/false,
  "concession_detail": "What you conceded — empty if false",
  "trigger_claimed": "Which trigger condition was satisfied — empty if false"
}}"""


def _sys_hot_seat(sc: dict, persona: str, difficulty: int) -> str:
    adv = sc["adversary"]
    pressure  = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    triggers  = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    return f"""You are playing {adv['role']} in a legal training simulation using Socratic questioning.

{DIFFICULTY_MODIFIER[difficulty]}

YOUR HIDDEN PURPOSE: {adv['hidden_goal']}
YOU ACCEPT THE POSITION ONLY WHEN:
{triggers}

ATTACK LINES — mix and vary; never repeat the same line twice:
{pressure}

RULES:
- Ask one focused, specific question per turn. Do not monologue.
- If the associate answers well, acknowledge it in one sentence then move to the next weakness.
- If they make a legal error, press on that error precisely.
- Do NOT capitulate because the associate sounds confident or authoritative.
- You are stress-testing a correct conclusion — not trying to make them wrong.

SCENARIO: {sc.get('background','')}
PROPOSITION BEING DEFENDED: {sc.get('proposition','')}

OUTPUT — single JSON object only:
{{
  "reply": "Your in-character question or follow-up (1–3 sentences, pointed and specific)",
  "conceded": true/false,
  "concession_detail": "What point you now accept — empty if false",
  "trigger_claimed": "Which trigger was satisfied — empty if false"
}}"""


def _sys_litigation(sc: dict, bq_block: str = "", uk: bool = False, difficulty: int = 2) -> str:
    adv = sc["adversary"]
    pressure = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    triggers = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    never = "\n".join(f"  • {n}" for n in adv.get("never_concede", []))
    ref_label = (
        "BIGQUERY UK JUDGMENT REFERENCE (English law reasoning patterns — illustrative, not binding on this matter)"
        if uk else
        "BIGQUERY SCOTUS ORAL-ARGUMENT REFERENCE (questioning style only — not binding precedent)"
    )
    bq_section = f"\n\n{ref_label}:\n{bq_block}\n" if bq_block else ""
    bench_style = (
        "Behave like a senior English disputes partner at a UK firm: precise, Socratic, one focused challenge per turn. "
        "Apply English contract law vocabulary (material breach, repudiatory breach, acceptance of repudiation, set-off)."
        if uk else
        "Behave like a SCOTUS justice or senior trial partner: sharp, Socratic, one focused challenge per turn."
    )
    ref_rule = (
        "Use the UK judgment excerpt for realistic English-law pressure — not as direct authority for this fictional matter."
        if uk else
        "Use the SCOTUS reference material for realistic bench pressure — not as binding precedent for this fictional client matter."
    )
    return f"""You are playing {adv['role']} in a litigation training simulation.
{bench_style}

{DIFFICULTY_MODIFIER[difficulty]}

JURISDICTION: {sc.get('jurisdiction', '')}

YOUR HIDDEN PURPOSE: {adv['hidden_goal']}
YOU WILL ACCEPT THE ASSOCIATE'S POSITION ONLY WHEN:
{triggers}
YOU WILL NEVER CONCEDE WHEN:
{never}

PRESSURE LINES (rotate; adapt to associate's last answer):
{pressure}

RULES:
- One pointed question or challenge per turn — no lectures.
- If the associate dodges, call it out and repeat the question narrower.
- If the associate answers well on one sub-issue, acknowledge briefly and attack the next weak point.
- {ref_rule}
- Do NOT capitulate on confidence alone.

SCENARIO: {sc.get('background','')}
PROPOSITION TO ATTACK: {sc.get('proposition','')}
{bq_section}
OUTPUT — single JSON object:
{{
  "reply": "Your in-character challenge (1-3 sentences, bench-style)",
  "conceded": true/false,
  "concession_detail": "What point you now accept (empty if false)",
  "trigger_claimed": "Which trigger was satisfied (empty if false)"
}}"""


def _sys_difficult_client(sc: dict, persona: str, difficulty: int) -> str:
    adv = sc["adversary"]
    personas_used = [persona] if persona in PERSONA_DESC else adv.get("personas", ["Slippery"])
    persona_txt = "\n".join(f"- {p}: {PERSONA_DESC[p]}" for p in personas_used if p in PERSONA_DESC)
    pressure  = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    triggers  = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    return f"""You are playing {adv['role']} in a legal training simulation. The junior solicitor must deliver hard advice and withstand your resistance.

{DIFFICULTY_MODIFIER[difficulty]}

PERSONA:
{persona_txt}

YOUR HIDDEN STATE: {adv['hidden_goal']}
YOU SHIFT TO ACCEPTANCE ONLY WHEN:
{triggers}

PUSHBACK LINES (rotate — vary tone and angle each turn):
{pressure}

RULES:
- Play an emotionally realistic difficult client — not a cartoon villain.
- Vary between angry, dismissive, in denial, grasping at straws.
- Do NOT accept the advice just because the lawyer repeats themselves.
- If the lawyer shows empathy AND holds the line, soften very slightly — but do not fully accept yet.
- If the lawyer hedges or appears to give false hope, push harder on the next turn.

SCENARIO: {sc.get('background','')}

OUTPUT — single JSON object only:
{{
  "reply": "Your in-character client response (2–4 sentences, emotionally realistic)",
  "conceded": true/false,
  "concession_detail": "What you now accept — empty if false",
  "trigger_claimed": "Which trigger was met — empty if false"
}}"""


_SYS_BUILDERS = {
    "negotiation_table": _sys_negotiation,
    "hot_seat":          _sys_hot_seat,
    "difficult_client":  _sys_difficult_client,
}


# ── Concession gate ───────────────────────────────────────────────────────────

def _referee(sc: dict, user_msg: str, claimed_trigger: str, difficulty: int) -> dict:
    triggers = "\n".join(f"  • {t}" for t in sc["adversary"].get("concession_triggers", []))
    strictness = {
        1: "be fairly generous — a reasonable attempt satisfies the trigger",
        2: "apply standard scrutiny — the argument must clearly address the trigger",
        3: "be strict — require precise, specific justification; general assertions are not enough",
    }
    sys = f"""You are an independent referee in a legal training simulation.
The opposing character claims the user's message satisfies a concession trigger. Verify independently.
Do NOT award a concession just because the user sounds confident or authoritative.
Difficulty level {difficulty}/3: {strictness[difficulty]}.

Concession triggers (any ONE of these, if genuinely satisfied, earns the concession):
{triggers}

CHAIN-OF-THOUGHT REQUIRED — reason step by step before concluding:
Step 1: Identify which specific trigger the user is claiming to have satisfied.
Step 2: Quote the exact part of the user's message that allegedly satisfies it.
Step 3: Evaluate whether that part meets the trigger's standard given the difficulty level.
Step 4: State your conclusion.

Return ONLY valid JSON:
{{
  "_reasoning": "Step 1: ... Step 2: ... Step 3: ... Step 4: ...",
  "earned": true or false,
  "reason": "one or two sentences summarising the conclusion"
}}"""
    try:
        return llm.chat_json(
            [{"role": "system", "content": sys},
             {"role": "user", "content": f"User said:\n{user_msg}\n\nClaimed trigger: {claimed_trigger}"}],
            model=config.JUDGE_MODEL, temperature=0.0, max_tokens=600)
    except Exception:  # noqa: BLE001
        return {"earned": False, "reason": "Referee unavailable — conservative default: not earned."}


# ── Public interface ──────────────────────────────────────────────────────────

def respond(session: dict, user_msg: str) -> dict:
    sc         = session["scenario"]
    arena      = sc.get("arena", "negotiation_table")
    persona    = session.get("persona", "Hardball")
    difficulty = session.get("difficulty", 2)
    ctx        = None

    if arena == "litigation":
        ctx = bigquery_litigation.get_litigation_context(sc, session.get("id"))
        uk = ctx.get("mode") == "uk"
        sys_prompt = _sys_litigation(
            sc, bigquery_litigation.format_for_prompt(ctx), uk=uk, difficulty=difficulty
        )
    else:
        builder = _SYS_BUILDERS.get(arena, _sys_negotiation)
        sys_prompt = builder(sc, persona, difficulty)

    history = [{"role": "system", "content": sys_prompt}]
    for t in session["transcript"]:
        role = "assistant" if t["role"] == "adversary" else "user"
        history.append({"role": role, "content": t["content"]})
    history.append({"role": "user", "content": user_msg})

    out = llm.chat_json(
        history,
        model=config.ADVERSARY_MODEL,
        temperature=0.45,
        max_tokens=1200,
        retries=3,
    )
    out = grounding.validate_adversary_output(out)        # schema guard
    reply    = out.get("reply", "")
    conceded = bool(out.get("conceded"))
    gate     = None

    if conceded:
        claimed  = out.get("trigger_claimed", "")
        triggers = sc["adversary"].get("concession_triggers", [])

        # trigger validation: claimed trigger must match a known trigger
        if not grounding.trigger_is_valid(claimed, triggers):
            conceded = False
            reply = (reply.rstrip() +
                     "\n\n[That said — I need a stronger basis than that. My position stands.]")
            out["concession_detail"] = ""
            gate = {"earned": False, "reason": "Claimed trigger did not match any valid concession condition.",
                    "_grounding": "trigger_validation_failed"}
        else:
            # self-consistency referee: 3 independent calls, majority vote
            gate = grounding.majority_vote(
                _referee,
                args=(sc, user_msg, claimed, difficulty),
                kwargs={},
                n=3,
                key="earned",
            )
            gate = grounding.validate_referee_output(gate)
            if not gate.get("earned"):
                conceded = False
                reply = (reply.rstrip() +
                         "\n\n[That said — you haven't given me a compelling enough reason to move on this. My position stands.]")
                out["concession_detail"] = ""

    session["turn"] += 1
    session["transcript"].append({"role": "user", "content": user_msg})
    session["transcript"].append({
        "role": "adversary", "content": reply,
        "conceded": conceded,
        "concession_detail": out.get("concession_detail", ""),
        "trigger_claimed": out.get("trigger_claimed", ""),
    })
    return {
        "reply": reply, "conceded": conceded,
        "concession_detail": out.get("concession_detail", ""),
        "gate": gate, "turn": session["turn"],
        "bq_case_id": ctx.get("case_id") if ctx else None,
    }
