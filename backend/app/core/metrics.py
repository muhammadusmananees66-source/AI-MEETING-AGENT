"""
Prometheus metrics.

Two kinds are tracked:
1. Generic HTTP metrics (request count/latency by route+method+status),
   collected by `PrometheusMiddleware` for every request automatically.
2. Business metrics specific to this platform (meetings processed, agent
   failures, transcription duration) -- these are the numbers that would
   actually tell you something is wrong in production beyond "HTTP 500s
   went up", so they're recorded directly at the call sites in the Celery
   pipeline rather than only inferred from HTTP traffic.
"""

import time

from prometheus_client import Counter, Histogram
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

# --- HTTP-level metrics ---
HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path_template", "status_code"],
)
HTTP_REQUEST_DURATION_SECONDS = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency",
    ["method", "path_template"],
)

# --- Business metrics ---
MEETINGS_PROCESSED_TOTAL = Counter(
    "meetings_processed_total",
    "Meetings that finished the processing pipeline",
    ["status"],  # completed | failed
)
TRANSCRIPTION_DURATION_SECONDS = Histogram(
    "transcription_duration_seconds",
    "Time spent in the transcription provider call",
    ["provider"],
)
AGENT_RUN_DURATION_SECONDS = Histogram(
    "agent_run_duration_seconds",
    "Time spent running a single meeting-intelligence agent",
    ["agent_name"],
)
AGENT_FAILURES_TOTAL = Counter(
    "agent_failures_total",
    "Agent runs that failed after retries (recorded into agent_errors)",
    ["agent_name"],
)
AGENT_TOKENS_TOTAL = Counter(
    "agent_tokens_total",
    "Total LLM tokens consumed per agent (prompt + completion) -- the basis for cost tracking",
    ["agent_name"],
)


class PrometheusMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        start_time = time.perf_counter()
        response = await call_next(request)
        duration = time.perf_counter() - start_time

        # Use the matched route template (e.g. "/meetings/{meeting_id}")
        # rather than the raw path, so metrics aggregate correctly instead
        # of creating one label series per UUID ever seen.
        route = request.scope.get("route")
        path_template = route.path if route else request.url.path

        HTTP_REQUESTS_TOTAL.labels(
            method=request.method, path_template=path_template, status_code=response.status_code
        ).inc()
        HTTP_REQUEST_DURATION_SECONDS.labels(
            method=request.method, path_template=path_template
        ).observe(duration)

        return response
