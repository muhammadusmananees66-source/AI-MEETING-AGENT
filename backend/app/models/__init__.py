"""
Re-export all ORM model classes here so that importing `app.models` (as a
package) is enough to register every mapped class with SQLAlchemy's
declarative `Base.metadata` and mapper registry -- not just whichever
individual model modules happen to have been imported directly elsewhere.

Why this matters: `Meeting.organization` and `Meeting.owner` are declared
with *string* forward references (`Mapped["Organization"]`, `Mapped["User"]`)
so `meeting.py` doesn't need a circular import. SQLAlchemy only resolves
those strings when it configures all mappers, which happens lazily on
first use -- and it can only find `Organization` if something, somewhere,
already imported `app.models.organization` into the process. The FastAPI
web process happens to import most models indirectly through its route
modules, but a plain Celery worker process (when CELERY_TASK_ALWAYS_EAGER
is eventually turned off and a real worker process is introduced) imports
only `app.workers.tasks`, which never touches `Organization` directly --
causing `InvalidRequestError: expression 'Organization' failed to locate
a name` the first time a relationship is touched there. Importing every
model in this __init__.py, and importing `app.models` (not just the one
submodule needed) wherever models are used, makes mapper configuration
deterministic regardless of which process or entry point runs first.
"""

from app.models.audit_log import AuditLog
from app.models.meeting import Meeting, MeetingStatus
from app.models.organization import Organization
from app.models.user import OAuthProvider, User, UserRole

__all__ = [
    "AuditLog",
    "Meeting",
    "MeetingStatus",
    "Organization",
    "OAuthProvider",
    "User",
    "UserRole",
]