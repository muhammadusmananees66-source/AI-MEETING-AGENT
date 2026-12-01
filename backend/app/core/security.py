"""
Password hashing and JWT issuance/verification.

Kept isolated from route handlers so auth logic is independently testable
and swappable (e.g. moving from HS256 to RS256) without touching endpoints.
"""

from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from jose import JWTError, jwt
from passlib.context import CryptContext
from pydantic import BaseModel

from app.core.config import get_settings

settings = get_settings()

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")


class TokenPayload(BaseModel):
    sub: str  # user id
    org_id: str | None = None
    role: str | None = None
    type: Literal["access", "refresh"]
    exp: datetime


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def _create_token(
    subject: str,
    token_type: Literal["access", "refresh"],
    expires_delta: timedelta,
    org_id: str | None = None,
    role: str | None = None,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "org_id": org_id,
        "role": role,
        "type": token_type,
        "iat": now,
        "exp": now + expires_delta,
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def create_access_token(subject: str, org_id: str | None = None, role: str | None = None) -> str:
    return _create_token(
        subject,
        "access",
        timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES),
        org_id,
        role,
    )


def create_refresh_token(subject: str, org_id: str | None = None, role: str | None = None) -> str:
    return _create_token(
        subject,
        "refresh",
        timedelta(minutes=settings.REFRESH_TOKEN_EXPIRE_MINUTES),
        org_id,
        role,
    )


class InvalidTokenError(Exception):
    pass


def decode_token(token: str) -> TokenPayload:
    try:
        raw = jwt.decode(token, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        return TokenPayload(**raw)
    except (JWTError, ValueError) as exc:
        raise InvalidTokenError("Could not validate credentials") from exc


class OAuthStatePayload(BaseModel):
    provider: str
    nonce: str
    exp: datetime


def create_oauth_state(provider: str) -> str:
    """Signed, short-lived, stateless CSRF token for the OAuth redirect
    round-trip. No server-side session store needed -- the token itself
    carries everything required to verify it came from us and hasn't
    expired, so this works fine across multiple stateless API replicas."""
    import secrets

    now = datetime.now(UTC)
    payload = {
        "provider": provider,
        "nonce": secrets.token_urlsafe(16),
        "purpose": "oauth_state",
        "exp": now + timedelta(minutes=10),
    }
    return jwt.encode(payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def verify_oauth_state(state: str, expected_provider: str) -> None:
    try:
        raw = jwt.decode(state, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
    except JWTError as exc:
        raise InvalidTokenError("Invalid or expired OAuth state.") from exc

    if raw.get("purpose") != "oauth_state" or raw.get("provider") != expected_provider:
        raise InvalidTokenError("OAuth state does not match this request.")
