"""Create BigQuery dataset/tables and load staged JSONL files."""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from google.api_core.exceptions import Conflict
from google.cloud import bigquery
from google.oauth2 import service_account

from .config import BQ_DATASET, BQ_LOCATION, GCP_PROJECT_ID, STAGING_DIR
from .schema import TABLES


def _client() -> bigquery.Client:
    project = GCP_PROJECT_ID or os.getenv("GOOGLE_CLOUD_PROJECT", "")
    if not project:
        raise SystemExit(
            "Missing GCP_PROJECT_ID. Set it in .env, e.g. GCP_PROJECT_ID=your-gcp-project"
        )

    creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS", "")
    if creds_path and Path(creds_path).exists():
        creds = service_account.Credentials.from_service_account_file(creds_path)
        return bigquery.Client(project=project, credentials=creds, location=BQ_LOCATION)

    # Falls back to Application Default Credentials (gcloud auth application-default login).
    return bigquery.Client(project=project, location=BQ_LOCATION)


def ensure_dataset(client: bigquery.Client) -> bigquery.Dataset:
    dataset_id = f"{client.project}.{BQ_DATASET}"
    ds = bigquery.Dataset(dataset_id)
    ds.location = BQ_LOCATION
    ds.description = "Whetstone legal corpus — US SCOTUS oral args, EU law, UK judgments"
    try:
        client.create_dataset(ds, exists_ok=False)
        print(f"Created dataset {dataset_id} ({BQ_LOCATION})")
    except Conflict:
        print(f"Dataset {dataset_id} already exists")
    return client.get_dataset(dataset_id)


def ensure_tables(client: bigquery.Client, dataset_id: str) -> None:
    for name, schema in TABLES.items():
        table_id = f"{dataset_id}.{name}"
        table = bigquery.Table(table_id, schema=schema)
        try:
            client.create_table(table, exists_ok=False)
            print(f"  Created table {name}")
        except Conflict:
            print(f"  Table {name} already exists")


def _load_jsonl(client: bigquery.Client, table_id: str, jsonl_path: Path, write_disposition: str) -> int:
    if not jsonl_path.exists():
        print(f"  Skip {jsonl_path.name} (not found)")
        return 0

    job_config = bigquery.LoadJobConfig(
        source_format=bigquery.SourceFormat.NEWLINE_DELIMITED_JSON,
        write_disposition=write_disposition,
        ignore_unknown_values=True,
    )
    with jsonl_path.open("rb") as fh:
        job = client.load_table_from_file(fh, table_id, job_config=job_config)
    job.result()
    table = client.get_table(table_id)
    print(f"  Loaded {jsonl_path.name} → {table_id} ({table.num_rows} rows)")
    return table.num_rows


def merge_jsonl_files(paths: list[Path], out_path: Path) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with out_path.open("w", encoding="utf-8") as out:
        for path in paths:
            if not path.exists():
                continue
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    out.write(line + "\n")
                    count += 1
    return count


def upload(staging_dir: Path | None = None, replace: bool = True) -> dict:
    staging_dir = staging_dir or STAGING_DIR
    client = _client()
    dataset = ensure_dataset(client)
    dataset_ref = f"{client.project}.{BQ_DATASET}"
    ensure_tables(client, dataset_ref)

    disposition = bigquery.WriteDisposition.WRITE_TRUNCATE if replace else bigquery.WriteDisposition.WRITE_APPEND

    # Merge jurisdiction-specific files into unified tables.
    cases_merged = staging_dir / "cases_merged.jsonl"
    merge_jsonl_files(
        [staging_dir / "scotus_cases.jsonl", staging_dir / "uk_cases.jsonl"],
        cases_merged,
    )

    legal_merged = staging_dir / "legal_texts_merged.jsonl"
    merge_jsonl_files(
        [staging_dir / "eu_legal_texts.jsonl", staging_dir / "uk_legal_texts.jsonl"],
        legal_merged,
    )

    stats = {
        "cases": _load_jsonl(client, f"{dataset_ref}.cases", cases_merged, disposition),
        "utterances": _load_jsonl(
            client, f"{dataset_ref}.utterances", staging_dir / "scotus_utterances.jsonl", disposition
        ),
        "legal_texts": _load_jsonl(client, f"{dataset_ref}.legal_texts", legal_merged, disposition),
    }

    print("\nBigQuery upload complete:")
    print(f"  Project : {client.project}")
    print(f"  Dataset : {BQ_DATASET}")
    for table, rows in stats.items():
        print(f"  {table}: {rows} rows")
    return stats


if __name__ == "__main__":
    upload(replace="--append" not in sys.argv)
