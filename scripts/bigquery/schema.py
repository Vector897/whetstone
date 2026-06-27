"""BigQuery table schemas for the legal corpus."""
from __future__ import annotations

from google.cloud import bigquery

CASES_SCHEMA = [
    bigquery.SchemaField("case_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("jurisdiction", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("court", "STRING"),
    bigquery.SchemaField("title", "STRING"),
    bigquery.SchemaField("decided_date", "DATE"),
    bigquery.SchemaField("outcome", "STRING"),
    bigquery.SchemaField("has_oral_argument", "BOOL"),
    bigquery.SchemaField("source_url", "STRING"),
    bigquery.SchemaField("source", "STRING"),
    bigquery.SchemaField("loaded_at", "TIMESTAMP"),
]

UTTERANCES_SCHEMA = [
    bigquery.SchemaField("utterance_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("case_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("conversation_id", "STRING"),
    bigquery.SchemaField("turn_index", "INT64"),
    bigquery.SchemaField("speaker_id", "STRING"),
    bigquery.SchemaField("speaker_role", "STRING"),
    bigquery.SchemaField("side", "STRING"),
    bigquery.SchemaField("text", "STRING"),
    bigquery.SchemaField("reply_to_id", "STRING"),
    bigquery.SchemaField("timestamp_sec", "FLOAT64"),
    bigquery.SchemaField("source", "STRING"),
    bigquery.SchemaField("loaded_at", "TIMESTAMP"),
]

LEGAL_TEXTS_SCHEMA = [
    bigquery.SchemaField("doc_id", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("case_id", "STRING"),
    bigquery.SchemaField("jurisdiction", "STRING", mode="REQUIRED"),
    bigquery.SchemaField("doc_type", "STRING"),
    bigquery.SchemaField("celex_or_citation", "STRING"),
    bigquery.SchemaField("title", "STRING"),
    bigquery.SchemaField("text", "STRING"),
    bigquery.SchemaField("language", "STRING"),
    bigquery.SchemaField("court", "STRING"),
    bigquery.SchemaField("published_date", "DATE"),
    bigquery.SchemaField("source_url", "STRING"),
    bigquery.SchemaField("source", "STRING"),
    bigquery.SchemaField("loaded_at", "TIMESTAMP"),
]

TABLES = {
    "cases": CASES_SCHEMA,
    "utterances": UTTERANCES_SCHEMA,
    "legal_texts": LEGAL_TEXTS_SCHEMA,
}
