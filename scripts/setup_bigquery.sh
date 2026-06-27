#!/usr/bin/env bash
# BigQuery one-time setup for Whetstone legal corpus.
# Run from repo root:  bash scripts/setup_bigquery.sh
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
ENV_FILE="$ROOT/.env"
export PATH="/opt/homebrew/bin:/opt/homebrew/share/google-cloud-sdk/bin:${PATH:-}"

echo "=== Whetstone BigQuery Setup ==="
echo ""

if ! command -v gcloud >/dev/null 2>&1; then
  echo "Installing Google Cloud SDK …"
  brew install --cask google-cloud-sdk
  export PATH="/opt/homebrew/bin:/opt/homebrew/share/google-cloud-sdk/bin:$PATH"
fi

echo "Step 1/4 — Google account login (browser will open)"
echo "  Use the same Google account that owns your GCP / Hackathon project."
gcloud auth login

echo ""
echo "Step 2/4 — Application Default Credentials (for Python upload script)"
gcloud auth application-default login

echo ""
echo "Step 3/4 — GCP project"
CURRENT="$(gcloud config get-value project 2>/dev/null || true)"
if [[ -n "$CURRENT" && "$CURRENT" != "(unset)" ]]; then
  read -r -p "Use existing project [$CURRENT]? [Y/n] " USE_CURRENT
  USE_CURRENT="${USE_CURRENT:-Y}"
  if [[ "$USE_CURRENT" =~ ^[Yy]$ ]]; then
    PROJECT_ID="$CURRENT"
  else
    read -r -p "Enter GCP project ID: " PROJECT_ID
  fi
else
  echo "No default project yet."
  read -r -p "Enter GCP project ID (or press Enter to create a new one): " PROJECT_ID
  if [[ -z "$PROJECT_ID" ]]; then
    read -r -p "New project name [whetstone-legal]: " PROJECT_NAME
    PROJECT_NAME="${PROJECT_NAME:-whetstone-legal}"
    PROJECT_ID="$(gcloud projects create "$PROJECT_NAME" --format='value(projectId)' 2>/dev/null || true)"
    if [[ -z "$PROJECT_ID" ]]; then
      read -r -p "Create failed or name taken. Enter existing project ID: " PROJECT_ID
    fi
  fi
fi

gcloud config set project "$PROJECT_ID"
echo "Active project: $PROJECT_ID"

echo ""
echo "Step 4/4 — Enable BigQuery API"
gcloud services enable bigquery.googleapis.com --project="$PROJECT_ID"

# Update .env
touch "$ENV_FILE"
upsert_env() {
  local key="$1" val="$2"
  if grep -q "^${key}=" "$ENV_FILE" 2>/dev/null; then
    if [[ "$(uname)" == "Darwin" ]]; then
      sed -i '' "s|^${key}=.*|${key}=${val}|" "$ENV_FILE"
    else
      sed -i "s|^${key}=.*|${key}=${val}|" "$ENV_FILE"
    fi
  else
    echo "${key}=${val}" >> "$ENV_FILE"
  fi
}

upsert_env "GCP_PROJECT_ID" "$PROJECT_ID"
upsert_env "BQ_DATASET" "whetstone_legal"
upsert_env "BQ_LOCATION" "EU"
upsert_env "SCOTUS_YEAR" "2019"
upsert_env "UK_CASE_LIMIT" "50"
upsert_env "EU_DOC_LIMIT" "20"
# ADC path — leave empty when using gcloud application-default login
upsert_env "GOOGLE_APPLICATION_CREDENTIALS" ""

echo ""
echo "=== Config check ==="
"$ROOT/.venv/bin/python" "$ROOT/scripts/bigquery/check_config.py"

echo ""
read -r -p "Upload staged legal data to BigQuery now? [Y/n] " DO_UPLOAD
DO_UPLOAD="${DO_UPLOAD:-Y}"
if [[ "$DO_UPLOAD" =~ ^[Yy]$ ]]; then
  "$ROOT/.venv/bin/python" "$ROOT/scripts/ingest_legal_to_bigquery.py" --upload-only
fi

echo ""
echo "Done. Query in BigQuery console:"
echo "  https://console.cloud.google.com/bigquery?project=${PROJECT_ID}"
echo "  SELECT jurisdiction, COUNT(*) FROM \`${PROJECT_ID}.whetstone_legal.cases\` GROUP BY 1"
