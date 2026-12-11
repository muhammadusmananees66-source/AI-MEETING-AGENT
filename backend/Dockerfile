FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    libpq-dev gcc curl \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY alembic ./alembic
COPY alembic.ini .
COPY docker-entrypoint.sh .
RUN chmod +x docker-entrypoint.sh

RUN useradd --create-home appuser && chown -R appuser:appuser /app
USER appuser

# Render (and most PaaS targets) assign the port at runtime via $PORT;
# 8000 is only the local/default fallback used by docker-compose.
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
    CMD curl -f "http://localhost:${PORT:-8000}/health" || exit 1

# Runs migrations then starts uvicorn on $PORT. The worker service
# overrides this whole command (see render.yaml) with its own celery
# invocation, so it never runs migrations itself.
CMD ["./docker-entrypoint.sh"]
