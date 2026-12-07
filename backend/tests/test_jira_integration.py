from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from app.services.integrations.jira import (
    JiraIntegration,
    JiraIntegrationError,
    build_adf_description,
)


def make_mock_response(status_code: int, json_data: dict | None = None, text: str = ""):
    mock_response = MagicMock()
    mock_response.status_code = status_code
    mock_response.json.return_value = json_data or {}
    mock_response.text = text
    return mock_response


def make_integration() -> JiraIntegration:
    return JiraIntegration(
        base_url="https://acme.atlassian.net", email="bot@acme.com", api_token="fake-token"
    )


async def test_create_issue_success():
    integration = make_integration()
    mock_response = make_mock_response(201, {"id": "10001", "key": "PROJ-42"})

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        issue = await integration.create_issue(
            "PROJ",
            "Test Issue",
            build_adf_description("Do the thing", "Alice", "Friday", "Standup"),
        )

    assert issue.key == "PROJ-42"
    assert issue.url == "https://acme.atlassian.net/browse/PROJ-42"
    assert issue.summary == "Test Issue"


async def test_create_issue_handles_401():
    integration = make_integration()
    mock_response = make_mock_response(401)

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        with pytest.raises(JiraIntegrationError, match="invalid or expired"):
            await integration.create_issue("PROJ", "Title", {})


async def test_create_issue_handles_404():
    integration = make_integration()
    mock_response = make_mock_response(404)

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        with pytest.raises(JiraIntegrationError, match="not found"):
            await integration.create_issue("NONEXISTENT", "Title", {})


async def test_create_issue_handles_generic_error():
    integration = make_integration()
    mock_response = make_mock_response(500, text="Internal Server Error")

    with patch("httpx.AsyncClient.post", new=AsyncMock(return_value=mock_response)):
        with pytest.raises(JiraIntegrationError, match="Jira API error"):
            await integration.create_issue("PROJ", "Title", {})


# def test_integration_requires_all_three_credentials(): # If I explicitly provide None for all three credentials, the integration should fail.
#     with pytest.raises(RuntimeError, match="must all be configured"):
#         JiraIntegration(base_url=None, email=None, api_token=None)


def test_integration_requires_all_three_credentials(
    monkeypatch,
):  # Explicit None + no environment credentials + no settings credentials cause an error
    monkeypatch.delenv("JIRA_EMAIL", raising=False)
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)

    with patch("app.services.integrations.jira.settings.JIRA_EMAIL", None):
        with patch("app.services.integrations.jira.settings.JIRA_API_TOKEN", None):
            with pytest.raises(RuntimeError, match="must all be configured"):
                JiraIntegration(base_url=None, email=None, api_token=None)


# def test_integration_requires_base_url_specifically(): # Tests missing base_url, but can be affected by existing environment or application configuration.
#     with pytest.raises(RuntimeError):
#         JiraIntegration(base_url=None, email="a@b.com", api_token="token")


def test_integration_requires_base_url_specifically(
    monkeypatch,
):  # isolates the test from environment/settings so it reliably verifies missing base_url behavior.
    monkeypatch.delenv("JIRA_BASE_URL", raising=False)

    with patch("app.services.integrations.jira.settings.JIRA_BASE_URL", None):
        with pytest.raises(RuntimeError):
            JiraIntegration(base_url=None, email="a@b.com", api_token="token")


def test_basic_auth_header_is_base64_of_email_colon_token():
    import base64

    integration = make_integration()
    headers = integration._headers()
    decoded = base64.b64decode(headers["Authorization"].removeprefix("Basic ")).decode()
    assert decoded == "bot@acme.com:fake-token"


def test_base_url_trailing_slash_is_stripped():
    integration = JiraIntegration(
        base_url="https://acme.atlassian.net/", email="a@b.com", api_token="token"
    )
    assert integration.base_url == "https://acme.atlassian.net"


# --- ADF description building (the Jira-specific wrinkle vs GitHub) ---


def test_build_adf_description_is_valid_adf_shape():
    adf = build_adf_description("Write docs", "Alice", "Friday", "Sprint Planning")
    assert adf["type"] == "doc"
    assert adf["version"] == 1
    assert isinstance(adf["content"], list)
    for block in adf["content"]:
        assert block["type"] == "paragraph"
        assert isinstance(block["content"], list)


def test_build_adf_description_includes_all_fields_as_text():
    adf = build_adf_description("Write docs", "Alice", "Friday", "Sprint Planning")
    all_text = " ".join(
        text_node["text"] for block in adf["content"] for text_node in block["content"]
    )
    assert "Write docs" in all_text
    assert "Alice" in all_text
    assert "Friday" in all_text
    assert "Sprint Planning" in all_text


def test_build_adf_description_handles_missing_owner_and_date():
    adf = build_adf_description("Do the thing", None, None, "Standup")
    all_text = " ".join(
        text_node["text"] for block in adf["content"] for text_node in block["content"]
    )
    assert "unassigned" in all_text
    assert "not specified" in all_text
