import uuid
from datetime import datetime, timezone

import pytest

from app.models.meeting import Meeting, MeetingStatus
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.services.analytics import get_organization_analytics


@pytest.fixture
async def org_with_meetings(db_session):
    org = Organization(name="Analytics Org", slug="analytics-org")
    db_session.add(org)
    await db_session.flush()

    user = User(
        email="analytics@example.com",
        hashed_password="not-a-real-hash",
        full_name="Analytics User",
        role=UserRole.OWNER,
        organization_id=org.id,
    )
    db_session.add(user)
    await db_session.flush()

    completed_meeting = Meeting(
        title="Completed Meeting",
        status=MeetingStatus.COMPLETED,
        audio_storage_key="key1",
        organization_id=org.id,
        owner_id=user.id,
        intelligence={
            "decisions": ["Ship it"],
            "action_items": [{"description": "Do the thing", "owner": "Bob", "due_date": None}],
            "risks": ["Same recurring risk", "Same recurring risk"],
            "sentiment": "positive",
        },
    )
    failed_meeting = Meeting(
        title="Failed Meeting",
        status=MeetingStatus.FAILED,
        audio_storage_key="key2",
        organization_id=org.id,
        owner_id=user.id,
    )
    db_session.add_all([completed_meeting, failed_meeting])
    await db_session.commit()

    return org, user


async def test_analytics_counts_meetings_by_status(db_session, org_with_meetings):
    org, _ = org_with_meetings
    result = await get_organization_analytics(db_session, org.id)

    assert result["total_meetings"] == 2
    assert result["meetings_by_status"]["completed"] == 1
    assert result["meetings_by_status"]["failed"] == 1


async def test_analytics_aggregates_intelligence_from_completed_meetings(
    db_session, org_with_meetings
):
    org, _ = org_with_meetings
    result = await get_organization_analytics(db_session, org.id)

    assert result["total_decisions"] == 1
    assert result["total_action_items"] == 1
    assert result["sentiment_breakdown"] == {"positive": 1}


async def test_analytics_identifies_recurring_risks(db_session, org_with_meetings):
    org, _ = org_with_meetings
    result = await get_organization_analytics(db_session, org.id)

    assert "Same recurring risk" in result["recurring_risks"]


async def test_analytics_empty_org_returns_zeroes(db_session):
    empty_org = Organization(name="Empty Org", slug="empty-org")
    db_session.add(empty_org)
    await db_session.commit()

    result = await get_organization_analytics(db_session, empty_org.id)

    assert result["total_meetings"] == 0
    assert result["total_decisions"] == 0
    assert result["recurring_risks"] == []


async def test_analytics_declares_unavailable_metrics(db_session, org_with_meetings):
    org, _ = org_with_meetings
    result = await get_organization_analytics(db_session, org.id)

    assert "attendance" in result["not_yet_available"]
