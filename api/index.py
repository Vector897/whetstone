import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "backend"))

# Vercel serverless: persist SQLite under /tmp
os.environ.setdefault("WHETSTONE_DB", "/tmp/whetstone.db")

from app.main import app  # noqa: E402
