from types import SimpleNamespace

from app.models.meeting import MeetingStatus
from app.workers import tasks


class _FakeDb:
    def __init__(self):
        self.commits = 0

    async def commit(self):
        self.commits += 1


def _meeting():
    return SimpleNamespace(
        id="m1",
        organization_id="o1",
        title="Planning",
        executive_summary=None,
        intelligence=None,
        failure_reason="old failure",
        status=MeetingStatus.SUMMARIZING,
    )


def _patch_agents(monkeypatch):
    async def fake_agents(_text):
        return {
            "executive_summary": "Short summary.",
            "decisions": ["Ship Friday"],
            "action_items": [{"description": "Write docs", "owner": "Dan", "due_date": None}],
            "agent_errors": [],
        }

    monkeypatch.setattr(tasks, "run_meeting_intelligence", fake_agents)

    async def fake_delete(_meeting_id):
        return None

    monkeypatch.setattr(tasks, "delete_meeting_chunks", fake_delete)


async def test_results_are_stored_and_meeting_completed(monkeypatch):
    _patch_agents(monkeypatch)
    indexed = []

    async def fake_index(**kwargs):
        indexed.append(kwargs["meeting_id"])
        return 1

    monkeypatch.setattr(tasks, "index_meeting_transcript", fake_index)
    meeting, db = _meeting(), _FakeDb()

    await tasks._analyze_and_index(db, meeting, "We decided to ship Friday.")

    assert meeting.status == MeetingStatus.COMPLETED
    assert meeting.failure_reason is None
    assert meeting.executive_summary == "Short summary."
    assert meeting.intelligence["decisions"] == ["Ship Friday"]
    assert meeting.intelligence["action_items"][0]["owner"] == "Dan"
    assert meeting.intelligence["agent_errors"] == []
    assert indexed == ["m1"]


async def test_indexing_failure_is_recorded_not_fatal(monkeypatch):
    _patch_agents(monkeypatch)

    async def failing_index(**_kwargs):
        raise RuntimeError("qdrant unreachable")

    monkeypatch.setattr(tasks, "index_meeting_transcript", failing_index)
    meeting, db = _meeting(), _FakeDb()

    await tasks._analyze_and_index(db, meeting, "text")

    assert meeting.status == MeetingStatus.COMPLETED
    assert meeting.intelligence["decisions"] == ["Ship Friday"]
    errors = meeting.intelligence["agent_errors"]
    assert errors[0]["agent"] == "search_indexing"
    assert "qdrant unreachable" in errors[0]["error"]
