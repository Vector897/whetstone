"""BigQuery legal corpus — paths and environment."""
from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "data" / "bigquery"
RAW_DIR = DATA_DIR / "raw"
STAGING_DIR = DATA_DIR / "staging"

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "")
BQ_DATASET = os.getenv("BQ_DATASET", "whetstone_legal")
BQ_LOCATION = os.getenv("BQ_LOCATION", "EU")

SCOTUS_CORPUS = os.getenv("SCOTUS_CORPUS", "year")  # "year" | "full"
SCOTUS_YEAR = os.getenv("SCOTUS_YEAR", "2019")
SCOTUS_BASE = "https://zissou.infosci.cornell.edu/convokit/datasets/supreme-corpus"
if SCOTUS_CORPUS == "full":
    SCOTUS_LABEL = "supreme-corpus"
    SCOTUS_ZIP_URL = f"{SCOTUS_BASE}/supreme-corpus.zip"
else:
    SCOTUS_LABEL = f"supreme-{SCOTUS_YEAR}"
    SCOTUS_ZIP_URL = f"{SCOTUS_BASE}/supreme-{SCOTUS_YEAR}.zip"

UK_CASE_LIMIT = int(os.getenv("UK_CASE_LIMIT", "300"))
EU_DOC_LIMIT = int(os.getenv("EU_DOC_LIMIT", "50"))

CELLAR_SPARQL = os.getenv(
    "CELLAR_SPARQL",
    "https://publications.europa.eu/webapi/rdf/sparql",
)

# Seed EU excerpts (Cellar SPARQL is often slow/unreliable during hackathons).
EU_SEED_DOCS: list[dict] = [
    {
        "doc_id": "32016R0679-Art33",
        "celex_or_citation": "32016R0679",
        "doc_type": "regulation",
        "title": "GDPR Article 33 — breach notification",
        "text": (
            "In the case of a personal data breach, the controller shall without undue delay "
            "and, where feasible, not later than 72 hours after having become aware of it, "
            "notify the personal data breach to the supervisory authority competent in accordance "
            "with Article 55, unless the personal data breach is unlikely to result in a risk to "
            "the rights and freedoms of natural persons."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "32016R0679-Art82",
        "celex_or_citation": "32016R0679",
        "doc_type": "regulation",
        "title": "GDPR Article 82 — compensation and liability",
        "text": (
            "Any person who has suffered material or non-material damage as a result of an "
            "infringement of this Regulation shall have the right to receive compensation from "
            "the controller or processor for the damage suffered."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "31993L0013-Art3",
        "celex_or_citation": "31993L0013",
        "doc_type": "directive",
        "title": "Unfair Contract Terms Directive — Article 3",
        "text": (
            "A contractual term which has not been individually negotiated shall be regarded as "
            "unfair if, contrary to the requirement of good faith, it causes a significant "
            "imbalance in the parties' rights and obligations arising under the contract, to "
            "the detriment of the consumer."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "32011L0007-Art3",
        "celex_or_citation": "32011L0007",
        "doc_type": "directive",
        "title": "Late Payment Directive — Article 3",
        "text": (
            "Member States shall ensure that, in transactions between undertakings, the creditor "
            "is entitled to interest for late payment without the necessity of a reminder, "
            "where the agreed period for payment is exceeded and the debtor is responsible for "
            "the delay."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "32016R0679-Art6",
        "celex_or_citation": "32016R0679",
        "doc_type": "regulation",
        "title": "GDPR Article 6 — lawfulness of processing",
        "text": (
            "Processing shall be lawful only if and to the extent that at least one of the "
            "following applies: the data subject has given consent; processing is necessary "
            "for the performance of a contract; processing is necessary for compliance with a "
            "legal obligation; processing is necessary to protect vital interests."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "32016R0679-Art17",
        "celex_or_citation": "32016R0679",
        "doc_type": "regulation",
        "title": "GDPR Article 17 — right to erasure",
        "text": (
            "The data subject shall have the right to obtain from the controller the erasure of "
            "personal data concerning him or her without undue delay and the controller shall "
            "have the obligation to erase personal data without undue delay where one of the "
            "grounds in paragraph 1 applies."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "32022L2555",
        "celex_or_citation": "32022L2555",
        "doc_type": "directive",
        "title": "Digital Markets Act (DMA) — gatekeeper obligations",
        "text": (
            "A gatekeeper shall not combine personal data sourced from the core platform service "
            "with personal data from any further services offered by the gatekeeper or with "
            "personal data from third-party services, unless the end user has been presented with "
            "the specific choice and has given consent."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
    {
        "doc_id": "32022R2065",
        "celex_or_citation": "32022R2065",
        "doc_type": "regulation",
        "title": "Digital Services Act (DSA) — liability framework",
        "text": (
            "Providers of intermediary services shall not be liable for the information stored "
            "at the request of a recipient of the service, on condition that the provider does not "
            "have actual knowledge of illegal activity or illegal content and, upon obtaining "
            "such knowledge, acts expeditiously to remove or disable access."
        ),
        "language": "en",
        "source": "EUR-Lex / Cellar",
    },
]
