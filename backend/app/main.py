import logging
import traceback

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest
from slowapi.errors import RateLimitExceeded
from slowapi.middleware import SlowAPIMiddleware

from app.api.routes import admin, analytics, auth, chat, health, meetings, oauth
from app.core.config import get_settings
from app.core.logging_config import configure_logging
from app.core.metrics import PrometheusMiddleware
from app.core.rate_limit import limiter
from app.core.tracing import configure_tracing

settings = get_settings()

configure_logging(settings.LOG_LEVEL)
logger = logging.getLogger("meeting_platform")


def create_app() -> FastAPI:
    app = FastAPI(
        title=settings.PROJECT_NAME,
        version="0.1.0",
        docs_url="/docs" if settings.ENVIRONMENT != "production" else None,
        redoc_url="/redoc" if settings.ENVIRONMENT != "production" else None,
    )

    configure_tracing(app, service_name="meeting-platform-api")

    app.state.limiter = limiter

    @app.exception_handler(RateLimitExceeded)
    async def rate_limit_handler(request: Request, exc: RateLimitExceeded) -> JSONResponse:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            content={"detail": "Too many requests. Please try again later."},
        )

    app.add_middleware(SlowAPIMiddleware)
    app.add_middleware(PrometheusMiddleware)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "Unhandled exception on %s %s",
            request.method,
            request.url.path,
            extra={"method": request.method, "path": request.url.path},
        )
        # TEMPORARY DEBUG AID (demo/staging only -- never do this with
        # ENVIRONMENT=production): Render's basic log viewer makes it very
        # hard to locate a single exception's traceback among the
        # OpenTelemetry span noise. Since this deployment is not yet
        # marked production, surface the real exception type/message/
        # traceback directly in the JSON response so it shows up in
        # DevTools -> Network -> Response, no log-hunting required.
        # Remove this block (or gate it behind a dedicated DEBUG flag)
        # before treating this as a production deployment.
        if settings.ENVIRONMENT != "production":
            content = {
                "detail": "An internal error occurred.",
                "debug_exception_type": type(exc).__name__,
                "debug_exception_message": str(exc),
                "debug_traceback": traceback.format_exc(),
            }
        else:
            content = {"detail": "An internal error occurred."}

        response = JSONResponse(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            content=content,
        )
        # @app.exception_handler(Exception) is served by Starlette's
        # ServerErrorMiddleware, which sits OUTSIDE every middleware added
        # via app.add_middleware() -- including CORSMiddleware above. That
        # means a genuine 500 never passes back through CORSMiddleware, so
        # the browser never sees an Access-Control-Allow-Origin header on
        # it and reports a misleading CORS/"Failed to fetch" error instead
        # of surfacing the real 500 -- exactly what masked this bug when
        # the upload endpoint crashed. Attach the header manually here,
        # same allowlist logic CORSMiddleware itself uses, so real errors
        # are visible to the frontend instead of being indistinguishable
        # from an actual CORS block.
        origin = request.headers.get("origin")
        if origin and origin in settings.CORS_ORIGINS:
            response.headers["Access-Control-Allow-Origin"] = origin
            response.headers["Access-Control-Allow-Credentials"] = "true"
        return response

    @app.get("/health", tags=["health"])
    async def health_root() -> dict:
        # Kept for backwards compatibility / simple uptime checks.
        # See /health/live vs /health/ready for the distinction that
        # actually matters for k8s liveness/readiness probes.
        return {"status": "ok"}

    @app.get("/metrics", tags=["observability"])
    async def metrics() -> Response:
        return Response(content=generate_latest(), media_type=CONTENT_TYPE_LATEST)

    app.include_router(auth.router, prefix=settings.API_V1_PREFIX)
    app.include_router(oauth.router, prefix=settings.API_V1_PREFIX)
    app.include_router(meetings.router, prefix=settings.API_V1_PREFIX)
    app.include_router(chat.router, prefix=settings.API_V1_PREFIX)
    app.include_router(analytics.router, prefix=settings.API_V1_PREFIX)
    app.include_router(admin.router, prefix=settings.API_V1_PREFIX)
    app.include_router(health.router, prefix=settings.API_V1_PREFIX)

    return app


app = create_app()