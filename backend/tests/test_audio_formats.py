import pytest

from app.services.transcription import normalize_audio_mimetype


@pytest.mark.parametrize(
    "content_type,filename,expected",
    [
        ("audio/mpeg", "a.mp3", "audio/mpeg"),
        ("audio/ogg", "voice-message.ogg", "audio/ogg"),
        ("audio/ogg; codecs=opus", "v.ogg", "audio/ogg"),
        ("application/octet-stream", "voice-message.ogg", "audio/ogg"),
        ("", "note.OPUS", "audio/ogg"),
        (None, "memo.m4a", "audio/x-m4a"),
        ("application/octet-stream", "talk.flac", "audio/flac"),
        ("video/webm", "rec.webm", "video/webm"),
        ("audio/wav", "x.wav", "audio/wav"),
    ],
)
def test_supported_audio_is_recognised(content_type, filename, expected):
    assert normalize_audio_mimetype(content_type, filename) == expected


@pytest.mark.parametrize(
    "content_type,filename",
    [("text/plain", "notes.txt"), ("application/pdf", "a.pdf"), ("application/octet-stream", "x")],
)
def test_non_audio_is_rejected(content_type, filename):
    assert normalize_audio_mimetype(content_type, filename) is None


async def test_ogg_with_generic_content_type_uploads_and_keeps_real_type(
    client, auth_headers, test_app
):
    _, fake_storage, dispatcher = test_app
    response = await client.post(
        "/api/v1/meetings",
        params={"title": "Voice"},
        files={"file": ("voice-message.ogg", b"OggS-fake", "application/octet-stream")},
        headers=auth_headers,
    )
    assert response.status_code == 201
    key = next(iter(fake_storage._store))
    assert fake_storage.get_content_type(key) == "audio/ogg"
    assert dispatcher.dispatched == [response.json()["id"]]
