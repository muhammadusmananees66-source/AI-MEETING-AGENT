from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.models.meeting import Meeting, MeetingStatus
from app.services.integrations.github import CreatedIssue
from app.services.integrations.jira import CreatedJiraIssue, JiraIntegrationError


async def _create_completed_meeting(db_session, organization_id, owner_id, action_items=None):
    meeting = Meeting(
        title="Sprint Planning",
        status=MeetingStatus.COMPLETED,
        audio_storage_key="fake-key",
        organization_id=organization_id,
        owner_id=owner_id,
        intelligence={
            "decisions": [],
            "action_items": action_items
            if action_items is not None
            else [
                {"description": "Write release notes", "owner": "Alice", "due_date": "Friday"},
                {"description": "Update docs", "owner": None, "due_date": None},
            ],
            "risks": [],
            "deadlines": [],
            "open_questions": [],
            "sentiment": "positive",
        },
    )
    db_session.add(meeting)
    await db_session.commit()
    await db_session.refresh(meeting)
    return meeting


def _fake_created_jira_issue(
    key: str, base_url: str = "https://test.atlassian.net"
) -> CreatedJiraIssue:
    return CreatedJiraIssue(key=key, url=f"{base_url}/browse/{key}", summary=f"Issue {key}")


async def test_jira_sync_creates_issue_per_action_item(client, auth_headers, db_session):
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = await _create_completed_meeting(
        db_session, me.json()["organization_id"], me.json()["id"]
    )

    created_issues = [_fake_created_jira_issue("PROJ-1"), _fake_created_jira_issue("PROJ-2")]
    with patch(
        "app.services.integrations.jira.JiraIntegration.create_issue",
        new=AsyncMock(side_effect=created_issues),
    ):
        response = await client.post(
            f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
            json={"project_key": "PROJ"},
            headers=auth_headers,
        )

    assert response.status_code == 200
    body = response.json()
    assert len(body["created"]) == 2
    assert body["created"][0]["issue_key"] == "PROJ-1"
    assert body["already_synced"] == []


async def test_jira_sync_is_idempotent_on_repeat_call(client, auth_headers, db_session):
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = await _create_completed_meeting(
        db_session, me.json()["organization_id"], me.json()["id"]
    )

    created_issues = [_fake_created_jira_issue("PROJ-1"), _fake_created_jira_issue("PROJ-2")]
    with patch(
        "app.services.integrations.jira.JiraIntegration.create_issue",
        new=AsyncMock(side_effect=created_issues),
    ) as mock_create_issue:
        first_response = await client.post(
            f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
            json={"project_key": "PROJ"},
            headers=auth_headers,
        )
        assert mock_create_issue.await_count == 2

    assert len(first_response.json()["created"]) == 2

    with patch(
        "app.services.integrations.jira.JiraIntegration.create_issue",
        new=AsyncMock(),
    ) as mock_retry:
        second_response = await client.post(
            f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
            json={"project_key": "PROJ"},
            headers=auth_headers,
        )

    assert second_response.status_code == 200
    body = second_response.json()
    assert body["created"] == []
    assert len(body["already_synced"]) == 2
    mock_retry.assert_not_awaited()


async def test_jira_sync_persists_partial_progress_on_failure(client, auth_headers, db_session):
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = await _create_completed_meeting(
        db_session, me.json()["organization_id"], me.json()["id"]
    )

    responses = [_fake_created_jira_issue("PROJ-1"), JiraIntegrationError("Jira is down")]
    with patch(
        "app.services.integrations.jira.JiraIntegration.create_issue",
        new=AsyncMock(side_effect=responses),
    ) as mock_create_issue:
        response = await client.post(
            f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
            json={"project_key": "PROJ"},
            headers=auth_headers,
        )
        assert mock_create_issue.await_count == 2

    assert response.status_code == 502

    check_response = await client.get(f"/api/v1/meetings/{meeting.id}", headers=auth_headers)
    jira_issues = check_response.json()["intelligence"].get("jira_issues", [])
    assert len(jira_issues) == 1
    assert jira_issues[0]["action_item_index"] == 0


async def test_jira_sync_requires_completed_meeting(client, auth_headers, db_session):
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = Meeting(
        title="Still Processing",
        status=MeetingStatus.TRANSCRIBING,
        audio_storage_key="fake-key",
        organization_id=me.json()["organization_id"],
        owner_id=me.json()["id"],
    )
    db_session.add(meeting)
    await db_session.commit()
    await db_session.refresh(meeting)

    response = await client.post(
        f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
        json={"project_key": "PROJ"},
        headers=auth_headers,
    )
    assert response.status_code == 400


async def test_jira_sync_requires_project_key_when_no_default_configured(
    client, auth_headers, db_session
):
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = await _create_completed_meeting(
        db_session, me.json()["organization_id"], me.json()["id"]
    )

    response = await client.post(
        f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
        json={},
        headers=auth_headers,
    )
    assert response.status_code == 400


async def test_jira_sync_returns_503_when_unconfigured(
    client, auth_headers, db_session, monkeypatch
):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "JIRA_API_TOKEN", None)

    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = await _create_completed_meeting(
        db_session, me.json()["organization_id"], me.json()["id"]
    )

    response = await client.post(
        f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
        json={"project_key": "PROJ"},
        headers=auth_headers,
    )
    assert response.status_code == 503


async def test_jira_sync_rejects_meeting_from_another_org(client, db_session):
    org_a = {
        "email": "jirasyncowner@orga.com",
        "password": "supersecret123",
        "full_name": "Sync Owner",
        "organization_name": "Jira Sync Org A",
    }
    await client.post("/api/v1/auth/register", json=org_a)
    login_a = await client.post(
        "/api/v1/auth/login", data={"username": org_a["email"], "password": org_a["password"]}
    )
    me_a = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {login_a.json()['access_token']}"}
    )
    meeting = await _create_completed_meeting(
        db_session, me_a.json()["organization_id"], me_a.json()["id"]
    )

    org_b = {
        "email": "jirasyncattacker@orgb.com",
        "password": "supersecret123",
        "full_name": "Attacker",
        "organization_name": "Jira Sync Org B",
    }
    await client.post("/api/v1/auth/register", json=org_b)
    login_b = await client.post(
        "/api/v1/auth/login", data={"username": org_b["email"], "password": org_b["password"]}
    )
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    response = await client.post(
        f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
        json={"project_key": "PROJ"},
        headers=headers_b,
    )
    assert response.status_code == 404


async def test_jira_and_github_sync_do_not_interfere(client, auth_headers, db_session):
    """The two integrations store their results under different
    intelligence keys (jira_issues vs github_issues) -- syncing one must
    not disturb the other."""
    me = await client.get("/api/v1/auth/me", headers=auth_headers)
    meeting = await _create_completed_meeting(
        db_session, me.json()["organization_id"], me.json()["id"]
    )

    github_issues = [
        CreatedIssue(number=1, url="https://github.com/acme/repo/issues/1", title="Issue 1"),
        CreatedIssue(number=2, url="https://github.com/acme/repo/issues/2", title="Issue 2"),
    ]
    with patch(
        "app.services.integrations.github.GitHubIntegration.create_issue",
        new=AsyncMock(side_effect=github_issues),
    ):
        await client.post(
            f"/api/v1/meetings/{meeting.id}/integrations/github/sync",
            json={"repo": "acme/repo"},
            headers=auth_headers,
        )

    jira_issues_created = [_fake_created_jira_issue("PROJ-1"), _fake_created_jira_issue("PROJ-2")]
    with patch(
        "app.services.integrations.jira.JiraIntegration.create_issue",
        new=AsyncMock(side_effect=jira_issues_created),
    ):
        await client.post(
            f"/api/v1/meetings/{meeting.id}/integrations/jira/sync",
            json={"project_key": "PROJ"},
            headers=auth_headers,
        )

    check_response = await client.get(f"/api/v1/meetings/{meeting.id}", headers=auth_headers)
    intelligence = check_response.json()["intelligence"]
    assert len(intelligence["github_issues"]) == 2
    assert len(intelligence["jira_issues"]) == 2
