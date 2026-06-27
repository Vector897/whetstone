"""Centralised config — reads .env at project root."""
from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _normalize_model(value: str) -> str:
    name = value.strip()
    if name.startswith("google/"):
        name = name[len("google/") :]
    return name


# ── Gemini API (direct) ───────────────────────────────────────────────────────
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = _normalize_model(os.getenv("GEMINI_MODEL", "gemini-3.5-flash"))
TTS_MODEL = _normalize_model(os.getenv("TTS_MODEL", "gemini-2.5-flash-preview-tts"))
TTS_VOICE_USER = os.getenv("TTS_VOICE_USER", "Aoede")
TTS_VOICE_ADV = os.getenv("TTS_VOICE_ADV", "Charon")

# ── OpenRouter ────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

# ── Model routing ─────────────────────────────────────────────────────────────
# gemini + GCP_PROJECT  → Vertex AI
# gemini + GEMINI_API_KEY (no GCP) → Gemini API direct
# otherwise → OpenRouter
_default_adv = GEMINI_MODEL if GEMINI_API_KEY else "anthropic/claude-3.7-sonnet"
_default_judge = (
    "gemini-2.0-flash-001"
    if os.getenv("GCP_PROJECT") or GEMINI_API_KEY
    else "nvidia/llama-3.1-nemotron-70b-instruct"
)
ADVERSARY_MODEL = _normalize_model(os.getenv("ADVERSARY_MODEL", _default_adv))
JUDGE_MODEL = _normalize_model(os.getenv("JUDGE_MODEL", _default_judge))
REDTEAM_MODEL = _normalize_model(os.getenv("REDTEAM_MODEL", "nvidia/llama-3.1-nemotron-70b-instruct"))

# ── GCP / Vertex AI ───────────────────────────────────────────────────────────
GCP_PROJECT = os.getenv("GCP_PROJECT", os.getenv("GCP_PROJECT_ID", ""))
GCP_PROJECT_ID = GCP_PROJECT
VERTEX_LOCATION = os.getenv("VERTEX_LOCATION", "europe-west2")

# ── BigQuery (legal corpus / litigation) ──────────────────────────────────────
BQ_DATASET = os.getenv("BQ_DATASET", "whetstone_legal")
BQ_LOCATION = os.getenv("BQ_LOCATION", "EU")

# ── EU law ────────────────────────────────────────────────────────────────────
CELLAR_SPARQL = os.getenv("CELLAR_SPARQL", "https://publications.europa.eu/webapi/rdf/sparql")

# ── Paths ─────────────────────────────────────────────────────────────────────
SCENARIO_DIR = Path(__file__).resolve().parent / "scenarios"
