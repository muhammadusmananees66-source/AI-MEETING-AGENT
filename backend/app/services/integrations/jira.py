"""
Jira integration: turns a meeting's action items into Jira issues.

Auth is Basic auth with an Atlassian account email + API token (Jira
Cloud's standard for server-to-server API access, generated at
id.atlassian.com/manage-profile/security/api-tokens) -- simplest model
Jira supports, same trade-off noted in the GitHub integration: a Jira
Connect/OAuth app would be the right choice for reselling this to many
customers' own Jira instances, not built here.

The one real Jira-specific wrinkle vs. GitHub: the issue description
field isn't plain text or Markdown, it's Atlassian Document Format (ADF),
a structured JSON document format. `build_adf_description` builds the
minimal ADF needed here rather than pulling in a full ADF library for a
handful of paragraphs and a bullet list.
"""

import base64
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

settings = get_settings()


@dataclass
class CreatedJiraIssue:
    key: str  # e.g. "PROJ-123"
    url: str
    summary: str


class JiraIntegrationError(Exception):
    pass


def build_adf_description(
    action_item_description: str, owner: str | None, due_date: str | None, meeting_title: str
) -> dict:
    """Minimal Atlassian Document Format: one doc, a few paragraphs. Jira
    Cloud's issue-create API rejects plain strings for `description` --
    this shape is the smallest valid ADF document that renders sensibly."""

    def paragraph(text: str) -> dict:
        return {"type": "paragraph", "content": [{"type": "text", "text": text}]}

    return {
        "type": "doc",
        "version": 1,
        "content": [
            paragraph(f"Action item from meeting: {meeting_title}"),
            paragraph(f"Task: {action_item_description}"),
            paragraph(f"Owner: {owner or 'unassigned'}"),
            paragraph(f"Due: {due_date or 'not specified'}"),
            paragraph("Created automatically by Meeting Intelligence Platform."),
        ],
    }


class JiraIntegration:
    def __init__(
        self,
        base_url: str | None = None,
        email: str | None = None,
        api_token: str | None = None,
    ) -> None:
        self.base_url = (base_url or settings.JIRA_BASE_URL or "").rstrip("/")
        self.email = email or settings.JIRA_EMAIL
        self.api_token = api_token or settings.JIRA_API_TOKEN

        if not self.base_url or not self.email or not self.api_token:
            raise RuntimeError(
                "JIRA_BASE_URL, JIRA_EMAIL, and JIRA_API_TOKEN must all be configured."
            )

    def _headers(self) -> dict:
        credentials = base64.b64encode(f"{self.email}:{self.api_token}".encode()).decode()
        return {
            "Authorization": f"Basic {credentials}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    async def create_issue(
        self,
        project_key: str,
        summary: str,
        description_adf: dict,
        issue_type: str = "Task",
    ) -> CreatedJiraIssue:
        payload = {
            "fields": {
                "project": {"key": project_key},
                "summary": summary,
                "description": description_adf,
                "issuetype": {"name": issue_type},
            }
        }

        async with httpx.AsyncClient(timeout=15) as client:
            try:
                response = await client.post(
                    f"{self.base_url}/rest/api/3/issue",
                    headers=self._headers(),
                    json=payload,
                )
            except httpx.HTTPError as exc:
                raise JiraIntegrationError(f"Network error contacting Jira: {exc}") from exc

        if response.status_code == 401:
            raise JiraIntegrationError("Jira credentials are invalid or expired.")
        if response.status_code == 404:
            raise JiraIntegrationError(
                f"Project '{project_key}' not found, or the Jira base URL is wrong."
            )
        if response.status_code >= 400:
            raise JiraIntegrationError(
                f"Jira API error ({response.status_code}): {response.text[:300]}"
            )

        data = response.json()
        issue_key = data["key"]
        return CreatedJiraIssue(
            key=issue_key,
            url=f"{self.base_url}/browse/{issue_key}",
            summary=summary,
        )
