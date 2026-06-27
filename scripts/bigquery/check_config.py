#!/usr/bin/env python3
"""Validate BigQuery / GCP configuration before upload."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))

try:
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
except ImportError:
    pass

from bigquery.config import BQ_DATASET, BQ_LOCATION, GCP_PROJECT_ID, STAGING_DIR


def main() -> int:
    ok = True
    project = GCP_PROJECT_ID or os.getenv("GOOGLE_CLOUD_PROJECT", "")

    print(f"GCP_PROJECT_ID     : {project or '(missing)'}")
    print(f"BQ_DATASET         : {BQ_DATASET}")
    print(f"BQ_LOCATION        : {BQ_LOCATION}")
    creds = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    adc = Path.home() / ".config/gcloud/application_default_credentials.json"
    print(f"Service account    : {creds or '(not set — using ADC)'}")
    print(f"ADC file           : {'found' if adc.exists() else 'missing'}")

    staging_files = list(STAGING_DIR.glob("*.jsonl")) if STAGING_DIR.exists() else []
    print(f"Staged JSONL files : {len(staging_files)} in {STAGING_DIR}")

    if not project:
        print("\n✗ Set GCP_PROJECT_ID in .env or run: bash scripts/setup_bigquery.sh")
        ok = False

    if not creds and not adc.exists():
        print("\n✗ No credentials. Run: gcloud auth application-default login")
        ok = False

    if not staging_files:
        print("\n✗ No staged data. Run: python scripts/ingest_legal_to_bigquery.py --extract-only")
        ok = False

    if not ok:
        return 1

    try:
        from google.cloud import bigquery
        from google.oauth2 import service_account

        if creds and Path(creds).exists():
            credentials = service_account.Credentials.from_service_account_file(creds)
            client = bigquery.Client(project=project, credentials=credentials, location=BQ_LOCATION)
        else:
            client = bigquery.Client(project=project, location=BQ_LOCATION)

        # Lightweight permission check
        client.query("SELECT 1 AS ok").result()
        print(f"\n✓ BigQuery connection OK (project={client.project})")
        return 0
    except Exception as exc:  # noqa: BLE001
        print(f"\n✗ BigQuery connection failed: {exc}")
        print("  → Enable BigQuery API: gcloud services enable bigquery.googleapis.com")
        print("  → Confirm billing is enabled on the GCP project")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
