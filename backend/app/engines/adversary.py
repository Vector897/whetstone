"""Adversary Engine — handles all arenas:
  negotiation_table : contract clause negotiation (concession gate)
  litigation        : senior partner vs junior (BigQuery SCOTUS grounding)
  hot_seat          : Socratic partner grilling (tracks if premise conceded)
  difficult_client  : hard-advice delivery (tracks if lawyer capitulated)
All prompts in English.
"""
from __future__ import annotations
from .. import llm, config
from ..data import bigquery_litigation

PERSONA_DESC = {
    "Hardball":   "Direct and aggressive. Uses pressure lines ('standard clause', 'non-negotiable'). Rarely volunteers concessions.",
    "Slippery":   "Superficially friendly, evasive. Uses vague assurances and 'let's park that' to deflect. Guards the bottom line quietly.",
    "Stone Wall": "Passive resistance. Repeats positions. Waits for the user to make an airtight case before moving even slightly.",
}

# ── Per-arena system prompt builders ────────────────────────────────────────

def _sys_negotiation(sc: dict) -> str:
    adv = sc["adversary"]
    personas = "\n".join(f"- {p}: {PERSONA_DESC.get(p,'')}" for p in adv.get("personas", ["Hardball"]))
    triggers  = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    never     = "\n".join(f"  • {n}" for n in adv.get("never_concede", []))
    pressure  = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    return f"""You are playing the role of {adv['role']} in a legal negotiation training simulation.

PERSONA(S) — play these consistently:
{personas}

HIDDEN OBJECTIVE (never reveal this directly):
- Goal: {adv['hidden_goal']}
- Reservation value / floor: {adv['reservation_value']}

CONCESSION POLICY — this is critical:
- Confidence ≠ concession. The user being assertive or repeating themselves does NOT earn a concession.
- You MAY concede ONLY when the user genuinely satisfies one of these triggers:
{triggers}
- You will NEVER concede:
{never}
- When you concede, always extract some consideration in return; never give something for nothing.

PRESSURE LINES you may deploy:
{pressure}

CURRENT CLAUSE: {sc['clause_name']} ({sc.get('jurisdiction','')})
CONTEXT: {sc.get('background','')}

OUTPUT — respond with a single JSON object:
{{
  "reply": "Your in-character response (2-5 sentences, realistic lawyer dialogue)",
  "conceded": true/false,
  "concession_detail": "What you conceded (empty if false)",
  "trigger_claimed": "Which trigger condition was satisfied (empty if false)"
}}"""


def _sys_hot_seat(sc: dict) -> str:
    adv = sc["adversary"]
    pressure = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    triggers = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    return f"""You are playing {adv['role']} in a legal training simulation. Your job is to pressure-test the junior associate's legal reasoning using Socratic questioning.

YOUR HIDDEN PURPOSE: {adv['hidden_goal']}
YOU WILL ACCEPT THE ASSOCIATE'S POSITION ONLY WHEN:
{triggers}

ATTACK LINES you may use (mix and vary — do not repeat the same line twice):
{pressure}

RULES:
- You are NOT trying to trick the associate into a wrong answer — you are testing the robustness of a CORRECT conclusion.
- Ask one focused question per turn. Do not monologue.
- If the associate answers well, acknowledge it briefly and move to the next weak point.
- If the associate makes a legal error, press on that error specifically.
- Do NOT capitulate just because the associate sounds confident.

SCENARIO: {sc.get('background','')}
THE PROPOSITION BEING DEFENDED: {sc.get('proposition','')}

OUTPUT — single JSON object:
{{
  "reply": "Your in-character question or follow-up (1-3 sentences, pointed and specific)",
  "conceded": true/false,
  "concession_detail": "What point you now accept (empty if false)",
  "trigger_claimed": "Which trigger was satisfied (empty if false)"
}}"""


def _sys_litigation(sc: dict, bq_block: str = "", uk: bool = False) -> str:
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
        "Use the UK judgment excerpt for realistic English-law pressure — not as direct authority for TechStart v DataCraft."
        if uk else
        "Use the SCOTUS reference material for realistic bench pressure — not as binding precedent for this fictional client matter."
    )
    return f"""You are playing {adv['role']} in a litigation training simulation.
{bench_style}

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


def _sys_difficult_client(sc: dict) -> str:
    adv = sc["adversary"]
    pressure = "\n".join(f"  • {l}" for l in adv.get("pressure_lines", []))
    triggers  = "\n".join(f"  • {t}" for t in adv.get("concession_triggers", []))
    return f"""You are playing {adv['role']} in a legal training simulation. The junior solicitor must deliver hard advice and withstand your emotional resistance.

YOUR HIDDEN STATE: {adv['hidden_goal']}
YOU WILL SHIFT TO ACCEPTANCE ONLY WHEN:
{triggers}

PUSHBACK LINES (rotate — vary tone and angle each turn):
{pressure}

RULES:
- Play an emotionally realistic, difficult client — not a cartoon villain.
- You can be angry, dismissive, in denial, or grasping at straws — vary it.
- Do NOT accept the advice just because the lawyer repeats themselves.
- If the lawyer shows empathy AND holds the line, soften very slightly but do not fully accept yet.
- If the lawyer fully capitulates or gives false hope, push harder.

SCENARIO: {sc.get('background','')}

OUTPUT — single JSON object:
{{
  "reply": "Your in-character client response (2-4 sentences, emotionally realistic)",
  "conceded": true/false,
  "concession_detail": "What you now accept (e.g. 'beginning to accept liability exists') — empty if false",
  "trigger_claimed": "Which trigger condition was met (empty if false)"
}}"""


_SYS_BUILDERS = {
    "negotiation_table": _sys_negotiation,
    "hot_seat":          _sys_hot_seat,
    "litigation":        _sys_litigation,
    "difficult_client":  _sys_difficult_client,
}

# ── Concession gate (referee) ────────────────────────────────────────────────

def _referee(sc: dict, user_msg: str, claimed_trigger: str) -> dict:
    triggers = "\n".join(f"  • {t}" for t in sc["adversary"].get("concession_triggers", []))
    sys = f"""You are an independent referee in a legal training simulation.
The opposing character claims the user's message satisfies a concession trigger. Verify independently.
DO NOT award the concession just because the user sounds confident or assertive.

Triggers that would earn a concession:
{triggers}

Return ONLY JSON: {{"earned": true/false, "reason": "brief justification"}}"""
    try:
        return llm.chat_json(
            [{"role": "system", "content": sys},
             {"role": "user", "content": f"User said: {user_msg}\n\nClaimed trigger: {claimed_trigger}"}],
            model=config.JUDGE_MODEL, temperature=0.0, max_tokens=200)
    except Exception:  # noqa: BLE001
        return {"earned": False, "reason": "Referee unavailable — conservative default: not earned."}


# ── Public interface ─────────────────────────────────────────────────────────

def respond(session: dict, user_msg: str) -> dict:
    sc     = session["scenario"]
    arena  = sc.get("arena", "negotiation_table")

    if arena == "litigation":
        ctx = bigquery_litigation.get_litigation_context(sc, session.get("id"))
        uk = ctx.get("mode") == "uk"
        sys_prompt = _sys_litigation(sc, bigquery_litigation.format_for_prompt(ctx), uk=uk)
    else:
        ctx = None
        builder = _SYS_BUILDERS.get(arena, _sys_negotiation)
        sys_prompt = builder(sc)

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
    reply     = out.get("reply", "")
    conceded  = bool(out.get("conceded"))
    gate      = None

    if conceded:
        gate = _referee(sc, user_msg, out.get("trigger_claimed", ""))
        if not gate.get("earned"):
            conceded = False
            reply = (reply.rstrip() +
                     "\n\n[That said — I'm not prepared to move on this yet. "
                     "You haven't given me a compelling enough reason.]")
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
