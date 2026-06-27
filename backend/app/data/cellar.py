"""EU Publications Office Cellar API client.
Fetches real EU law sources (directives, regulations, CJEU case law).
Endpoint: https://publications.europa.eu/webapi/rdf/sparql
"""
from __future__ import annotations
import httpx
from ..config import CELLAR_SPARQL

TIMEOUT = 15

# Pre-cached key excerpts for instant demo fallback (SPARQL can be slow)
_CACHE: dict[str, dict] = {
    "32016R0679-Art33": {
        "celex": "32016R0679",
        "title": "GDPR Article 33 — Notification of a personal data breach to the supervisory authority",
        "text": (
            "In the case of a personal data breach, the controller shall without undue delay "
            "and, where feasible, not later than 72 hours after having become aware of it, "
            "notify the personal data breach to the supervisory authority competent in accordance "
            "with Article 55, unless the personal data breach is unlikely to result in a risk to "
            "the rights and freedoms of natural persons. Where the notification to the supervisory "
            "authority is not made within 72 hours, it shall be accompanied by reasons for the delay."
        ),
        "source": "EUR-Lex CELEX 32016R0679 Art.33",
    },
    "32011L0007-Art3": {
        "celex": "32011L0007",
        "title": "Late Payment Directive 2011/7/EU — Article 3: Transactions between undertakings",
        "text": (
            "Member States shall ensure that, in transactions between undertakings, the creditor "
            "is entitled to interest for late payment without the necessity of a reminder, "
            "where the agreed period for payment is exceeded and the debtor is responsible for "
            "the delay. The period for payment fixed in the contract shall not exceed 60 calendar "
            "days unless otherwise expressly agreed in the contract and provided it is not "
            "grossly unfair to the creditor."
        ),
        "source": "EUR-Lex CELEX 32011L0007 Art.3",
    },
    "32016R0679-Art82": {
        "celex": "32016R0679",
        "title": "GDPR Article 82 — Right to compensation and liability",
        "text": (
            "Any person who has suffered material or non-material damage as a result of an "
            "infringement of this Regulation shall have the right to receive compensation from "
            "the controller or processor for the damage suffered. Any controller involved in "
            "processing shall be liable for the damage caused by processing which infringes this "
            "Regulation. A controller or processor shall be exempt from liability if it proves "
            "that it is not in any way responsible for the event giving rise to the damage."
        ),
        "source": "EUR-Lex CELEX 32016R0679 Art.82",
    },
    "31993L0013-Art3": {
        "celex": "31993L0013",
        "title": "Unfair Contract Terms Directive 93/13/EEC — Article 3",
        "text": (
            "A contractual term which has not been individually negotiated shall be regarded as "
            "unfair if, contrary to the requirement of good faith, it causes a significant "
            "imbalance in the parties' rights and obligations arising under the contract, to "
            "the detriment of the consumer. A term shall always be regarded as not individually "
            "negotiated where it has been drafted in advance and the consumer has therefore not "
            "been able to influence the substance of the term."
        ),
        "source": "EUR-Lex CELEX 31993L0013 Art.3",
    },
}


def get_article(key: str) -> dict | None:
    """Return cached EU law excerpt by key. Falls back to SPARQL for unknown keys."""
    if key in _CACHE:
        return _CACHE[key]
    # Try live SPARQL for CELEX IDs not in cache
    celex, *rest = key.split("-") if "-" in key else (key, [])
    return _sparql_fetch(celex)


def _sparql_fetch(celex_id: str) -> dict | None:
    """Live SPARQL query to Cellar — fetches English title for a CELEX identifier."""
    query = f"""PREFIX cdm:<http://publications.europa.eu/ontology/cdm#>
SELECT ?title WHERE {{
  ?work cdm:resource_legal_id_celex "{celex_id}" .
  ?work cdm:expression_title ?title .
  FILTER(LANG(?title)="en")
}} LIMIT 1"""
    try:
        r = httpx.get(
            CELLAR_SPARQL,
            params={"query": query, "format": "application/sparql-results+json"},
            timeout=TIMEOUT,
        )
        data = r.json()
        bindings = data.get("results", {}).get("bindings", [])
        if bindings:
            return {"celex": celex_id, "title": bindings[0]["title"]["value"],
                    "text": "(Full text requires EUR-Lex access)", "source": f"Cellar {celex_id}"}
    except Exception:  # noqa: BLE001
        pass
    return None


def list_cached() -> list[dict]:
    return [{"key": k, "title": v["title"], "source": v["source"]}
            for k, v in _CACHE.items()]


def get_scenario_laws(scenario_id: str) -> list[dict]:
    """Return relevant EU law excerpts for a given scenario."""
    mapping = {
        "hot_seat_gdpr_notification_v1": ["32016R0679-Art33", "32016R0679-Art82"],
        "negotiation_liability_cap_v1": ["32016R0679-Art82", "31993L0013-Art3"],
        "difficult_client_force_majeure_v1": ["32011L0007-Art3"],
    }
    keys = mapping.get(scenario_id, [])
    return [a for k in keys if (a := get_article(k))]
