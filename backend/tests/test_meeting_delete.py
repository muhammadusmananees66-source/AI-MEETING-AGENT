import uuid

import pytest
from sqlalchemy import select

from app.models.meeting import Meeting, MeetingStatus
from app.models.user import User, UserRole


@pytest.fixture
def deleted_chunks(monkeypatch):
    """Stands in for the vector database and records which meetings it was
    asked to purge (no Qdrant server needed in tests)."""
    calls: list[str] = []

    async def _fake_delete(meeting_id: str) -> None:
        calls.append(meeting_id)

    monkeypatch.setattr("app.api.routes.meetings.delete_meeting_chunks", _fake_delete)
    return calls


async def _upload(client, headers, sample_audio_file, title="Quarterly Review"):
    file_obj, filename, content_type = sample_audio_file
    response = await client.post(
        "/api/v1/meetings",
        params={"title": title},
        files={"file": (filename, file_obj, content_type)},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


async def test_delete_requires_auth(client):
    response = await client.delete(f"/api/v1/meetings/{uuid.uuid4()}")
    assert response.status_code == 401


async def test_delete_removes_record_audio_and_search_entries(
    client, auth_headers, sample_audio_file, test_app, deleted_chunks
):
    _, fake_storage, _ = test_app
    meeting_id = await _upload(client, auth_headers, sample_audio_file)
    assert len(fake_storage._store) == 1

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json() == {
        "id": meeting_id,
        "audio_deleted": True,
        "search_index_cleaned": True,
    }
    assert fake_storage._store == {}  # the audio file is gone
    assert deleted_chunks == [meeting_id]  # search entries purged
    gone = await client.get(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)
    assert gone.status_code == 404
    listing = await client.get("/api/v1/meetings", headers=auth_headers)
    assert listing.json() == []


async def test_delete_still_succeeds_when_search_index_is_unreachable(
    client, auth_headers, sample_audio_file, monkeypatch
):
    async def _boom(meeting_id: str) -> None:
        raise ConnectionError("vector database down")

    monkeypatch.setattr("app.api.routes.meetings.delete_meeting_chunks", _boom)
    meeting_id = await _upload(client, auth_headers, sample_audio_file)

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["search_index_cleaned"] is False
    gone = await client.get(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)
    assert gone.status_code == 404


async def test_delete_keeps_meeting_if_audio_deletion_fails(
    client, auth_headers, sample_audio_file, test_app, deleted_chunks
):
    _, fake_storage, _ = test_app

    def _boom(key: str) -> None:
        raise RuntimeError("storage unavailable")

    fake_storage.delete_object = _boom
    meeting_id = await _upload(client, auth_headers, sample_audio_file)

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)

    assert response.status_code == 502
    assert deleted_chunks == []  # nothing else was touched
    still_there = await client.get(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)
    assert still_there.status_code == 200


async def test_delete_nonexistent_meeting_returns_404(client, auth_headers, deleted_chunks):
    response = await client.delete(f"/api/v1/meetings/{uuid.uuid4()}", headers=auth_headers)
    assert response.status_code == 404


async def test_cannot_delete_another_organizations_meeting(
    client, auth_headers, sample_audio_file, deleted_chunks
):
    meeting_id = await _upload(client, auth_headers, sample_audio_file)

    other = {
        "email": "b@orgb.com",
        "password": "supersecret123",
        "full_name": "Org B Owner",
        "organization_name": "Org B",
    }
    await client.post("/api/v1/auth/register", json=other)
    login = await client.post(
        "/api/v1/auth/login", data={"username": other["email"], "password": other["password"]}
    )
    headers_b = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=headers_b)

    assert response.status_code == 404
    assert deleted_chunks == []
    still_there = await client.get(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)
    assert still_there.status_code == 200


async def test_plain_member_cannot_delete_someone_elses_meeting(
    client, auth_headers, sample_audio_file, db_session, deleted_chunks
):
    meeting_id = await _upload(client, auth_headers, sample_audio_file)

    colleague = {
        "email": "colleague@example.com",
        "password": "supersecret123",
        "full_name": "Colleague",
        "organization_name": "Acme Corp",  # same organization as the uploader
    }
    await client.post("/api/v1/auth/register", json=colleague)
    user = (
        await db_session.execute(select(User).where(User.email == colleague["email"]))
    ).scalar_one()
    user.role = UserRole.MEMBER
    await db_session.commit()
    login = await client.post(
        "/api/v1/auth/login",
        data={"username": colleague["email"], "password": colleague["password"]},
    )
    member_headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=member_headers)

    assert response.status_code == 403
    assert deleted_chunks == []


async def test_cannot_delete_a_meeting_that_is_being_processed(
    client, auth_headers, sample_audio_file, db_session, deleted_chunks
):
    meeting_id = await _upload(client, auth_headers, sample_audio_file)
    meeting = (
        await db_session.execute(select(Meeting).where(Meeting.id == uuid.UUID(meeting_id)))
    ).scalar_one()
    meeting.status = MeetingStatus.SUMMARIZING
    await db_session.commit()

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)

    assert response.status_code == 409
    assert deleted_chunks == []


async def test_stuck_processing_meeting_can_be_deleted(
    client, auth_headers, sample_audio_file, db_session, deleted_chunks
):
    from datetime import UTC, datetime, timedelta

    meeting_id = await _upload(client, auth_headers, sample_audio_file)
    meeting = (
        await db_session.execute(select(Meeting).where(Meeting.id == uuid.UUID(meeting_id)))
    ).scalar_one()
    meeting.status = MeetingStatus.TRANSCRIBING
    meeting.updated_at = datetime.now(UTC) - timedelta(hours=2)  # a restart killed the run
    await db_session.commit()

    response = await client.delete(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)

    assert response.status_code == 200
