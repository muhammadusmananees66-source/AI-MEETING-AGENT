# 1. supports actual render and 2 supports demo render



# """
# Speech-to-text abstraction.

# `TranscriptionProvider` is the interface the rest of the app depends on, so
# swapping Deepgram for Whisper/AssemblyAI later is a config change, not a
# rewrite. Deepgram is implemented first: it returns diarization, punctuation,
# and word-level timestamps from a single prerecorded-audio API call, which is
# exactly the shape `Meeting.transcript_segments` expects.
# """

# from abc import ABC, abstractmethod
# from dataclasses import dataclass

# import httpx

# from app.core.config import get_settings

# settings = get_settings()

# DEEPGRAM_PRERECORDED_URL = "https://api.deepgram.com/v1/listen"


# @dataclass
# class TranscriptSegment:
#     speaker: str
#     start: float
#     end: float
#     text: str


# @dataclass
# class TranscriptionResult:
#     full_text: str
#     segments: list[TranscriptSegment]


# class TranscriptionProvider(ABC):
#     @abstractmethod
#     async def transcribe(self, audio_bytes: bytes, mimetype: str) -> TranscriptionResult: ...


# class DeepgramProvider(TranscriptionProvider):
#     def __init__(self, api_key: str | None = None) -> None:
#         self.api_key = api_key or settings.DEEPGRAM_API_KEY
#         if not self.api_key:
#             raise RuntimeError(
#                 "DEEPGRAM_API_KEY is not configured. Set it via environment variable."
#             )

#     async def transcribe(self, audio_bytes: bytes, mimetype: str) -> TranscriptionResult:
#         params = {
#             "diarize": "true",
#             "punctuate": "true",
#             "utterances": "true",
#             "smart_format": "true",
#             "model": "nova-2",
#         }
#         headers = {
#             "Authorization": f"Token {self.api_key}",
#             "Content-Type": mimetype,
#         }
#         async with httpx.AsyncClient(timeout=600) as client:
#             response = await client.post(
#                 DEEPGRAM_PRERECORDED_URL, params=params, headers=headers, content=audio_bytes
#             )
#             response.raise_for_status()
#             data = response.json()

#         return self._parse_response(data)

#     @staticmethod
#     def _parse_response(data: dict) -> TranscriptionResult:
#         results = data.get("results", {})
#         channels = results.get("channels", [])
#         if not channels:
#             return TranscriptionResult(full_text="", segments=[])

#         alternative = channels[0]["alternatives"][0]
#         full_text = alternative.get("transcript", "")

#         segments: list[TranscriptSegment] = []
#         for utterance in results.get("utterances", []):
#             segments.append(
#                 TranscriptSegment(
#                     speaker=f"Speaker {utterance.get('speaker', 0)}",
#                     start=utterance.get("start", 0.0),
#                     end=utterance.get("end", 0.0),
#                     text=utterance.get("transcript", ""),
#                 )
#             )
#         return TranscriptionResult(full_text=full_text, segments=segments)


# def get_transcription_provider() -> TranscriptionProvider:
#     if settings.TRANSCRIPTION_PROVIDER == "deepgram":
#         return DeepgramProvider()
#     raise NotImplementedError(
#         f"Transcription provider '{settings.TRANSCRIPTION_PROVIDER}' is not implemented yet. "
#         "Implement it as a TranscriptionProvider subclass and register it here."
#     )




"""
Speech-to-text abstraction.

`TranscriptionProvider` is the interface the rest of the app depends on, so
swapping Deepgram for Whisper/AssemblyAI later is a config change, not a
rewrite. Deepgram is implemented first: it returns diarization, punctuation,
and word-level timestamps from a single prerecorded-audio API call, which is
exactly the shape `Meeting.transcript_segments` expects.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass

import httpx

from app.core.config import get_settings

settings = get_settings()

DEEPGRAM_PRERECORDED_URL = "https://api.deepgram.com/v1/listen"
# Groq hosts Whisper (STT) and Llama (LLM) inference free, with no credit
# card required at signup -- unlike Deepgram/OpenAI, which both require
# billing on file even for light usage. Both endpoints below are
# OpenAI-SDK-compatible, which is what keeps this a config change rather
# than a rewrite (see app/agents/graph.py and app/agents/base.py for the
# LLM side of the same pattern).
GROQ_TRANSCRIPTION_URL = "https://api.groq.com/openai/v1/audio/transcriptions"

# Groq's (OpenAI-compatible) Whisper endpoint determines the audio
# container/codec primarily from the *filename extension* in the
# multipart upload, not from the mimetype field alone -- a filename with
# no recognized extension (e.g. just "audio") is rejected outright with
# "400 Bad Request" before any actual transcription is attempted. This
# maps the content types this app already accepts at upload time (see
# normalize_audio_mimetype below) to an extension
# Groq/Whisper recognizes, so the uploaded filename always carries one.
_MIMETYPE_TO_EXTENSION = {
    "audio/mpeg": "mp3",
    "audio/mp3": "mp3",
    "audio/mpga": "mp3",
    "audio/wav": "wav",
    "audio/x-wav": "wav",
    "audio/wave": "wav",
    "audio/vnd.wave": "wav",
    "audio/mp4": "mp4",
    "video/mp4": "mp4",
    "audio/webm": "webm",
    "video/webm": "webm",
    "audio/x-m4a": "m4a",
    "audio/m4a": "m4a",
    "audio/ogg": "ogg",
    "audio/x-ogg": "ogg",
    "application/ogg": "ogg",
    "audio/opus": "ogg",
    "audio/flac": "flac",
    "audio/x-flac": "flac",
}

# Browsers and phones frequently report an empty or generic content type
# ("application/octet-stream") for .ogg / .opus / .m4a voice recordings, so
# the file extension is the fallback way to recognise them. These are the
# formats Groq's Whisper endpoint can actually decode.
_EXTENSION_TO_MIMETYPE = {
    "mp3": "audio/mpeg",
    "mpeg": "audio/mpeg",
    "mpga": "audio/mpeg",
    "wav": "audio/wav",
    "m4a": "audio/x-m4a",
    "mp4": "audio/mp4",
    "ogg": "audio/ogg",
    "oga": "audio/ogg",
    "opus": "audio/ogg",
    "webm": "audio/webm",
    "flac": "audio/flac",
}

SUPPORTED_AUDIO_FORMATS = "MP3, WAV, M4A, MP4, OGG, OPUS, WebM, FLAC"


def normalize_audio_mimetype(content_type: str | None, filename: str | None) -> str | None:
    """Returns a content type we can transcribe, or None if the file is not
    a supported audio format. Trusts a recognised content type first, then
    falls back to the filename extension."""
    declared = (content_type or "").split(";")[0].strip().lower()
    if declared in _MIMETYPE_TO_EXTENSION:
        return declared
    extension = (filename or "").rsplit(".", 1)[-1].strip().lower() if "." in (filename or "") else ""
    return _EXTENSION_TO_MIMETYPE.get(extension)


def _filename_for_mimetype(mimetype: str) -> str:
    extension = _MIMETYPE_TO_EXTENSION.get(mimetype, "mp3")
    return f"audio.{extension}"


@dataclass
class TranscriptSegment:
    speaker: str
    start: float
    end: float
    text: str


@dataclass
class TranscriptionResult:
    full_text: str
    segments: list[TranscriptSegment]


class TranscriptionProvider(ABC):
    @abstractmethod
    async def transcribe(self, audio_bytes: bytes, mimetype: str) -> TranscriptionResult: ...


class DeepgramProvider(TranscriptionProvider):
    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or settings.DEEPGRAM_API_KEY
        if not self.api_key:
            raise RuntimeError(
                "DEEPGRAM_API_KEY is not configured. Set it via environment variable."
            )

    async def transcribe(self, audio_bytes: bytes, mimetype: str) -> TranscriptionResult:
        params = {
            "diarize": "true",
            "punctuate": "true",
            "utterances": "true",
            "smart_format": "true",
            "model": "nova-2",
        }
        headers = {
            "Authorization": f"Token {self.api_key}",
            "Content-Type": mimetype,
        }
        async with httpx.AsyncClient(timeout=600) as client:
            response = await client.post(
                DEEPGRAM_PRERECORDED_URL, params=params, headers=headers, content=audio_bytes
            )
            response.raise_for_status()
            data = response.json()

        return self._parse_response(data)

    @staticmethod
    def _parse_response(data: dict) -> TranscriptionResult:
        results = data.get("results", {})
        channels = results.get("channels", [])
        if not channels:
            return TranscriptionResult(full_text="", segments=[])

        alternative = channels[0]["alternatives"][0]
        full_text = alternative.get("transcript", "")

        segments: list[TranscriptSegment] = []
        for utterance in results.get("utterances", []):
            segments.append(
                TranscriptSegment(
                    speaker=f"Speaker {utterance.get('speaker', 0)}",
                    start=utterance.get("start", 0.0),
                    end=utterance.get("end", 0.0),
                    text=utterance.get("transcript", ""),
                )
            )
        return TranscriptionResult(full_text=full_text, segments=segments)


class GroqProvider(TranscriptionProvider):
    """Free STT via Groq's hosted Whisper endpoint -- no local model, no
    RAM/disk footprint on the deployed instance, just an HTTP call (same
    shape as DeepgramProvider). Trade-off, stated plainly: Groq's
    OpenAI-compatible transcription endpoint returns a flat transcript
    without speaker diarization, so every segment is attributed to a
    single generic speaker rather than Deepgram's per-speaker labels."""

    def __init__(self, api_key: str | None = None) -> None:
        self.api_key = api_key or settings.GROQ_API_KEY
        if not self.api_key:
            raise RuntimeError("GROQ_API_KEY is not configured. Set it via environment variable.")

    async def transcribe(self, audio_bytes: bytes, mimetype: str) -> TranscriptionResult:
        headers = {"Authorization": f"Bearer {self.api_key}"}
        # The filename MUST carry a real audio extension (see
        # _filename_for_mimetype's docstring-comment above) -- a bare
        # "audio" with no extension is what was causing every upload to
        # fail with 400 Bad Request regardless of the actual audio content.
        filename = _filename_for_mimetype(mimetype)
        files = {"file": (filename, audio_bytes, mimetype)}
        data = {
            "model": settings.GROQ_WHISPER_MODEL,
            "response_format": "verbose_json",
            "timestamp_granularities[]": "segment",
        }
        async with httpx.AsyncClient(timeout=600) as client:
            response = await client.post(
                GROQ_TRANSCRIPTION_URL, headers=headers, files=files, data=data
            )
            response.raise_for_status()
            payload = response.json()

        full_text = payload.get("text", "")
        segments = [
            TranscriptSegment(
                speaker="Speaker",
                start=seg.get("start", 0.0),
                end=seg.get("end", 0.0),
                text=seg.get("text", "").strip(),
            )
            for seg in payload.get("segments", [])
        ]
        return TranscriptionResult(full_text=full_text, segments=segments)


def get_transcription_provider() -> TranscriptionProvider:
    if settings.TRANSCRIPTION_PROVIDER == "deepgram":
        return DeepgramProvider()
    if settings.TRANSCRIPTION_PROVIDER == "groq":
        return GroqProvider()
    raise NotImplementedError(
        f"Transcription provider '{settings.TRANSCRIPTION_PROVIDER}' is not implemented yet. "
        "Implement it as a TranscriptionProvider subclass and register it here."
    )