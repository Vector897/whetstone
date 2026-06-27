"""Build local SEC EDGAR corpus database.

Run once (or refresh) before the demo:
  cd D:\\Whetstone
  .venv/Scripts/python.exe scripts/build_edgar_db.py

Uses EDGAR Full-Text Search API to fetch real contract clause snippets
and stores them in data/whetstone.db (SQLite).

Reference: https://tldrfiling.com/blog/sec-edgar-full-text-search-api
API endpoint: https://efts.sec.gov/LATEST/search-index
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app import db
from app.data.edgar import CLAUSE_QUERIES, build_corpus

db.init()
print(f"Database: {db.DB_PATH}")
print(f"Current corpus size: {db.corpus_count()} entries\n")

clause_types = list(CLAUSE_QUERIES.keys())
print(f"Building corpus for {len(clause_types)} clause types:")
for ct in clause_types:
    print(f"  • {ct}")

print("\nFetching from SEC EDGAR...\n")
result = build_corpus(clause_types=clause_types, max_per_type=15)

print("Results:")
for ct, count in result.get("counts", {}).items():
    print(f"  {ct}: {count} snippets")
print(f"\nTotal corpus: {result.get('total', 0)} entries")
print("\nDone. Run the server and visit /api/corpus/search?clause_type=liability_cap to verify.")
