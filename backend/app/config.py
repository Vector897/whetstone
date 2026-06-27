"""Centralised config — reads .env at project root (D:\\Whetstone\\.env)."""
from pathlib import Path
import os
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

# ── OpenRouter ────────────────────────────────────────────────────────────────
OPENROUTER_API_KEY  = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

# ── Model routing ─────────────────────────────────────────────────────────────
# ADVERSARY_MODEL  — main opponent (Claude for best adversarial quality)
# JUDGE_MODEL      — scoring + concession-gate referee
#                    set to "gemini-2.0-flash-001" to use Vertex AI (GCP prize track)
# REDTEAM_MODEL    — red/blue team debate
ADVERSARY_MODEL = os.getenv("ADVERSARY_MODEL", "anthropic/claude-3.7-sonnet")
JUDGE_MODEL     = os.getenv(
    "JUDGE_MODEL",
    # Default to Gemini via Vertex AI if GCP_PROJECT is configured, else Nemotron
    "gemini-2.0-flash-001" if os.getenv("GCP_PROJECT") else "nvidia/llama-3.1-nemotron-70b-instruct",
)
REDTEAM_MODEL   = os.getenv("REDTEAM_MODEL", "nvidia/llama-3.1-nemotron-70b-instruct")

# ── GCP / Vertex AI ───────────────────────────────────────────────────────────
GCP_PROJECT      = os.getenv("GCP_PROJECT", "")          # frictionless account project id
VERTEX_LOCATION  = os.getenv("VERTEX_LOCATION", "europe-west2")

# ── EU law ────────────────────────────────────────────────────────────────────
CELLAR_SPARQL = os.getenv("CELLAR_SPARQL", "https://publications.europa.eu/webapi/rdf/sparql")

# ── Paths ─────────────────────────────────────────────────────────────────────
SCENARIO_DIR = Path(__file__).resolve().parent / "scenarios"
