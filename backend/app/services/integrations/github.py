"""
GitHub integration: turns a meeting's action items into GitHub issues.

Auth is a personal access token / fine-grained token (`GITHUB_TOKEN`) with
`repo` scope on the target repository -- the simplest auth model GitHub
supports and appropriate for a single-org self-hosted deployment. A GitHub
App (OAuth, installation tokens, webhook-driven) would be the right choice
for a multi-tenant SaaS offering this to many customers' own repos; that's
a meaningfully bigger build (app registration, installation flow, token
refresh) and is called out as a follow-up rather than half-built here.
"""

from dataclasses import dataclass

import httpx

from app.core.config import get_settings

settings = get_settings()

GITHUB_API_BASE = "https://api.github.com"


@dataclass
class CreatedIssue:
    number: int
    url: str
    title: str


class GitHubIntegrationError(Exception):
    pass


class GitHubIntegration:
    def __init__(self, token: str | None = None) -> None:
        self.token = token or settings.GITHUB_TOKEN
        if not self.token:
            raise RuntimeError("GITHUB_TOKEN is not configured.")

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }

    async def create_issue(
        self, repo: str, title: str, body: str, labels: list[str] | None = None
    ) -> CreatedIssue:
        """`repo` is "owner/name", e.g. "acme-corp/backend"."""
        if "/" not in repo:
            raise GitHubIntegrationError(f"Invalid repo '{repo}'. Expected 'owner/name' format.")

        async with httpx.AsyncClient(timeout=15) as client:
            try:
                response = await client.post(
                    f"{GITHUB_API_BASE}/repos/{repo}/issues",
                    headers=self._headers(),
                    json={"title": title, "body": body, "labels": labels or []},
                )
            except httpx.HTTPError as exc:
                raise GitHubIntegrationError(f"Network error contacting GitHub: {exc}") from exc

        if response.status_code == 404:
            raise GitHubIntegrationError(
                f"Repository '{repo}' not found or token lacks access to it."
            )
        if response.status_code == 401:
            raise GitHubIntegrationError("GitHub token is invalid or expired.")
        if response.status_code >= 400:
            raise GitHubIntegrationError(
                f"GitHub API error ({response.status_code}): {response.text[:300]}"
            )

        data = response.json()
        return CreatedIssue(number=data["number"], url=data["html_url"], title=data["title"])


def build_issue_body(
    action_item_description: str, owner: str | None, due_date: str | None, meeting_title: str
) -> str:
    lines = [f"Action item from meeting: **{meeting_title}**", ""]
    lines.append(f"**Task:** {action_item_description}")
    lines.append(f"**Owner:** {owner or '_unassigned_'}")
    lines.append(f"**Due:** {due_date or '_not specified_'}")
    lines.append("")
    lines.append("_Created automatically by Meeting Intelligence Platform._")
    return "\n".join(lines)
