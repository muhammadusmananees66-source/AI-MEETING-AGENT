import pytest

from app.services.notifications import (
    build_completion_message,
    build_failure_message,
    send_slack_notification,
)


def test_build_completion_message_includes_title_and_link():
    msg = build_completion_message("Sprint Planning", "abc-123", "https://app.example.com")
    assert "Sprint Planning" in msg["text"]
    assert "https://app.example.com/meetings/abc-123" in msg["text"]


def test_build_failure_message_includes_reason():
    msg = build_failure_message(
        "Sprint Planning", "abc-123", "Deepgram timed out", "https://app.example.com"
    )
    assert "Deepgram timed out" in msg["text"]
    assert "abc-123" in msg["text"]


async def test_send_slack_notification_noop_when_unconfigured(monkeypatch):
    # SLACK_WEBHOOK_URL is unset in the test environment -> should return
    # silently without raising, and without attempting any network call.
    from app.services import notifications

    called = False

    class ExplodingClient:
        def __init__(self, *args, **kwargs):
            nonlocal called
            called = True
            raise AssertionError("HTTP client should not be constructed when webhook is unset")

    monkeypatch.setattr(notifications.httpx, "AsyncClient", ExplodingClient)
    await send_slack_notification({"text": "hello"})
    assert called is False
