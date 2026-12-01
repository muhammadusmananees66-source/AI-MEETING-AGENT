import enum
import uuid

from sqlalchemy import Enum, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import GUID, JSONEncoded
from app.models.mixins import TimestampMixin, UUIDPKMixin


class MeetingStatus(enum.StrEnum):
    UPLOADED = "uploaded"
    TRANSCRIBING = "transcribing"
    TRANSCRIBED = "transcribed"
    SUMMARIZING = "summarizing"
    COMPLETED = "completed"
    FAILED = "failed"


class Meeting(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "meetings"

    title: Mapped[str] = mapped_column(String(500), nullable=False)
    status: Mapped[MeetingStatus] = mapped_column(
        Enum(
            MeetingStatus, 
            name="meeting_status",
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),       
        default=MeetingStatus.UPLOADED,
        nullable=False,
    )

    audio_storage_key: Mapped[str] = mapped_column(String(1024), nullable=False)

    transcript_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # List of {speaker, start, end, text} segments from diarization
    transcript_segments: Mapped[list | None] = mapped_column(JSONEncoded(), nullable=True)

    executive_summary: Mapped[str | None] = mapped_column(Text, nullable=True)
    # Structured output from the AI summary service:
    # {decisions: [...], action_items: [...], risks: [...], deadlines: [...]}
    intelligence: Mapped[dict | None] = mapped_column(JSONEncoded(), nullable=True)

    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False
    )
    owner_id: Mapped[uuid.UUID] = mapped_column(GUID(), ForeignKey("users.id"), nullable=False)

    organization: Mapped["Organization"] = relationship(back_populates="meetings")  # noqa: F821
    owner: Mapped["User"] = relationship(back_populates="meetings")  # noqa: F821
