from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.integrations.github import (
    GitHubIntegration,
    GitHubIntegrationError,
    build_issue_body,
)


def make_mock_response(status_code: int, json_data: dict | None = None, text: str = ""):
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.json.return_value = json_data or {}
    mock_response.text = text
    return mock_response


async def test_create_issue_success():
    integration = GitHubIntegration(token="fake-token")
    mock_response = make_mock_response(
        201,
        {"number": 42, "html_url": "https://github.com/acme/repo/issues/42", "title": "Test Issue"},
    )

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        issue = await integration.create_issue("acme/repo", "Test Issue", "body text")

    assert issue.number == 42
    assert issue.url == "https://github.com/acme/repo/issues/42"


async def test_create_issue_rejects_malformed_repo():
    integration = GitHubIntegration(token="fake-token")
    with pytest.raises(GitHubIntegrationError, match="Invalid repo"):
        await integration.create_issue("not-a-valid-repo", "Title", "body")


async def test_create_issue_handles_404():
    integration = GitHubIntegration(token="fake-token")
    mock_response = make_mock_response(404)

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        with pytest.raises(GitHubIntegrationError, match="not found"):
            await integration.create_issue("acme/nonexistent", "Title", "body")


async def test_create_issue_handles_401():
    integration = GitHubIntegration(token="bad-token")
    mock_response = make_mock_response(401)

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        with pytest.raises(GitHubIntegrationError, match="invalid or expired"):
            await integration.create_issue("acme/repo", "Title", "body")


async def test_create_issue_handles_generic_error():
    integration = GitHubIntegration(token="fake-token")
    mock_response = make_mock_response(500, text="Internal Server Error")

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        with pytest.raises(GitHubIntegrationError, match="GitHub API error"):
            await integration.create_issue("acme/repo", "Title", "body")


def test_integration_requires_token(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GITHUB_TOKEN", None)

    with pytest.raises(RuntimeError, match="not configured"):
        GitHubIntegration(token=None)


def test_build_issue_body_includes_all_fields():
    body = build_issue_body(
        action_item_description="Write the release notes",
        owner="Alice",
        due_date="Friday",
        meeting_title="Sprint Planning",
    )
    assert "Write the release notes" in body
    assert "Alice" in body
    assert "Friday" in body
    assert "Sprint Planning" in body


def test_build_issue_body_handles_missing_owner_and_date():
    body = build_issue_body(
        action_item_description="Do the thing", owner=None, due_date=None, meeting_title="Standup"
    )
    assert "unassigned" in body
    assert "not specified" in body
