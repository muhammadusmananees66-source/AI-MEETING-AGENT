"""
Async SQLAlchemy engine/session setup and declarative base.
"""

from collections.abc import AsyncGenerator

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings

settings = get_settings()

# asyncpg does not read sslmode/channel_binding from the connection URL the
# way psycopg2 does -- SQLAlchemy passes unrecognized query params straight
# through as raw kwargs to asyncpg.connect(), which raises TypeError on
# them. Neon (and most managed Postgres) requires SSL on every connection
# regardless, so it has to be requested explicitly via connect_args instead
# of the URL when the driver is asyncpg. Left empty for sqlite (local/test)
# and any non-asyncpg URL, where this parameter doesn't apply.
_connect_args = {"ssl": "require"} if "+asyncpg" in str(settings.DATABASE_URL) else {}

engine = create_async_engine(
    str(settings.DATABASE_URL),
    echo=False,
    pool_pre_ping=True,
    future=True,
    connect_args=_connect_args,
)

AsyncSessionLocal = async_sessionmaker(
    bind=engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


class Base(DeclarativeBase):
    pass


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a request-scoped DB session."""
    async with AsyncSessionLocal() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise


def build_scoped_engine_and_sessionmaker():
    """Create a brand-new engine + sessionmaker pair, independent of the
    module-level `engine`/`AsyncSessionLocal` above.

    Why this exists: asyncpg connections (and the asyncio Futures/locks
    SQLAlchemy's async connection pool wraps around them) are bound to
    whichever event loop was running when the connection was first
    opened. The module-level `engine` above is a process-wide singleton
    whose pool gets bound to the FastAPI/uvicorn request loop the first
    time a route uses it.

    `app.workers.tasks` runs its pipeline on a *different* event loop
    when CELERY_TASK_ALWAYS_EAGER is True (see `run_async` in tasks.py,
    which spins up a dedicated thread + loop so eager-mode Celery tasks
    don't try to nest inside the request's already-running loop). If
    that task then reused the shared `engine`, SQLAlchemy would hand it
    a connection/Future created on the *original* loop, and asyncpg
    raises `Future ... attached to a different loop`.

    The fix is for any code that runs on its own loop/thread (right now,
    only the Celery task pipeline) to build and use its own engine for
    the lifetime of that one execution, then dispose it -- cheap for a
    single background task, and it keeps every connection correctly
    scoped to the loop that actually uses it.
    """
    local_settings = get_settings()
    connect_args = {"ssl": "require"} if "+asyncpg" in str(local_settings.DATABASE_URL) else {}
    scoped_engine = create_async_engine(
        str(local_settings.DATABASE_URL),
        echo=False,
        pool_pre_ping=True,
        future=True,
        connect_args=connect_args,
    )
    scoped_session_factory = async_sessionmaker(
        bind=scoped_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )
    return scoped_engine, scoped_session_factory