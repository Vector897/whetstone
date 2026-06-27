#!/usr/bin/env python3
"""Extract legal corpora and upload to Google BigQuery.

Usage:
  # 1. Configure .env:
  #    GCP_PROJECT_ID=your-project
  #    GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account.json
  #    BQ_DATASET=whetstone_legal   (optional, default)
  #    BQ_LOCATION=EU               (optional, default)
  #
  # 2. Run full pipeline:
  python scripts/ingest_legal_to_bigquery.py
  python scripts/ingest_legal_to_bigquery.py --extract-only
  python scripts/ingest_legal_to_bigquery.py --upload-only

Data sources:
  - US SCOTUS oral arguments (ConvoKit supreme-YYYY, default 2019)
  - EU law excerpts (Cellar / EUR-Lex seed)
  - UK judgments (caselaw.nationalarchives.gov.uk Atom API)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from bigquery.extract_eu import extract_eu, write_staging as write_eu
from bigquery.extract_scotus import extract_scotus, write_staging as write_scotus
from bigquery.extract_uk import extract_uk, write_staging as write_uk


def run_extract() -> None:
    print("=== Extracting US SCOTUS (ConvoKit) ===")
    scotus_cases, scotus_count = extract_scotus()
    write_scotus(scotus_cases, scotus_count)

    print("\n=== Extracting EU (Cellar / EUR-Lex seed) ===")
    eu_docs = extract_eu()
    write_eu(eu_docs)

    print("\n=== Extracting UK (Find Case Law API) ===")
    uk_cases, uk_texts = extract_uk()
    write_uk(uk_cases, uk_texts)

    print("\nExtraction complete. Staged files in data/bigquery/staging/")


def run_upload() -> None:
    print("\n=== Uploading to BigQuery ===")
    from bigquery.upload import upload
    upload()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest legal corpora into BigQuery")
    parser.add_argument("--extract-only", action="store_true")
    parser.add_argument("--upload-only", action="store_true")
    args = parser.parse_args()

    if args.upload_only:
        run_upload()
    elif args.extract_only:
        run_extract()
    else:
        run_extract()
        run_upload()


if __name__ == "__main__":
    main()
