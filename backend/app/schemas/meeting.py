import uuid
from datetime import datetime

from pydantic import BaseModel

from app.models.meeting import MeetingStatus


class MeetingCreateResponse(BaseModel):
    id: uuid.UUID
    title: str
    status: MeetingStatus

    model_config = {"from_attributes": True}


class MeetingDeleteResponse(BaseModel):
    id: uuid.UUID
    audio_deleted: bool
    # False when the cross-meeting search index could not be cleaned (e.g.
    # the vector database was unreachable); the meeting itself is gone.
    search_index_cleaned: bool


class TranscriptSegment(BaseModel):
    speaker: str
    start: float
    end: float
    text: str


# class MeetingIntelligence(BaseModel):
#     decisions: list[str] = []
#     action_items: list[dict] = []  # {description, owner, due_date}
#     risks: list[str] = []
#     deadlines: list[str] = []
#     open_questions: list[str] = []
#     sentiment: str | None = None


class MeetingIntelligence(BaseModel):
    decisions: list[str] = []
    action_items: list[dict] = []  # {description, owner, due_date}
    risks: list[str] = []
    deadlines: list[str] = []
    open_questions: list[str] = []
    sentiment: str | None = None
    # One {agent, prompt_version, error} entry per AI agent that failed. The
    # pipeline still finishes as "completed" when an agent fails (that
    # agent's section is just empty), so this is the only record of it.
    # Must be declared: undeclared keys are dropped from API responses.
    agent_errors: list[dict] = []
    # Populated by the GitHub/Jira sync endpoints in meetings.py. Declared
    # here explicitly -- Pydantic v2 silently drops any key on the raw dict
    # that isn't a declared field when validating/serializing a response
    # model, so omitting these meant the data was correctly persisted in
    # the DB but vanished from every GET /meetings/{id} response.
    github_issues: list[dict] = []  # {action_item_index, issue_number, issue_url, title}
    jira_issues: list[dict] = []  # {action_item_index, issue_key, issue_url, summary}


class MeetingDetail(BaseModel):
    id: uuid.UUID
    title: str
    status: MeetingStatus
    transcript_text: str | None
    transcript_segments: list[TranscriptSegment] | None
    executive_summary: str | None
    intelligence: MeetingIntelligence | None
    failure_reason: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class MeetingListItem(BaseModel):
    id: uuid.UUID
    title: str
    status: MeetingStatus
    created_at: datetime

    model_config = {"from_attributes": True}
