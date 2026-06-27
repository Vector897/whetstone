"""BigQuery corpus layer — GCP prize track: 'A home for your data'.

Stores SEC EDGAR / CUAD legal clause corpus in BigQuery alongside SQLite.
Falls back gracefully to SQLite-only if BigQuery is unavailable or unconfigured.

Usage:
    from .data import bigquery as bq
    bq.ensure_table()          # called once on startup
    bq.insert(rows)            # list of dicts matching SCHEMA
    bq.search("liability_cap") # returns list of clause dicts
"""
from __future__ import annotations
import logging
from typing import Any

from .. import config

log = logging.getLogger(__name__)

DATASET = "whetstone"
TABLE   = "corpus"

# ── Optional BigQuery import ──────────────────────────────────────────────────

try:
    from google.cloud import bigquery as _bq
    _BQ_OK = True
except ImportError:
    _BQ_OK = False

# ── Internal helpers ──────────────────────────────────────────────────────────

_client_cache: Any = None


def _client():
    global _client_cache
    if not _BQ_OK or not config.GCP_PROJECT:
        return None
    if _client_cache is None:
        _client_cache = _bq.Client(project=config.GCP_PROJECT)
    return _client_cache


def _full_table() -> str:
    return f"{config.GCP_PROJECT}.{DATASET}.{TABLE}"


# ── Public API ────────────────────────────────────────────────────────────────

def ensure_table() -> bool:
    """Auto-create BigQuery dataset + corpus table. Returns True if BQ is active."""
    c = _client()
    if not c:
        return False
    try:
        ds_ref = _bq.Dataset(f"{config.GCP_PROJECT}.{DATASET}")
        ds_ref.location = config.VERTEX_LOCATION or "EU"
        c.create_dataset(ds_ref, exists_ok=True)
        schema = [
            _bq.SchemaField("id",          "STRING",    mode="REQUIRED"),
            _bq.SchemaField("source",      "STRING"),
            _bq.SchemaField("clause_type", "STRING"),
            _bq.SchemaField("text",        "STRING"),
            _bq.SchemaField("metadata",    "JSON"),
            _bq.SchemaField("inserted_at", "TIMESTAMP",
                            default_value_expression="CURRENT_TIMESTAMP()"),
        ]
        tbl = _bq.Table(_full_table(), schema=schema)
        c.create_table(tbl, exists_ok=True)
        log.info("BigQuery table ready: %s", _full_table())
        return True
    except Exception as exc:
        log.warning("BigQuery setup failed (will use SQLite fallback): %s", exc)
        return False


def insert(rows: list[dict]) -> bool:
    """Stream-insert rows into BigQuery corpus table."""
    c = _client()
    if not c or not rows:
        return False
    try:
        errors = c.insert_rows_json(_full_table(), rows)
        if errors:
            log.warning("BigQuery insert errors: %s", errors)
        return len(errors) == 0
    except Exception as exc:
        log.warning("BigQuery insert failed: %s", exc)
        return False


def search(clause_type: str, limit: int = 10) -> list[dict]:
    """Full-text search by clause_type in BigQuery. Returns [] on failure."""
    c = _client()
    if not c:
        return []
    try:
        query = f"""
            SELECT id, source, clause_type, text, metadata
            FROM `{_full_table()}`
            WHERE clause_type LIKE @clause_type
            LIMIT @limit
        """
        job_config = _bq.QueryJobConfig(query_parameters=[
            _bq.ScalarQueryParameter("clause_type", "STRING", f"%{clause_type}%"),
            _bq.ScalarQueryParameter("limit",       "INT64",  limit),
        ])
        rows = c.query(query, job_config=job_config).result()
        return [dict(r) for r in rows]
    except Exception as exc:
        log.warning("BigQuery search failed: %s", exc)
        return []


def active() -> bool:
    """True if BigQuery is installed and GCP_PROJECT is configured."""
    return _BQ_OK and bool(config.GCP_PROJECT)
