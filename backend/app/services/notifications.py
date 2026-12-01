"""
Slack notifications via incoming webhook.

Scoped deliberately narrow: notify on meeting completion/failure. This is
the first of the "Automation" feature set from the spec — the same pattern
(a thin client + a pure function that builds the payload, tested separately
from the HTTP call) is how Jira/Trello/Asana/Teams would be added next.
"""

import logging

import httpx

from app.core.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


def build_completion_message(meeting_title: str, meeting_id: str, app_base_url: str) -> dict:
    meeting_url = f"{app_base_url}/meetings/{meeting_id}"
    return {
        "text": (
            f":white_check_mark: *{meeting_title}* has finished processing.\n"
            f"View the summary, decisions, and action items: {meeting_url}"
        )
    }


def build_failure_message(
    meeting_title: str, meeting_id: str, reason: str, app_base_url: str
) -> dict:
    meeting_url = f"{app_base_url}/meetings/{meeting_id}"
    return {
        "text": (f":x: *{meeting_title}* failed to process: {reason[:200]}\nDetails: {meeting_url}")
    }


async def send_slack_notification(payload: dict) -> None:
    if not settings.SLACK_WEBHOOK_URL:
        logger.debug("SLACK_WEBHOOK_URL not configured; skipping Slack notification.")
        return

    try:
        async with httpx.AsyncClient(timeout=10) as client:
            response = await client.post(settings.SLACK_WEBHOOK_URL, json=payload)
            response.raise_for_status()
    except httpx.HTTPError:
        # Notifications are best-effort: a Slack outage must never fail the
        # meeting pipeline itself.
        logger.exception("Failed to send Slack notification (non-fatal).")
