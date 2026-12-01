import logging
import threading
import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Protocol

from fastapi import APIRouter, Depends, HTTPException, Response, UploadFile, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

from app.api.deps import get_current_user
from app.core.config import get_settings
from app.core.database import get_db
from app.models.meeting import Meeting, MeetingStatus
from app.models.user import User, UserRole
from app.rag.indexing import delete_meeting_chunks
from app.schemas.meeting import (
    MeetingCreateResponse,
    MeetingDeleteResponse,
    MeetingDetail,
    MeetingListItem,
)
from app.services.audit import record_audit_event
from app.services.export import ExportableMeeting, export_meeting
from app.services.integrations.github import (
    GitHubIntegration,
    GitHubIntegrationError,
    build_issue_body,
)
from app.services.integrations.jira import (
    JiraIntegration,
    JiraIntegrationError,
    build_adf_description,
)
from app.services.storage import StorageService, get_storage_service
from app.services.transcription import SUPPORTED_AUDIO_FORMATS, normalize_audio_mimetype

router = APIRouter(prefix="/meetings", tags=["meetings"])
settings = get_settings()
logger = logging.getLogger(__name__)

# Accepted audio is decided by `normalize_audio_mimetype`: a recognised
# content type, or -- because browsers and phones often send an empty or
# generic type for .ogg/.opus/.m4a voice recordings -- the file extension.
MAX_UPLOAD_BYTES = 500 * 1024 * 1024  # 500 MB


class TaskDispatcher(Protocol):
    """Abstraction over 'enqueue the processing pipeline', so tests can
    substitute a no-op without needing a live Celery broker. With
    `reprocess=True` it re-runs only the analysis on the stored transcript."""

    def __call__(self, meeting_id: str, reprocess: bool = False) -> None: ...


def get_task_dispatcher() -> TaskDispatcher:
    def _dispatch(meeting_id: str, reprocess: bool = False) -> None:
        from app.workers.tasks import process_meeting, reprocess_meeting

        task = reprocess_meeting if reprocess else process_meeting

        if settings.CELERY_TASK_ALWAYS_EAGER:
            # No broker/worker on the free tier, so Celery "eager" mode runs
            # the WHOLE pipeline synchronously in whichever thread calls
            # `.delay()`. Called straight from this async handler, that is
            # the server's single event-loop thread: for the 30-120+ seconds
            # a meeting takes, every other request (sign-in, page loads,
            # polling) freezes, and the upload request itself stays open
            # long enough to be dropped ("Failed to fetch") even though the
            # meeting then completes. A background thread keeps the API
            # responsive and lets the upload return immediately.
            def _run_in_background() -> None:
                try:
                    task.delay(meeting_id)
                except Exception:  # noqa: BLE001 - failure is recorded on the Meeting row
                    logger.exception("Background processing failed for meeting %s", meeting_id)

            threading.Thread(
                target=_run_in_background,
                name=f"{task.name}-{meeting_id}",
                daemon=True,
            ).start()
            return

        task.delay(meeting_id)

    return _dispatch


@router.post("", response_model=MeetingCreateResponse, status_code=status.HTTP_201_CREATED)
async def upload_meeting(
    title: str,
    file: UploadFile,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
    dispatch_task: TaskDispatcher = Depends(get_task_dispatcher),
) -> Meeting:
    content_type = normalize_audio_mimetype(file.content_type, file.filename)
    if content_type is None:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"Unsupported audio type '{file.content_type}'. Supported formats: "
            f"{SUPPORTED_AUDIO_FORMATS}.",
        )

    contents = await file.read()
    if len(contents) > MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Audio file exceeds 500MB limit."
        )
    if len(contents) == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Uploaded file is empty.")

    storage_key = storage.upload_audio(
        BytesIO(contents), content_type, str(current_user.organization_id)
    )

    meeting = Meeting(
        title=title,
        audio_storage_key=storage_key,
        organization_id=current_user.organization_id,
        owner_id=current_user.id,
    )
    db.add(meeting)
    await db.commit()
    await db.refresh(meeting)

    dispatch_task(str(meeting.id))

    return meeting


@router.get("", response_model=list[MeetingListItem])
async def list_meetings(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> list[Meeting]:
    result = await db.execute(
        select(Meeting)
        .where(Meeting.organization_id == current_user.organization_id)
        .order_by(Meeting.created_at.desc())
    )
    return list(result.scalars().all())


@router.get("/{meeting_id}", response_model=MeetingDetail)
async def get_meeting(
    meeting_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Meeting:
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == current_user.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found.")
    return meeting


# A meeting in one of these states is being worked on by the background
# pipeline right now. Deleting it mid-run would race the pipeline (it would
# keep writing to a row that no longer exists and could re-index a deleted
# transcript), so that is refused -- unless the row hasn't been touched for
# a while, which means a restart killed the run and it will never finish
# (those stuck rows are exactly the ones people want to clean up).
_PROCESSING_STATUSES = {
    MeetingStatus.TRANSCRIBING,
    MeetingStatus.TRANSCRIBED,
    MeetingStatus.SUMMARIZING,
}
_PROCESSING_STALE_AFTER = timedelta(minutes=15)


@router.delete("/{meeting_id}", response_model=MeetingDeleteResponse)
async def delete_meeting(
    meeting_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    storage: StorageService = Depends(get_storage_service),
) -> MeetingDeleteResponse:
    """Permanently deletes a meeting: its audio file in object storage, its
    entries in the cross-meeting search index, and the database record
    (transcript, summary, analysis). Cannot be undone."""
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == current_user.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found.")

    is_owner_of_meeting = meeting.owner_id == current_user.id
    is_org_admin = current_user.role in {UserRole.OWNER, UserRole.ADMIN}
    if not (is_owner_of_meeting or is_org_admin):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            "Only the person who uploaded this meeting, or an admin, can delete it.",
        )

    if meeting.status in _PROCESSING_STATUSES:
        last_touched = meeting.updated_at
        if last_touched.tzinfo is None:
            last_touched = last_touched.replace(tzinfo=UTC)
        if datetime.now(UTC) - last_touched < _PROCESSING_STALE_AFTER:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This meeting is still being processed. Try again once it finishes.",
            )

    # 1) The audio file -- this is what actually frees storage space. It is
    # required: if it fails, nothing else is deleted, so the user isn't told
    # space was freed when it wasn't (and can simply retry).
    try:
        await run_in_threadpool(storage.delete_object, meeting.audio_storage_key)
    except Exception as exc:  # noqa: BLE001
        logger.exception("Could not delete audio for meeting %s", meeting_id)
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            "Could not delete the audio file from storage, so nothing was deleted. "
            "Please try again.",
        ) from exc

    # 2) Its search-index entries. Best effort: an unreachable vector
    # database shouldn't make a meeting undeletable (and if it was never
    # indexed there is nothing to remove). Reported back to the caller.
    search_index_cleaned = True
    try:
        await delete_meeting_chunks(str(meeting_id))
    except Exception:  # noqa: BLE001
        logger.exception("Could not clean search index for meeting %s", meeting_id)
        search_index_cleaned = False

    # 3) The record itself, plus an audit trail entry (kept after deletion).
    await record_audit_event(
        db,
        organization_id=current_user.organization_id,
        actor_user_id=current_user.id,
        action="meeting.deleted",
        detail=f"Deleted meeting '{meeting.title}'",
        metadata={"meeting_id": str(meeting_id)},
    )
    await db.delete(meeting)
    await db.commit()

    return MeetingDeleteResponse(
        id=meeting_id, audio_deleted=True, search_index_cleaned=search_index_cleaned
    )


@router.post("/{meeting_id}/reprocess", response_model=MeetingListItem)
async def reprocess_meeting_route(
    meeting_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    dispatch_task: TaskDispatcher = Depends(get_task_dispatcher),
) -> Meeting:
    """Re-runs the AI analysis (summary, decisions, action items, risks) and
    search indexing on a meeting that already has a transcript. Uses the
    stored transcript, so there is no re-upload and no transcription cost.
    Useful for meetings analysed before the AI keys were configured."""
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == current_user.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found.")

    if not (meeting.transcript_text or "").strip():
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "This meeting has no transcript yet, so there is nothing to re-analyse.",
        )

    if meeting.status in _PROCESSING_STATUSES:
        last_touched = meeting.updated_at
        if last_touched.tzinfo is None:
            last_touched = last_touched.replace(tzinfo=UTC)
        if datetime.now(UTC) - last_touched < _PROCESSING_STALE_AFTER:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                "This meeting is already being processed. Try again once it finishes.",
            )

    meeting.status = MeetingStatus.SUMMARIZING
    meeting.failure_reason = None
    await db.commit()
    await db.refresh(meeting)

    dispatch_task(str(meeting.id), reprocess=True)
    return meeting


@router.get("/{meeting_id}/export/{fmt}")
async def export_meeting_route(
    meeting_id: uuid.UUID,
    fmt: str,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> Response:
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == current_user.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found.")

    intelligence = meeting.intelligence or {}
    exportable = ExportableMeeting(
        title=meeting.title,
        status=meeting.status.value,
        created_at=meeting.created_at,
        transcript_text=meeting.transcript_text,
        executive_summary=meeting.executive_summary,
        decisions=intelligence.get("decisions", []),
        action_items=intelligence.get("action_items", []),
        risks=intelligence.get("risks", []),
        deadlines=intelligence.get("deadlines", []),
        open_questions=intelligence.get("open_questions", []),
        sentiment=intelligence.get("sentiment"),
    )

    try:
        content, content_type = export_meeting(exportable, fmt)
    except ValueError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, str(exc)) from exc

    safe_title = "".join(c if c.isalnum() or c in "-_" else "_" for c in meeting.title)[:100]
    filename = f"{safe_title}.{fmt}"
    return Response(
        content=content,
        media_type=content_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


class GitHubSyncRequest(BaseModel):
    repo: str | None = None  # "owner/name" -- falls back to GITHUB_DEFAULT_REPO


class SyncedIssue(BaseModel):
    action_item_index: int
    issue_number: int
    issue_url: str
    title: str


class GitHubSyncResponse(BaseModel):
    repo: str
    created: list[SyncedIssue]
    already_synced: list[SyncedIssue]


@router.post("/{meeting_id}/integrations/github/sync", response_model=GitHubSyncResponse)
async def sync_github_issues(
    meeting_id: uuid.UUID,
    payload: GitHubSyncRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> GitHubSyncResponse:
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == current_user.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found.")

    if meeting.status != MeetingStatus.COMPLETED or not meeting.intelligence:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Meeting has not finished processing yet -- no action items to sync.",
        )

    action_items = meeting.intelligence.get("action_items", [])
    if not action_items:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This meeting has no action items.")

    repo = payload.repo or settings.GITHUB_DEFAULT_REPO
    if not repo:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "No GitHub repo specified and GITHUB_DEFAULT_REPO is not configured.",
        )

    try:
        integration = GitHubIntegration()
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    # Idempotency: re-running sync must not create duplicate issues for
    # action items already synced in a prior call (including a prior call
    # that partially failed partway through).
    existing_synced = meeting.intelligence.get("github_issues", [])
    already_synced_indices = {entry["action_item_index"] for entry in existing_synced}
    already_synced = [SyncedIssue(**entry) for entry in existing_synced]

    newly_created: list[SyncedIssue] = []
    sync_error: str | None = None
    try:
        for index, item in enumerate(action_items):
            if index in already_synced_indices:
                continue

            issue_title = f"[Meeting] {item.get('description', 'Untitled action item')}"[:250]
            issue_body = build_issue_body(
                action_item_description=item.get("description", ""),
                owner=item.get("owner"),
                due_date=item.get("due_date"),
                meeting_title=meeting.title,
            )
            created_issue = await integration.create_issue(
                repo=repo, title=issue_title, body=issue_body, labels=["meeting-action-item"]
            )
            newly_created.append(
                SyncedIssue(
                    action_item_index=index,
                    issue_number=created_issue.number,
                    issue_url=created_issue.url,
                    title=created_issue.title,
                )
            )
    except GitHubIntegrationError as exc:
        sync_error = str(exc)
    finally:
        # Persist whatever succeeded even if a later item fails -- a retry
        # only attempts the remaining, unsynced action items.
        if newly_created:
            meeting.intelligence = {
                **meeting.intelligence,
                "github_issues": [e.model_dump() for e in already_synced + newly_created],
            }
            await record_audit_event(
                db,
                organization_id=current_user.organization_id,
                actor_user_id=current_user.id,
                action="github.issues_synced",
                detail=f"Created {len(newly_created)} GitHub issue(s) in {repo} for meeting {meeting.title}",
            )
            await db.commit()
            await db.refresh(meeting)

    if sync_error:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"GitHub sync partially failed after creating {len(newly_created)} issue(s): {sync_error}",
        )

    return GitHubSyncResponse(repo=repo, created=newly_created, already_synced=already_synced)


class JiraSyncRequest(BaseModel):
    project_key: str | None = None  # falls back to JIRA_DEFAULT_PROJECT_KEY


class SyncedJiraIssue(BaseModel):
    action_item_index: int
    issue_key: str
    issue_url: str
    summary: str


class JiraSyncResponse(BaseModel):
    project_key: str
    created: list[SyncedJiraIssue]
    already_synced: list[SyncedJiraIssue]


@router.post("/{meeting_id}/integrations/jira/sync", response_model=JiraSyncResponse)
async def sync_jira_issues(
    meeting_id: uuid.UUID,
    payload: JiraSyncRequest,
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> JiraSyncResponse:
    result = await db.execute(
        select(Meeting).where(
            Meeting.id == meeting_id,
            Meeting.organization_id == current_user.organization_id,
        )
    )
    meeting = result.scalar_one_or_none()
    if meeting is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Meeting not found.")

    if meeting.status != MeetingStatus.COMPLETED or not meeting.intelligence:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "Meeting has not finished processing yet -- no action items to sync.",
        )

    action_items = meeting.intelligence.get("action_items", [])
    if not action_items:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "This meeting has no action items.")

    project_key = payload.project_key or settings.JIRA_DEFAULT_PROJECT_KEY
    if not project_key:
        raise HTTPException(
            status.HTTP_400_BAD_REQUEST,
            "No Jira project key specified and JIRA_DEFAULT_PROJECT_KEY is not configured.",
        )

    try:
        integration = JiraIntegration()
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    # Idempotency: same pattern as the GitHub sync endpoint -- re-running
    # must not create duplicate issues for action items already synced,
    # including after a prior partial failure.
    existing_synced = meeting.intelligence.get("jira_issues", [])
    already_synced_indices = {entry["action_item_index"] for entry in existing_synced}
    already_synced = [SyncedJiraIssue(**entry) for entry in existing_synced]

    newly_created: list[SyncedJiraIssue] = []
    sync_error: str | None = None
    try:
        for index, item in enumerate(action_items):
            if index in already_synced_indices:
                continue

            summary = f"[Meeting] {item.get('description', 'Untitled action item')}"[:250]
            description_adf = build_adf_description(
                action_item_description=item.get("description", ""),
                owner=item.get("owner"),
                due_date=item.get("due_date"),
                meeting_title=meeting.title,
            )
            created_issue = await integration.create_issue(
                project_key=project_key, summary=summary, description_adf=description_adf
            )
            newly_created.append(
                SyncedJiraIssue(
                    action_item_index=index,
                    issue_key=created_issue.key,
                    issue_url=created_issue.url,
                    summary=created_issue.summary,
                )
            )
    except JiraIntegrationError as exc:
        sync_error = str(exc)
    finally:
        if newly_created:
            meeting.intelligence = {
                **meeting.intelligence,
                "jira_issues": [e.model_dump() for e in already_synced + newly_created],
            }
            await record_audit_event(
                db,
                organization_id=current_user.organization_id,
                actor_user_id=current_user.id,
                action="jira.issues_synced",
                detail=f"Created {len(newly_created)} Jira issue(s) in {project_key} for meeting {meeting.title}",
            )
            await db.commit()
            await db.refresh(meeting)

    if sync_error:
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY,
            f"Jira sync partially failed after creating {len(newly_created)} issue(s): {sync_error}",
        )

    return JiraSyncResponse(
        project_key=project_key, created=newly_created, already_synced=already_synced
    )