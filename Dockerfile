FROM python:3.13-slim

WORKDIR /app

# Install Python dependencies
COPY backend/requirements.txt requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Optional: Presidio NLP model (non-fatal if it fails)
RUN python -m spacy download en_core_web_sm 2>/dev/null || true

# Copy application source
COPY . .

# Cloud Run injects PORT; default 8080
ENV PORT=8080
EXPOSE 8080

CMD exec uvicorn app.main:app --app-dir backend --host 0.0.0.0 --port ${PORT}
