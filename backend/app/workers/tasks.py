"""
Background pipeline: download audio -> transcribe (Deepgram) -> extract
meeting intelligence (OpenAI) -> persist results.

Celery tasks are sync entry points; each wraps a single async function run
via `run_async` (see below) so the same async services (storage/
transcription/AI) used by the API layer are reused here without
duplication.
"""

import asyncio
import concurrent.futures
import logging
import tempfile
import time
from collections.abc import Coroutine
from pathlib import Path
from typing import Any, TypeVar

from sqlalchemy import select

from app.agents.graph import run_meeting_intelligence
from app.core.config import get_settings
from app.core.database import build_scoped_engine_and_sessionmaker
from app.core.metrics import MEETINGS_PROCESSED_TOTAL, TRANSCRIPTION_DURATION_SECONDS
from app.models.meeting import Meeting, MeetingStatus
from app.rag.indexing import delete_meeting_chunks, index_meeting_transcript
from app.services.notifications import (
    build_completion_message,
    build_failure_message,
    send_slack_notification,
)
from app.services.storage import get_storage_service
from app.services.transcription import get_transcription_provider
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)
settings = get_settings()

_T = TypeVar("_T")


def run_async(coro: "Coroutine[Any, Any, _T]") -> _T:
    """Run an async coroutine from this sync Celery task, safely whether
    or not an event loop is already running in the calling thread.

    Why this exists: on Render's free tier there is no separate Celery
    worker process (no paid background-worker service, no Redis to
    broker to), so CELERY_TASK_ALWAYS_EAGER=True makes Celery execute
    this task's body *inline*, inside the same OS thread and the same
    already-running asyncio event loop as the FastAPI request handler
    that called `.delay()`. A plain `asyncio.run(...)` refuses to start
    a second event loop on top of one that's already running and raises
    `RuntimeError: asyncio.run() cannot be called from a running event
    loop`.

    When there's no running loop (a real Celery worker process, or a
    script/test invoking the task directly), this just delegates to
    `asyncio.run` as before. When a loop IS already running, the
    coroutine is handed to a dedicated worker thread that gets a fresh
    event loop of its own, and we block the calling thread until it's
    done -- Celery's eager-mode caller is already a synchronous function,
    so blocking here is correct, not a performance regression.

    NOTE: because this may run the coroutine on a loop other than the
    app's main request loop, `_process_meeting` below must never reuse
    objects (DB engine/sessions, HTTP clients tied to a loop, etc.) that
    were created against that other loop -- see
    `build_scoped_engine_and_sessionmaker` in app/core/database.py.
    """
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        # No loop running in this thread -- the normal/original path.
        return asyncio.run(coro)
    else:
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            return pool.submit(asyncio.run, coro).result()


async def _analyze_and_index(db, meeting: Meeting, transcript_text: str) -> None:
    """Runs the agents over a transcript, stores the results, marks the
    meeting COMPLETED, and indexes the transcript for cross-meeting search.

    Shared by first-time processing and "Re-run analysis" so both behave
    identically. Indexing is done *before* the final commit so that a
    failure is recorded on the meeting (shown as a warning in the UI)
    instead of vanishing into the server log; it never fails the meeting.
    """
    agent_result = await run_meeting_intelligence(transcript_text)
    agent_errors = list(agent_result.get("agent_errors", []))

    try:
        # A re-run must not leave the previous run's chunks behind (they
        # would show up twice in answers).
        try:
            await delete_meeting_chunks(str(meeting.id))
        except Exception:  # noqa: BLE001 - nothing to clean up on a first run
            logger.info("No previous chunks removed for meeting %s", meeting.id)
        await index_meeting_transcript(
            meeting_id=str(meeting.id),
            organization_id=str(meeting.organization_id),
            title=meeting.title,
            transcript_text=transcript_text,
        )
    except Exception as exc:  # noqa: BLE001
        logger.exception("RAG indexing failed for meeting %s (non-fatal)", meeting.id)
        agent_errors.append({"agent": "search_indexing", "error": str(exc)[:500]})

    meeting.executive_summary = agent_result.get("executive_summary", "")
    meeting.intelligence = {
        "decisions": agent_result.get("decisions", []),
        "action_items": agent_result.get("action_items", []),
        "risks": agent_result.get("risks", []),
        "deadlines": agent_result.get("deadlines", []),
        "open_questions": agent_result.get("open_questions", []),
        "sentiment": agent_result.get("sentiment", "neutral"),
        "agent_errors": agent_errors,
        "provenance": agent_result.get("provenance", {}),
    }
    meeting.failure_reason = None
    meeting.status = MeetingStatus.COMPLETED
    await db.commit()


async def _process_meeting(meeting_id: str) -> None:
    # Build a DB engine/session factory scoped to whatever event loop is
    # actually running this coroutine (see build_scoped_engine_and_
    # sessionmaker's docstring for why this can't be the shared
    # app.core.database.AsyncSessionLocal singleton: that one is bound to
    # the FastAPI/uvicorn request loop, and in eager-mode Celery this
    # coroutine may be running on a different loop in a worker thread).
    # Disposed in `finally` so we don't leak a connection pool per task.
    scoped_engine, ScopedSessionLocal = build_scoped_engine_and_sessionmaker()
    try:
        async with ScopedSessionLocal() as db:
            result = await db.execute(select(Meeting).where(Meeting.id == meeting_id))
            meeting = result.scalar_one_or_none()
            if meeting is None:
                logger.warning("Meeting %s not found; skipping processing.", meeting_id)
                return

            try:
                meeting.status = MeetingStatus.TRANSCRIBING
                await db.commit()

                storage = get_storage_service()
                with tempfile.TemporaryDirectory() as tmp_dir:
                    audio_path = Path(tmp_dir) / "audio"
                    storage.download_to_path(meeting.audio_storage_key, str(audio_path))
                    audio_bytes = audio_path.read_bytes()
                try:
                    mimetype = storage.get_content_type(meeting.audio_storage_key) or "audio/mpeg"
                except Exception:  # noqa: BLE001 - fall back to the most common type
                    mimetype = "audio/mpeg"

                provider = get_transcription_provider()
                transcription_start = time.perf_counter()
                transcription = await provider.transcribe(audio_bytes, mimetype=mimetype)
                TRANSCRIPTION_DURATION_SECONDS.labels(
                    provider=settings.TRANSCRIPTION_PROVIDER
                ).observe(time.perf_counter() - transcription_start)

                meeting.transcript_text = transcription.full_text
                meeting.transcript_segments = [
                    {"speaker": s.speaker, "start": s.start, "end": s.end, "text": s.text}
                    for s in transcription.segments
                ]
                meeting.status = MeetingStatus.TRANSCRIBED
                await db.commit()

                meeting.status = MeetingStatus.SUMMARIZING
                await db.commit()

                await _analyze_and_index(db, meeting, transcription.full_text)

                await send_slack_notification(
                    build_completion_message(
                        meeting.title, str(meeting.id), settings.APP_BASE_URL
                    )
                )
                MEETINGS_PROCESSED_TOTAL.labels(status="completed").inc()

            except Exception as exc:  # noqa: BLE001 - pipeline must never raise unhandled
                logger.exception("Meeting processing failed for %s", meeting_id)
                meeting.status = MeetingStatus.FAILED
                meeting.failure_reason = str(exc)[:2000]
                await db.commit()
                MEETINGS_PROCESSED_TOTAL.labels(status="failed").inc()
                await send_slack_notification(
                    build_failure_message(
                        meeting.title, str(meeting.id), str(exc), settings.APP_BASE_URL
                    )
                )
                raise
    finally:
        await scoped_engine.dispose()


@celery_app.task(name="process_meeting", bind=True, max_retries=2, default_retry_delay=30)
def process_meeting(self, meeting_id: str) -> None:
    try:
        run_async(_process_meeting(meeting_id))
    except Exception as exc:  # noqa: BLE001
        raise self.retry(exc=exc) from exc


async def _reprocess_meeting(meeting_id: str) -> None:
    """Re-runs the analysis (and search indexing) on an already-transcribed
    meeting. Uses the stored transcript, so no audio download and no
    transcription cost."""
    scoped_engine, ScopedSessionLocal = build_scoped_engine_and_sessionmaker()
    try:
        async with ScopedSessionLocal() as db:
            result = await db.execute(select(Meeting).where(Meeting.id == meeting_id))
            meeting = result.scalar_one_or_none()
            if meeting is None or not (meeting.transcript_text or "").strip():
                logger.warning("Meeting %s has no transcript; cannot re-run.", meeting_id)
                return
            try:
                meeting.status = MeetingStatus.SUMMARIZING
                await db.commit()
                await _analyze_and_index(db, meeting, meeting.transcript_text)
            except Exception as exc:  # noqa: BLE001
                logger.exception("Re-running analysis failed for %s", meeting_id)
                meeting.status = MeetingStatus.FAILED
                meeting.failure_reason = str(exc)[:2000]
                await db.commit()
                raise
    finally:
        await scoped_engine.dispose()


@celery_app.task(name="reprocess_meeting", bind=True, max_retries=0)
def reprocess_meeting(self, meeting_id: str) -> None:
    run_async(_reprocess_meeting(meeting_id))
