import enum
import uuid

from sqlalchemy import Boolean, Enum, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base
from app.core.types import GUID
from app.models.mixins import TimestampMixin, UUIDPKMixin


class UserRole(enum.StrEnum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class OAuthProvider(enum.StrEnum):
    GOOGLE = "google"
    MICROSOFT = "microsoft"


class User(UUIDPKMixin, TimestampMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        UniqueConstraint("oauth_provider", "oauth_subject", name="uq_users_oauth_identity"),
    )

    email: Mapped[str] = mapped_column(String(320), unique=True, index=True, nullable=False)
    # Nullable: OAuth-only accounts (Google/Microsoft) never set a local
    # password. Password-based login checks for this being non-null first.
    hashed_password: Mapped[str | None] = mapped_column(String(255), nullable=True)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # values_callable is required here: SQLAlchemy's Enum type defaults to
    # storing a Python Enum member's .name ("OWNER") rather than its .value
    # ("owner"), even for a StrEnum. The Postgres enum type created by the
    # Alembic migration (0001_initial_schema.py) only accepts the lowercase
    # values ("owner", "admin", "member"), so without this the INSERT fails
    # with asyncpg.exceptions.InvalidTextRepresentationError against real
    # Postgres -- invisible under pytest's SQLite backend, since SQLite has
    # no native enum type and SQLAlchemy generates its CHECK constraint from
    # the same (buggy) default mapping, so client and schema always agreed
    # with each other there even though both were wrong relative to Postgres.
    role: Mapped[UserRole] = mapped_column(
        Enum(UserRole, name="user_role", values_callable=lambda enum_cls: [e.value for e in enum_cls]),
        default=UserRole.MEMBER,
        nullable=False,
    )

    oauth_provider: Mapped[OAuthProvider | None] = mapped_column(
        Enum(
            OAuthProvider,
            name="oauth_provider",
            values_callable=lambda enum_cls: [e.value for e in enum_cls],
        ),
        nullable=True,
    )
    oauth_subject: Mapped[str | None] = mapped_column(String(255), nullable=True)

    organization_id: Mapped[uuid.UUID] = mapped_column(
        GUID(), ForeignKey("organizations.id"), nullable=False
    )
    organization: Mapped["Organization"] = relationship(back_populates="users")  # noqa: F821

    meetings: Mapped[list["Meeting"]] = relationship(back_populates="owner")  # noqa: F821