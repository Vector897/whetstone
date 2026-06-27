# ⚔️ Whetstone — Legal Training Dojo

> **Cambridge Hack the Law 2026** · Legora Challenge: *The Sparring Room*

![Whetstone Demo](frontend/demo.png)

A flight simulator for junior lawyers. Three AI-driven arenas where the opponent does NOT fold just because you sound confident.

---

## What It Does

Junior lawyers learn by doing — but real clients are expensive mistakes. Whetstone gives them infinite reps against an AI adversary that:

- Guards a **hidden reservation value** it will not reveal
- Blocks unearned concessions via a **concession gate** (independent referee LLM)
- Adapts difficulty to your historical performance (Beginner → Standard → Advanced)
- Scores every response with an **evidence-anchored rubric** — every verdict cites the exact turn and quote

---

## Three Arenas

| Arena | AI Role | Legal Focus |
|---|---|---|
| ⚖️ **Negotiation Table** | Opposing Counsel | UK M&A indemnity cap / SaaS liability cap (English law) |
| 🔥 **Hot Seat** | Senior Partner | GDPR Article 33 — breach notification to ICO |
| 🗣️ **Difficult Client** | Hostile Client | CDPA 1988 s.11(1) — commissioned works & IP ownership |

---

## Features

- **Intro Animation** — branded video splash screen on load, Skip › button, graceful fallback if video unavailable
- **3 Personas** — Hardball / Slippery / Stone Wall, each with distinct pressure tactics
- **Adaptive Difficulty** — Level 1–3 auto-set from score history
- **Voice Mode** — Web Speech API, `lang='en-GB'`, mic button in chat
- **Turning-Point Replay** — see the exact exchange where the round turned, with a stronger-play suggestion
- **PII Redaction** — Microsoft Presidio + regex fallback, human-in-the-loop approve/reject UI
- **Legal Corpus** — SEC EDGAR full-text search + CUAD dataset + EU Cellar API (GDPR, IP Directive)
- **Red/Blue Team Debate** — two AI lawyers debate; you identify the planted flaw
- **Progress Dashboard** — radial charts, sparklines, streak counter, coaching notes

---

## Tech Stack

```
Frontend    React 18 (CDN) · Tailwind CSS · Web Speech API
Backend     FastAPI · Python 3.13 · SQLite (WAL mode)
AI Models   Claude Sonnet 4.6 (adversary) — OpenRouter
            Gemini 2.0 Flash (judge/scoring) — Vertex AI (GCP)
Data        SEC EDGAR EFTS · CUAD (HuggingFace) · EU Cellar SPARQL API
Safety      Microsoft Presidio PII redaction
Deployment  Google Cloud Run (europe-west2) · BigQuery corpus table
```

---

## Run Locally

```bash
git clone https://github.com/Vector897/whetstone
cd whetstone

# Create venv and install dependencies
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r backend/requirements.txt

# Configure API keys
copy .env.example .env
# Edit .env: set OPENROUTER_API_KEY

# Start server (frontend + backend in one)
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
# Open: http://localhost:8000
```

---

## Deploy to Google Cloud Run

```bash
# From D:\Whetstone — run from project root to avoid WinError 1920
cd D:\Whetstone
gcloud config set project whetstone-500713
gcloud run deploy whetstone \
  --source . --port 8080 --allow-unauthenticated \
  --region europe-west2 \
  --set-env-vars="OPENROUTER_API_KEY=YOUR_KEY,GCP_PROJECT=whetstone-500713,VERTEX_LOCATION=europe-west2"
```

---

## Hackathon Compliance

| Requirement | Status |
|---|---|
| MUST 1 — Real legal scenario (UK IP + Data Privacy) | ✅ GDPR Art 33 · CDPA 1988 · English law M&A |
| MUST 2 — AI as adversary, not assistant | ✅ Hidden reservation value · concession gate referee |
| MUST 3 — Objective scoring with specific feedback | ✅ 5-dimension analytic rubric, evidence-anchored per turn |
| BONUS — Custom UI | ✅ Dark dojo theme, fixed sidebar |
| BONUS — Persona selector | ✅ Hardball / Slippery / Stone Wall |
| BONUS — Adaptive difficulty | ✅ 3 levels computed from score history |
| BONUS — Progress tracking | ✅ SQLite persistent, radial charts + sparklines |
| BONUS — Replay turning point | ✅ Modal with transcript + stronger-play coaching |
| BONUS — Voice mode | ✅ Web Speech API, en-GB |
| BONUS — Intro animation | ✅ Video splash screen with Skip › fallback |
| GCP — Cloud Run deployment | ✅ `europe-west2`, public URL |
| GCP — Vertex AI Gemini 2.0 Flash | ✅ Judge / scoring / referee calls |
| GCP — BigQuery corpus | ✅ `whetstone.corpus` table (SEC EDGAR + CUAD clauses) |

---

*Cambridge Hack the Law 2026 · Team Whetstone*
