#!/bin/sh
# Default container entrypoint for the API service.
#
# Render (and most PaaS targets) hand out the listen port via $PORT at
# runtime rather than letting us hardcode it, and a freshly provisioned
# Postgres database has no schema until Alembic has run against it -- so
# both need to happen here rather than being baked into the image.
#
# On a workspace with a paid plan, the Celery worker runs as its own
# `worker`-type service (see render.yaml) that overrides this entire
# command with its own, so it never hits this script and never runs
# migrations itself -- exactly one process should apply migrations per
# deploy.
#
# On a completely free Render workspace, though, the `worker` service type
# isn't available at all (a workspace-level restriction, independent of
# any service's own compute plan) -- so RUN_WORKER_INLINE=true is available
# as a fallback that runs the Celery worker as a second process in this
# same container. It defaults to "false" in render.yaml: this app's
# dependency stack (torch, transformers, langgraph/langchain, qdrant-client)
# is heavy enough that two full copies of it -- one per process -- reliably
# exceed Render's free 512MB instance and get OOM-killed. If you enable it
# anyway (e.g. on a paid, higher-RAM instance), --pool=solo below avoids
# Celery's default prefork behavior of forking additional worker
# subprocesses, which would multiply that same memory cost further.
set -e

if [ "${RUN_MIGRATIONS:-true}" = "true" ]; then
  echo "Running database migrations (alembic upgrade head)..."
  alembic upgrade head
fi

PORT="${PORT:-8000}"

if [ "${RUN_WORKER_INLINE:-false}" = "true" ]; then
  echo "RUN_WORKER_INLINE=true -- starting Celery worker in this container..."
  celery -A app.workers.celery_app worker --loglevel=info --pool=solo &
  CELERY_PID=$!
  echo "Starting uvicorn on 0.0.0.0:${PORT}..."
  uvicorn app.main:app --host 0.0.0.0 --port "${PORT}" &
  UVICORN_PID=$!
  # Poll rather than `wait -n` (a bash-ism not available under /bin/sh's
  # dash on this Debian-based image). If either process dies, kill the
  # other and exit so Render restarts the whole container -- a silently-
  # dead worker next to a healthy web process would otherwise look fine
  # from the outside while jobs quietly stop processing.
  while kill -0 "$CELERY_PID" 2>/dev/null && kill -0 "$UVICORN_PID" 2>/dev/null; do
    sleep 2
  done
  kill "$CELERY_PID" "$UVICORN_PID" 2>/dev/null || true
  exit 1
fi

echo "Starting uvicorn on 0.0.0.0:${PORT}..."
exec uvicorn app.main:app --host 0.0.0.0 --port "${PORT}"