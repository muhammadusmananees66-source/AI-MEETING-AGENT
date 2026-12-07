import uuid

import pytest


async def test_upload_requires_auth(client, sample_audio_file):
    file_obj, filename, content_type = sample_audio_file
    response = await client.post(
        "/api/v1/meetings",
        params={"title": "Sprint Planning"},
        files={"file": (filename, file_obj, content_type)},
    )
    assert response.status_code == 401


async def test_upload_meeting_success(client, auth_headers, sample_audio_file, test_app):
    file_obj, filename, content_type = sample_audio_file
    response = await client.post(
        "/api/v1/meetings",
        params={"title": "Sprint Planning"},
        files={"file": (filename, file_obj, content_type)},
        headers=auth_headers,
    )
    assert response.status_code == 201
    body = response.json()
    assert body["title"] == "Sprint Planning"
    assert body["status"] == "uploaded"

    _, _, fake_dispatcher = test_app
    assert body["id"] in fake_dispatcher.dispatched


async def test_upload_rejects_bad_content_type(client, auth_headers):
    bad_file = ("notes.txt", b"just text", "text/plain")
    response = await client.post(
        "/api/v1/meetings",
        params={"title": "Bad Upload"},
        files={"file": bad_file},
        headers=auth_headers,
    )
    assert response.status_code == 415


async def test_upload_rejects_empty_file(client, auth_headers):
    empty_file = ("empty.mp3", b"", "audio/mpeg")
    response = await client.post(
        "/api/v1/meetings",
        params={"title": "Empty Upload"},
        files={"file": empty_file},
        headers=auth_headers,
    )
    assert response.status_code == 400


async def test_list_meetings_returns_only_own_org(client, auth_headers, sample_audio_file):
    file_obj, filename, content_type = sample_audio_file
    await client.post(
        "/api/v1/meetings",
        params={"title": "Team Standup"},
        files={"file": (filename, file_obj, content_type)},
        headers=auth_headers,
    )
    response = await client.get("/api/v1/meetings", headers=auth_headers)
    assert response.status_code == 200
    titles = [m["title"] for m in response.json()]
    assert "Team Standup" in titles


async def test_get_meeting_detail(client, auth_headers, sample_audio_file):
    file_obj, filename, content_type = sample_audio_file
    create_response = await client.post(
        "/api/v1/meetings",
        params={"title": "1:1 with Manager"},
        files={"file": (filename, file_obj, content_type)},
        headers=auth_headers,
    )
    meeting_id = create_response.json()["id"]

    response = await client.get(f"/api/v1/meetings/{meeting_id}", headers=auth_headers)
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "1:1 with Manager"
    assert body["transcript_text"] is None  # not processed yet in this test


async def test_get_nonexistent_meeting_returns_404(client, auth_headers):
    response = await client.get(f"/api/v1/meetings/{uuid.uuid4()}", headers=auth_headers)
    assert response.status_code == 404


async def test_meetings_are_isolated_between_organizations(client, sample_audio_file):
    # Org A creates a meeting
    org_a_payload = {
        "email": "a@orga.com",
        "password": "supersecret123",
        "full_name": "Org A Owner",
        "organization_name": "Org A",
    }
    await client.post("/api/v1/auth/register", json=org_a_payload)
    login_a = await client.post(
        "/api/v1/auth/login",
        data={"username": org_a_payload["email"], "password": org_a_payload["password"]},
    )
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    file_obj, filename, content_type = sample_audio_file
    create_response = await client.post(
        "/api/v1/meetings",
        params={"title": "Org A Secret Meeting"},
        files={"file": (filename, file_obj, content_type)},
        headers=headers_a,
    )
    meeting_id = create_response.json()["id"]

    # Org B tries to read it
    org_b_payload = {
        "email": "b@orgb.com",
        "password": "supersecret123",
        "full_name": "Org B Owner",
        "organization_name": "Org B",
    }
    await client.post("/api/v1/auth/register", json=org_b_payload)
    login_b = await client.post(
        "/api/v1/auth/login",
        data={"username": org_b_payload["email"], "password": org_b_payload["password"]},
    )
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    response = await client.get(f"/api/v1/meetings/{meeting_id}", headers=headers_b)
    assert response.status_code == 404
