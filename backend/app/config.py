"""集中读取 .env 配置（项目根 D:\\Whetstone\\.env）。"""
from pathlib import Path
import os
from dotenv import load_dotenv

# backend/app/config.py -> 项目根 = parents[2]
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _normalize_model(value: str) -> str:
    name = value.strip()
    if name.startswith("google/"):
        name = name[len("google/") :]
    return name


GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = _normalize_model(os.getenv("GEMINI_MODEL", "gemini-3.5-flash"))

ADVERSARY_MODEL = _normalize_model(os.getenv("ADVERSARY_MODEL", GEMINI_MODEL))
JUDGE_MODEL = _normalize_model(os.getenv("JUDGE_MODEL", GEMINI_MODEL))
REDTEAM_MODEL = _normalize_model(os.getenv("REDTEAM_MODEL", GEMINI_MODEL))

# 保留旧变量读取，便于兼容已有 .env（LLM 调用已不再使用 OpenRouter）
OPENROUTER_API_KEY = os.getenv("OPENROUTER_API_KEY", "")
OPENROUTER_BASE_URL = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1")

CELLAR_SPARQL = os.getenv("CELLAR_SPARQL", "https://publications.europa.eu/webapi/rdf/sparql")

GCP_PROJECT_ID = os.getenv("GCP_PROJECT_ID", "")
BQ_DATASET = os.getenv("BQ_DATASET", "whetstone_legal")
BQ_LOCATION = os.getenv("BQ_LOCATION", "EU")

SCENARIO_DIR = Path(__file__).resolve().parent / "scenarios"
