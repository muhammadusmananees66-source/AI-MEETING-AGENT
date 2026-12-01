"""
Liveness vs readiness, the distinction that actually matters for k8s probes:

- /health/live: is the process able to respond at all? Never checks
  dependencies -- if it did, a slow Postgres would make Kubernetes kill and
  restart a perfectly healthy API pod, which makes an outage worse, not
  better.
- /health/ready: are dependencies (DB, Redis, Qdrant) actually reachable
  right now? Used for readiness probes / load balancer target health, where
  taking a pod out of rotation until its dependencies recover is correct.
"""

import asyncio

# from fastapi import APIRouter, Response, status
from fastapi import APIRouter, Depends, Response, status
from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db

router = APIRouter(prefix="/health", tags=["health"])
settings = get_settings()


@router.get("/live")
async def liveness() -> dict:
    return {"status": "ok"}


async def _check_database(db: AsyncSession) -> tuple[str, bool]:
    try:
        await db.execute(text("SELECT 1"))
        return "database", True
    except Exception:  # noqa: BLE001
        return "database", False


async def _check_redis() -> tuple[str, bool]:
    try:
        redis_client = Redis.from_url(str(settings.REDIS_URL), socket_connect_timeout=2)
        await redis_client.ping()
        await redis_client.aclose()
        return "redis", True
    except Exception:  # noqa: BLE001
        return "redis", False


async def _check_qdrant() -> tuple[str, bool]:
    try:
        import httpx

        headers = {"api-key": settings.QDRANT_API_KEY} if settings.QDRANT_API_KEY else {}
        async with httpx.AsyncClient(timeout=2) as client:
            response = await client.get(f"{settings.QDRANT_URL}/readyz", headers=headers)
            return "qdrant", response.status_code == 200
    except Exception:  # noqa: BLE001
        return "qdrant", False


@router.get("/ready")
async def readiness(response: Response, db: AsyncSession = Depends(get_db)) -> dict:
    results = dict(
        await asyncio.gather(
            _check_database(db),
            _check_redis(),
            _check_qdrant(),
        )
    )

    all_healthy = all(results.values())
    response.status_code = (
        status.HTTP_200_OK if all_healthy else status.HTTP_503_SERVICE_UNAVAILABLE
    )

    return {"status": "ready" if all_healthy else "not_ready", "checks": results}
