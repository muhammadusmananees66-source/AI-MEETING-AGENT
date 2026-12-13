# Deploying to Render

This repo includes a `render.yaml` Blueprint that provisions everything
Render can host natively:

| Service | Type | Notes |
|---|---|---|
| `meeting-platform-api` | Web (Docker) | FastAPI. Runs `alembic upgrade head` on every boot, then starts uvicorn on Render's `$PORT`. On a free workspace, also runs the Celery worker as a second process in the same container (see below). |
| `meeting-platform-frontend` | Web (Docker) | Next.js. |
| `meeting-platform-db` | Postgres | Free plan by default — bump this before real usage. |
| `meeting-platform-redis` | Redis (Key Value) | Celery broker/result backend. |

## Why there's no separate worker service

A completely free Render workspace can only create **Web Services** (and
static sites) via Blueprint — background workers, private services, and
cron jobs all require the workspace itself to be on a paid plan, regardless
of what compute plan you'd put the individual service on. Trying to create
a `worker`-type service on a free workspace fails with *"service type is
not available for this plan."*

So `render.yaml` sets `RUN_WORKER_INLINE: "true"` on the API service, and
`backend/docker-entrypoint.sh` runs the Celery worker as a second process
alongside uvicorn in that same container when that flag is set. It's not
how you'd want to run this in real production — the web process and the
worker compete for the same container's CPU/memory, and a spun-down free
API means queued jobs wait until the next request wakes it up — but it's
what makes a genuinely free deploy possible at all.

**Once your workspace is on a paid plan**, split it back into a proper
separate worker service by adding this to `render.yaml` (as its own list
item under `services:`) and setting `RUN_WORKER_INLINE: "false"` on the
API service:

```yaml
  - type: worker
    name: meeting-platform-worker
    runtime: docker
    dockerContext: ./backend
    dockerfilePath: ./backend/Dockerfile
    dockerCommand: celery -A app.workers.celery_app worker --loglevel=info --concurrency=2
    plan: free  # or a paid plan
    envVars:
      - key: RUN_MIGRATIONS
        value: "false"  # the API's entrypoint already migrates
      - key: JWT_SECRET_KEY
        fromService:
          type: web
          name: meeting-platform-api
          envVarKey: JWT_SECRET_KEY
      - key: DATABASE_URL
        fromDatabase:
          name: meeting-platform-db
          property: connectionString
      - key: REDIS_URL
        fromService:
          type: keyvalue
          name: meeting-platform-redis
          property: connectionString
      - key: CELERY_BROKER_URL
        fromService:
          type: keyvalue
          name: meeting-platform-redis
          property: connectionString
      - key: CELERY_RESULT_BACKEND
        fromService:
          type: keyvalue
          name: meeting-platform-redis
          property: connectionString
      # ...plus the same TRANSCRIPTION_PROVIDER / OPENAI_API_KEY / S3_* /
      # QDRANT_* / integration env vars as the API service.
```


Two things this app needs are **not** Render-managed services and have to be
created elsewhere first. The app boots and most of it works without them —
uploading/transcribing a meeting and the cross-meeting "ask" chat are the
only features that need them:

- **Object storage** for uploaded audio — any S3-compatible bucket (AWS S3,
  Backblaze B2, Cloudflare R2). The app already speaks the S3 API via
  `boto3` (`S3_ENDPOINT_URL` / `S3_ACCESS_KEY` / `S3_SECRET_KEY` /
  `S3_BUCKET_NAME`), so any of these works without code changes.
- **Qdrant**, for the vector index behind cross-meeting search —
  [Qdrant Cloud](https://cloud.qdrant.io) has a free 1GB cluster that's
  enough to start.

## Steps

1. **Push this repo to GitHub** (Render deploys from a repo, not a zip).

2. **Create the external services first** so you have their credentials
   ready:
   - An S3 bucket + access key/secret (or Backblaze/R2 equivalent).
   - A Qdrant Cloud cluster → copy its URL and API key.
   - (Optional) A Deepgram API key for transcription, an OpenAI API key for
     summarization/action items — both are required for the actual meeting
     processing pipeline to do anything; without them meetings will upload
     but fail during processing.

3. **In the Render dashboard**: New → Blueprint → select this repo. Render
   reads `render.yaml` and lists every service it's about to create.

4. **Fill in the prompted environment variables** (everything marked
   `sync: false` in `render.yaml`) — at minimum:
   - `S3_ENDPOINT_URL`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`
   - `QDRANT_URL`, `QDRANT_API_KEY`
   - `DEEPGRAM_API_KEY`, `OPENAI_API_KEY`
   - `APP_BASE_URL` — set this to the frontend's Render URL once you know
     it (Render shows it before first deploy, e.g.
     `https://meeting-platform-frontend.onrender.com`)
   - `CORS_ORIGINS` — a JSON array containing that same frontend URL, e.g.
     `["https://meeting-platform-frontend.onrender.com"]`

   `JWT_SECRET_KEY` is generated automatically — you don't need to set it.

5. **Fix the frontend's build arg after the API's URL is known.** The
   frontend bakes `NEXT_PUBLIC_API_BASE_URL` into its JS bundle at *build*
   time (not read at runtime), so `render.yaml` points it at
   `https://meeting-platform-api.onrender.com/api/v1` by default. If Render
   assigns your API service a different hostname, update
   `dockerBuildArgs.NEXT_PUBLIC_API_BASE_URL` in `render.yaml` (or override
   it in the frontend service's environment settings) to match, then
   trigger a manual redeploy of the frontend — an env var change alone
   won't retroactively fix an already-built bundle.

6. **Deploy.** Watch the API service's logs for the migration step
   (`Running database migrations (alembic upgrade head)...`) — that's your
   confirmation the database schema was created. Then check
   `https://<api-url>/health` (should return `{"status": "ok"}`) and
   `https://<api-url>/health/ready` (checks Postgres, Redis, and Qdrant —
   expect Qdrant to show unhealthy until you've configured it).

7. **OAuth (optional).** If you want Google/Microsoft sign-in, create OAuth
   apps with each provider, set their redirect URIs to
   `https://<api-url>/api/v1/auth/oauth/{google,microsoft}/callback`, and
   fill in the corresponding `GOOGLE_*` / `MICROSOFT_*` variables. Leave
   them blank to just disable those buttons — email/password login still
   works.

## Notes on plan sizing

- The API image installs a CPU-only PyTorch build for `sentence-transformers`
  (used for embeddings) — it's a large image, and the free/starter instance
  plans may be slow on cold start. Bump to a bigger instance if builds or
  first-request latency are a problem.
- The default Postgres and Redis plans in `render.yaml` are Render's free
  tiers, meant to get you running quickly. Move to paid plans before
  putting real user data through this.
- Only one process should ever run `alembic upgrade head` per deploy. On
  the free-tier setup here, that's the API's entrypoint. If you split the
  worker back into its own service later (see above), set
  `RUN_MIGRATIONS=false` on it — its `dockerCommand` bypasses the
  entrypoint script anyway, but the flag is there as a second guard against
  two processes racing to migrate the same database.

## Streamlit app

`streamlit_app/` is a separate, optional client (not part of the Blueprint).
It talks to the same API over HTTP. Deploy it separately on
[Streamlit Community Cloud](https://streamlit.io/cloud) or as its own
Render web service if you want it; point its API client at the same
`https://<api-url>/api/v1` base URL.