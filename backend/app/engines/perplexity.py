"""Perplexity web-search wrapper via OpenRouter.

Provides real-time legal research grounding — statutes, case law, regulatory
guidance — to counter user-cited authorities and to ensure Whetstone outputs
cite genuine, verifiable sources.
"""
from __future__ import annotations
import re
from .. import llm

PERPLEXITY_MODEL = "perplexity/sonar-pro"

# Patterns that suggest the user is citing a legal authority
_CITATION_PATTERNS = [
    r"\bv\.?\s+[A-Z]",                        # case names  "X v Y"
    r"\b(UKSC|UKHL|EWCA|EWHC|AC|WLR|All\s+ER|Ch|QB|KB)\b",  # law reports
    r"\b[Ss]ection\s+\d+|\bs\.\s*\d+",        # statute sections
    r"\b(Act|Regulation|SI|Directive)\s+\d",   # legislation
    r"\bCMS\s+(European|M&A|Study)\b",         # CMS study
    r"\bPractical\s+Law\b",                    # PLC
    r"\bFCA\s+(Rules?|Handbook|SYSC|COBS)\b",  # FCA handbook
    r"\bCompanies\s+Act\b",                    # Companies Act
    r"\bSale\s+of\s+Goods\b",
    r"\bMisrepresentation\s+Act\b",
    r"\bLaw\s+of\s+Property\b",
    r"\bRules\s+of\s+Court\b",
    r"\bCPR\s+\d",                             # Civil Procedure Rules
]
_CITATION_RE = re.compile("|".join(_CITATION_PATTERNS), re.IGNORECASE)


def user_cites_authority(text: str) -> bool:
    """Return True if the user's message appears to cite a legal authority."""
    return bool(_CITATION_RE.search(text))


def ground_adversary_response(user_msg: str, scenario_context: str) -> dict:
    """
    When the user cites legal authority, search Perplexity for real sources
    and return targeted fact-check / rebuttal / validation context.

    Returns:
        {
          "ok": bool,
          "citations_found": bool,
          "research": str,          # raw text with real citations
          "coaching_note": str,     # short note for Whetstone coach
        }
    """
    msgs = [
        {
            "role": "system",
            "content": (
                "You are a senior English-law M&A solicitor and legal researcher. "
                "The user has made a legal argument in a negotiation. Your job is to:\n"
                "1. Identify any legal authorities they cited (cases, statutes, regulatory rules).\n"
                "2. Verify whether those authorities are real, correctly stated and apply to the point.\n"
                "3. Find any REAL counter-authorities or supporting authorities from English law, "
                "   M&A market practice (CMS European M&A Study, Practical Law), or relevant case law.\n"
                "4. Provide a crisp summary (3–5 sentences) with specific citations "
                "   (e.g. '[2019] UKSC 51', 'Companies Act 2006 s.755', "
                "   'CMS European M&A Study 2024 p.34').\n\n"
                "IMPORTANT: Only cite sources you are confident are real. "
                "Flag uncertainty explicitly rather than inventing citations."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Scenario context: {scenario_context}\n\n"
                f"User's argument to analyse:\n{user_msg}"
            ),
        },
    ]
    try:
        research = llm.chat(msgs, model=PERPLEXITY_MODEL, temperature=0.1, max_tokens=600)
        return {
            "ok": True,
            "citations_found": True,
            "research": research,
            "coaching_note": research[:300],
        }
    except Exception as exc:  # noqa: BLE001
        return {
            "ok": False,
            "citations_found": False,
            "research": "",
            "coaching_note": "",
            "error": str(exc),
        }


def generate_adversary_legal_rebuttal(
    user_msg: str, adversary_reply: str, scenario_context: str
) -> str:
    """
    Enhance the adversary's reply with real legal citations / counter-arguments
    when the user has cited legal authority. Returns an appended addendum.
    """
    msgs = [
        {
            "role": "system",
            "content": (
                "You are helping a simulated opposing solicitor in a legal training exercise. "
                "The trainee has cited a legal authority. The opponent's reply needs to be "
                "grounded in REAL English law sources. Write 1–2 sentences that the opposing "
                "solicitor could add, citing a genuine English-law case, statute, or market study "
                "that supports the opponent's position or qualifies the trainee's citation.\n\n"
                "Examples of valid citations:\n"
                "- 'As the Court of Appeal confirmed in ICI v Commission [2003] EWCA Civ 780 …'\n"
                "- 'Under Companies Act 2006 s.171, the seller's directors had authority to …'\n"
                "- 'The CMS European M&A Study 2024 shows caps at or below 25% in 67% of deals'\n\n"
                "Only cite sources you are CONFIDENT exist. If uncertain, write a general "
                "market-practice observation instead. Keep the language in the voice of a "
                "solicitor, not a textbook. Return plain text only — no JSON, no markdown."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Scenario: {scenario_context}\n\n"
                f"Trainee said: {user_msg}\n\n"
                f"Opponent's current reply: {adversary_reply}\n\n"
                "Add 1–2 sentences with a real legal citation to reinforce the opponent's position:"
            ),
        },
    ]
    try:
        addendum = llm.chat(msgs, model=PERPLEXITY_MODEL, temperature=0.1, max_tokens=250)
        return addendum.strip()
    except Exception:  # noqa: BLE001
        return ""


def search_for_hint(
    scenario: dict, transcript: list, turn_count: int
) -> str:
    """
    Generate a targeted hint using Perplexity web search, grounded in
    real legal authorities specific to the scenario.
    """
    clause = scenario.get("clause_name", "")
    background = scenario.get("background", "")
    playbook = scenario.get("playbook", {})
    msgs = [
        {
            "role": "system",
            "content": (
                "You are Whetstone's coaching assistant. A junior lawyer is practising "
                "an English-law M&A negotiation. They need a hint on what to do next. "
                "Give 2–3 specific, actionable bullet hints grounded in REAL English law: "
                "cite the CMS European M&A Study, relevant English statutes, or established "
                "market practice. Be concrete — mention specific percentages, time periods, "
                "or clause mechanics where appropriate. Do NOT give away the full answer. "
                "Return plain text bullet points (no JSON, no markdown headers)."
            ),
        },
        {
            "role": "user",
            "content": (
                f"Clause being negotiated: {clause}\n"
                f"Context: {background}\n"
                f"Ideal outcome: {playbook.get('ideal_outcome', '')}\n"
                f"Common mistakes: {playbook.get('common_mistakes', '')}\n"
                f"Turn {turn_count} — give 2–3 hints for what the trainee should do next:"
            ),
        },
    ]
    try:
        return llm.chat(msgs, model=PERPLEXITY_MODEL, temperature=0.3, max_tokens=400)
    except Exception:  # noqa: BLE001
        # Fallback to standard model
        moves = playbook.get("recommended_moves", "")
        return f"Consider these strategic moves:\n{moves[:600]}" if moves else "Review the playbook recommended steps."
