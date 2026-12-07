import uuid

from sqlalchemy import select

from app.models.meeting import Meeting, MeetingStatus


async def _upload(client, headers, sample_audio_file):
    file_obj, filename, content_type = sample_audio_file
    response = await client.post(
        "/api/v1/meetings",
        params={"title": "Planning"},
        files={"file": (filename, file_obj, content_type)},
        headers=headers,
    )
    assert response.status_code == 201
    return response.json()["id"]


async def _set(db_session, meeting_id, **fields):
    meeting = (
        await db_session.execute(select(Meeting).where(Meeting.id == uuid.UUID(meeting_id)))
    ).scalar_one()
    for key, value in fields.items():
        setattr(meeting, key, value)
    await db_session.commit()


async def test_reprocess_requires_auth(client):
    response = await client.post(f"/api/v1/meetings/{uuid.uuid4()}/reprocess")
    assert response.status_code == 401


async def test_reprocess_dispatches_for_meeting_with_transcript(
    client, auth_headers, sample_audio_file, test_app, db_session
):
    _, _, dispatcher = test_app
    meeting_id = await _upload(client, auth_headers, sample_audio_file)
    await _set(
        db_session,
        meeting_id,
        transcript_text="We decided to ship on Friday.",
        status=MeetingStatus.COMPLETED,
    )

    response = await client.post(f"/api/v1/meetings/{meeting_id}/reprocess", headers=auth_headers)

    assert response.status_code == 200
    assert response.json()["status"] == "summarizing"
    assert dispatcher.reprocessed == [meeting_id]


async def test_reprocess_rejected_without_transcript(
    client, auth_headers, sample_audio_file, test_app
):
    _, _, dispatcher = test_app
    meeting_id = await _upload(client, auth_headers, sample_audio_file)

    response = await client.post(f"/api/v1/meetings/{meeting_id}/reprocess", headers=auth_headers)

    assert response.status_code == 409
    assert dispatcher.reprocessed == []


async def test_reprocess_unknown_meeting_404(client, auth_headers):
    response = await client.post(f"/api/v1/meetings/{uuid.uuid4()}/reprocess", headers=auth_headers)
    assert response.status_code == 404


async def test_reprocess_rejected_while_actively_processing(
    client, auth_headers, sample_audio_file, test_app, db_session
):
    _, _, dispatcher = test_app
    meeting_id = await _upload(client, auth_headers, sample_audio_file)
    await _set(db_session, meeting_id, transcript_text="hello", status=MeetingStatus.SUMMARIZING)

    response = await client.post(f"/api/v1/meetings/{meeting_id}/reprocess", headers=auth_headers)

    assert response.status_code == 409
    assert dispatcher.reprocessed == []
