# AI Meeting Assistant

An AI-powered meeting intelligence platform: upload a meeting recording, get a transcript, an executive summary, and structured intelligence (decisions, action items, risks, open questions) extracted by a multi-agent LLM pipeline.

> **Status:** Backend API, authentication, database, CI/CD, and Docker Compose stack are implemented and verified (see [Testing](#testing) and [CI/CD](#cicd) below). A Streamlit client (`streamlit_app/`) is included for demoing the product without the Next.js frontend. See [Known Limitations](#known-limitations) for what hasn't been exercised end-to-end yet.

---

## Architecture

```
Streamlit (streamlit_app/)  ──┐
Next.js (frontend/)         ──┼──HTTP──►  FastAPI (backend/app)
                                              │
                    ┌─────────────────────────┼─────────────────────────┐
                    ▼                         ▼                         ▼
              PostgreSQL              S3-compatible storage        Redis + Celery
           (SQLAlchemy/Alembic)            (MinIO/S3)                (worker)
                                                                          │
                                                            ┌─────────────┼─────────────┐
                                                            ▼             ▼             ▼
                                                        Deepgram       OpenAI      LangGraph
                                                         (STT)         (LLM)    (5-agent pipeline)
```

The AI pipeline (`backend/app/agents/`) runs five agents concurrently against a transcript — summarization, decision, action-item, risk, and quality — coordinated via a LangGraph `StateGraph`, then merges their output into structured `MeetingIntelligence`.

## Features

- JWT authentication, OAuth2 (Google/Microsoft), organization-based multi-tenancy
- Meeting upload → Deepgram transcription → 5-agent LLM analysis → structured intelligence
- GitHub/Jira sync (turns action items into real issues)
- RAG-backed chat over meeting history (Qdrant + sentence-transformers)
- Analytics overview, audit log, admin user management
- Prometheus metrics + OpenTelemetry tracing
- `/health` (liveness) and `/ready` (real dependency checks — DB/Redis/Qdrant, not just "env var present")

## Technology Stack

**Backend:** FastAPI, SQLAlchemy 2.0 (async), Alembic, PostgreSQL, Celery + Redis, LangGraph, OpenAI, Deepgram, Qdrant
**Frontend:** Next.js 15 (`frontend/`), Streamlit (`streamlit_app/`)
**Infra:** Docker Compose, GitHub Actions

## Local Setup

### Prerequisites
- Python 3.12, Node 20, Docker + Docker Compose

### Backend
```bash
cd backend
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env   # fill in real values — see Environment Variables below
alembic upgrade head
uvicorn app.main:app --reload
```
API docs: http://localhost:8000/docs

### Frontend (Next.js)
```bash
cd frontend
npm install
npm run dev
```

### Streamlit client
```bash
cd streamlit_app
pip install -r requirements.txt
export API_BASE_URL=http://localhost:8000/api/v1
streamlit run app.py
```

## Environment Variables

All variables and their purpose are documented in [`backend/.env.example`](backend/.env.example) — copy it to `.env` and fill in real values. Never commit the real `.env` file (already covered by `.gitignore`).

Required for core functionality: `JWT_SECRET_KEY`, `DATABASE_URL`. Required for the full AI pipeline: `DEEPGRAM_API_KEY`, `OPENAI_API_KEY`, `S3_ACCESS_KEY`/`S3_SECRET_KEY`. Everything else (OAuth, GitHub/Jira sync, Slack notifications, OTEL export) is optional and degrades gracefully when unset.

## Docker

```bash
docker compose up --build
```
Brings up: `postgres`, `redis`, `minio`, `qdrant`, `api`, `worker`, `frontend`, `prometheus`, `grafana`. Requires a populated `.env` at the repo root (or per-service env, per `docker-compose.yml`) for the API/worker to fully start.

## Testing

```bash
cd backend
pytest -q --ignore=tests/load
```
Verified result (this environment, SQLite, mocked provider keys): **182 passed, 0 failed.** External providers (OpenAI, Deepgram) are mocked in unit/integration tests — ordinary `pytest` runs cost **$0** in API credits.

The LLM quality evaluation (`app/evaluation/run_eval.py`) makes real, billed OpenAI calls against a small golden dataset and is intentionally **not** run on every commit — see CI/CD below.

## CI/CD

GitHub Actions (`.github/workflows/ci.yml`) runs on every push/PR:
- `backend-lint-and-test` — ruff, bandit, pip-audit, pytest+coverage (mocked providers, $0 cost)
- `frontend-build` — Next.js production build
- `docker-build` — builds both backend and frontend images
- `load-test-smoke` — runs the Locust scenarios against a real running instance (harness validation, not a real load test — see comments in `ci.yml`)
- `eval-quality-gate` — **nightly/manual only**, not per-push, since it makes real billed OpenAI calls (requires `OPENAI_API_KEY` repo secret with billing configured)

## Demo Mode

Not yet implemented. Section 13 of the original engineering spec calls for a preloaded-transcript demo mode so a client can experience the product without live provider calls — tracked as a known limitation below.

## Security

- JWT auth, bcrypt password hashing, organization-scoped queries enforced at the ORM level (verified: cross-org meeting access returns 404, not 403, to avoid leaking existence)
- Rate limiting (`slowapi`) on auth endpoints
- Upload validation: content-type allowlist, size limit, no raw filename used as storage path
- Secrets via environment variables / GitHub Secrets only — never committed

## Cost Control

- Unit/integration tests use mocked LLM responses — $0 per CI run
- LLM quality evaluation is nightly/manual, not per-commit
- See `app/core/config.py` for `OPENAI_MODEL` — set to a cost-appropriate model per environment

## Known Limitations

- **Streamlit client (`streamlit_app/`)** is newly added and has been verified end-to-end for auth (register → login → me) against a live backend in a sandboxed environment with SQLite. Upload, processing-status polling, and dashboard views are implemented against the real API contract but have **not** been exercised against real S3/MinIO storage, Deepgram, or OpenAI — that requires `docker compose up` with real provider credentials, which hasn't been run yet.
- **No public deployment exists yet.** No live demo URL — see Deployment section below.
- **Demo Mode** (precomputed transcript/results, Section 13 of the original spec) is not implemented.
- RAG (`app/rag/`) requires `sentence-transformers` (pulls in PyTorch) — a heavy dependency for the feature it supports; worth revisiting as a lazy import so the rest of the API doesn't require it to start.
- `infra/kubernetes` and `infra/terraform` exist in the repo but are unused by the current Docker Compose / GitHub Actions setup — flagged for review, not yet audited in depth.

## Deployment

**Not deployed.** Recommended low-cost path once ready: Render or Railway for the FastAPI backend + Celery worker, managed Postgres, Streamlit Community Cloud for `streamlit_app/`. No URLs exist yet — this section will be updated with real, verified links only after an actual deployment and manual verification of `/health`, `/ready`, and `/docs` on the live URL.

## License

See [LICENSE](LICENSE).
