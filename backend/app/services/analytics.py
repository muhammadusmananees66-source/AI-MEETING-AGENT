"""
Analytics aggregation queries.

Everything here is computed directly from the `meetings` table -- no
separate analytics store. That's a deliberate scope decision: real
event-level analytics (speaking time per participant, attendance) would
need a `participants`/`speaking_segments` table this schema doesn't have
yet (diarization currently only labels "Speaker 0/1/..." per meeting, not
identified people). What IS computable from what's actually stored is
implemented here; the rest is listed as not-yet-available in the response
schema's docstring rather than faked with placeholder numbers.
"""

from collections import Counter
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.meeting import Meeting, MeetingStatus


async def get_organization_analytics(
    db: AsyncSession, organization_id: UUID, days: int = 90
) -> dict:
    since = datetime.now(UTC) - timedelta(days=days)

    result = await db.execute(
        select(Meeting).where(
            Meeting.organization_id == organization_id,
            Meeting.created_at >= since,
        )
    )
    meetings = list(result.scalars().all())

    total_meetings = len(meetings)
    status_counts = Counter(m.status.value for m in meetings)

    completed = [m for m in meetings if m.status == MeetingStatus.COMPLETED]

    total_decisions = 0
    total_action_items = 0
    total_risks = 0
    sentiment_counts: Counter[str] = Counter()
    risk_frequency: Counter[str] = Counter()

    for m in completed:
        intelligence = m.intelligence or {}
        total_decisions += len(intelligence.get("decisions", []))
        total_action_items += len(intelligence.get("action_items", []))
        risks = intelligence.get("risks", [])
        total_risks += len(risks)
        for risk in risks:
            risk_frequency[risk] += 1
        sentiment = intelligence.get("sentiment")
        if sentiment:
            sentiment_counts[sentiment] += 1

    # Weekly meeting frequency (last `days`, bucketed by ISO week)
    week_buckets: Counter[str] = Counter()
    for m in meetings:
        week_key = m.created_at.strftime("%Y-W%W")
        week_buckets[week_key] += 1

    recurring_risks = [risk for risk, count in risk_frequency.most_common(10) if count > 1]

    return {
        "period_days": days,
        "total_meetings": total_meetings,
        "meetings_by_status": dict(status_counts),
        "completed_meetings": len(completed),
        "total_decisions": total_decisions,
        "total_action_items": total_action_items,
        "total_risks_raised": total_risks,
        "recurring_risks": recurring_risks,
        "sentiment_breakdown": dict(sentiment_counts),
        "meeting_frequency_by_week": dict(sorted(week_buckets.items())),
        "not_yet_available": [
            "attendance",
            "speaking_time_per_participant",
            "action_item_completion_rate",
        ],
    }
