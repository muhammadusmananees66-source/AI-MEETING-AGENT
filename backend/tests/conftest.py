import os
import uuid
from io import BytesIO

os.environ.setdefault("JWT_SECRET_KEY", "test-secret-key-not-for-production-use-only")
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///:memory:")
os.environ.setdefault("DEEPGRAM_API_KEY", "test-deepgram-key")
os.environ.setdefault("OPENAI_API_KEY", "test-openai-key")
os.environ.setdefault("GOOGLE_CLIENT_ID", "test-google-client-id")
os.environ.setdefault("GOOGLE_CLIENT_SECRET", "test-google-client-secret")
os.environ.setdefault("MICROSOFT_CLIENT_ID", "test-microsoft-client-id")
os.environ.setdefault("MICROSOFT_CLIENT_SECRET", "test-microsoft-client-secret")
os.environ.setdefault("GITHUB_TOKEN", "test-github-token")
os.environ.setdefault("JIRA_BASE_URL", "https://test.atlassian.net")
os.environ.setdefault("JIRA_EMAIL", "test-bot@example.com")
os.environ.setdefault("JIRA_API_TOKEN", "test-jira-token")

import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import StaticPool

from app.api.routes.meetings import get_task_dispatcher
from app.core.database import Base, get_db
from app.core.rate_limit import limiter  # added now
from app.main import app
from app.services.storage import get_storage_service


@pytest.fixture(autouse=True)  # added now
def _reset_rate_limiter():
    limiter.reset()
    yield


@pytest_asyncio.fixture
async def db_engine():
    engine = create_async_engine(
        "sqlite+aiosqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    yield engine
    await engine.dispose()


@pytest_asyncio.fixture
async def db_session(db_engine) -> AsyncSession:
    session_factory = async_sessionmaker(bind=db_engine, expire_on_commit=False)
    async with session_factory() as session:
        yield session


class FakeStorageService:
    """In-memory stand-in for StorageService — no MinIO/S3 required in tests."""

    def __init__(self) -> None:
        self._store: dict[str, bytes] = {}
        self._content_types: dict[str, str] = {}

    def upload_audio(self, file_obj, content_type: str, organization_id: str) -> str:
        key = f"org/{organization_id}/audio/{uuid.uuid4()}"
        self._store[key] = file_obj.read()
        self._content_types[key] = content_type
        return key

    def get_content_type(self, key: str) -> str | None:
        return self._content_types.get(key)

    def download_to_path(self, key: str, dest_path: str) -> None:
        with open(dest_path, "wb") as f:
            f.write(self._store.get(key, b""))

    def get_presigned_url(self, key: str, expires_in: int = 3600) -> str:
        return f"https://fake-storage.local/{key}"

    def delete_object(self, key: str) -> None:
        self._store.pop(key, None)


class FakeTaskDispatcher:
    """Records dispatched meeting IDs instead of hitting a real Celery broker."""

    def __init__(self) -> None:
        self.dispatched: list[str] = []
        self.reprocessed: list[str] = []

    def __call__(self, meeting_id: str, reprocess: bool = False) -> None:
        (self.reprocessed if reprocess else self.dispatched).append(meeting_id)


# @pytest_asyncio.fixture
# async def test_app(db_session):
#     fake_storage = FakeStorageService()
#     fake_dispatcher = FakeTaskDispatcher()

#     async def _get_db_override():
#         yield db_session

#     app.dependency_overrides[get_db] = _get_db_override
#     app.dependency_overrides[get_storage_service] = lambda: fake_storage
#     app.dependency_overrides[get_task_dispatcher] = lambda: fake_dispatcher

#     yield app, fake_storage, fake_dispatcher

#     app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def test_app(db_engine):
    fake_storage = FakeStorageService()
    fake_dispatcher = FakeTaskDispatcher()

    session_factory = async_sessionmaker(
        bind=db_engine,
        class_=AsyncSession,
        expire_on_commit=False,
        autoflush=False,
    )

    async def _get_db_override():
        async with session_factory() as session:
            try:
                yield session
            except Exception:
                await session.rollback()
                raise

    app.dependency_overrides[get_db] = _get_db_override
    app.dependency_overrides[get_storage_service] = lambda: fake_storage
    app.dependency_overrides[get_task_dispatcher] = lambda: fake_dispatcher

    yield app, fake_storage, fake_dispatcher

    app.dependency_overrides.clear()


@pytest_asyncio.fixture
async def client(test_app):
    app_instance, _, _ = test_app
    transport = ASGITransport(app=app_instance)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest_asyncio.fixture
async def registered_user(client):
    payload = {
        "email": "founder@example.com",
        "password": "supersecret123",
        "full_name": "Ada Founder",
        "organization_name": "Acme Corp",
    }
    response = await client.post("/api/v1/auth/register", json=payload)
    assert response.status_code == 201
    return payload, response.json()


@pytest_asyncio.fixture
async def auth_headers(client, registered_user):
    payload, _ = registered_user
    response = await client.post(
        "/api/v1/auth/login",
        data={"username": payload["email"], "password": payload["password"]},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture
def sample_audio_file():
    return BytesIO(b"fake-mp3-bytes-for-testing"), "meeting.mp3", "audio/mpeg"
