"""集中读取 .env 配置（项目根 D:\\Whetstone\\.env）。"""
from pathlib import Path
import os
from dotenv import load_dotenv

# backend/app/config.py -> 项目根 = parents[2]
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")

OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

ADVERSARY_MODEL = os.getenv("ADVERSARY_MODEL", "anthropic/claude-3.7-sonnet")
JUDGE_MODEL = os.getenv("JUDGE_MODEL", "nvidia/llama-3.1-nemotron-70b-instruct")
REDTEAM_MODEL = os.getenv("REDTEAM_MODEL", "nvidia/llama-3.1-nemotron-70b-instruct")

CELLAR_SPARQL = os.getenv("CELLAR_SPARQL", "https://publications.europa.eu/webapi/rdf/sparql")

SCENARIO_DIR = Path(__file__).resolve().parent / "scenarios"
