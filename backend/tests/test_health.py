import pytest

from app.api.routes import health as health_module


async def test_liveness_always_returns_ok(client):
    response = await client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_root_health_endpoint_still_works(client):
    response = await client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


async def test_readiness_reports_unhealthy_when_dependencies_unreachable(client):
    # In the test environment there's no live Redis/Qdrant, so a real call
    # should honestly report not-ready rather than pretending otherwise.
    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert "database" in body["checks"]
    assert "redis" in body["checks"]
    assert "qdrant" in body["checks"]


async def test_readiness_reports_healthy_when_all_dependencies_reachable(client, monkeypatch):
    async def fake_check_database(db):
        return "database", True

    async def fake_check_redis():
        return "redis", True

    async def fake_check_qdrant():
        return "qdrant", True

    monkeypatch.setattr(health_module, "_check_database", fake_check_database)
    monkeypatch.setattr(health_module, "_check_redis", fake_check_redis)
    monkeypatch.setattr(health_module, "_check_qdrant", fake_check_qdrant)

    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ready"
    assert all(body["checks"].values())


async def test_readiness_reports_partial_failure(client, monkeypatch):
    async def fake_check_database(db):
        return "database", True

    async def fake_check_redis():
        return "redis", False  # Redis down, DB up

    async def fake_check_qdrant():
        return "qdrant", True

    monkeypatch.setattr(health_module, "_check_database", fake_check_database)
    monkeypatch.setattr(health_module, "_check_redis", fake_check_redis)
    monkeypatch.setattr(health_module, "_check_qdrant", fake_check_qdrant)

    response = await client.get("/api/v1/health/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["checks"]["database"] is True
    assert body["checks"]["redis"] is False
