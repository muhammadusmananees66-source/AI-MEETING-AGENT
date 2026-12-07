import time

import pytest
from jose import jwt

from app.core.config import get_settings
from app.core.security import InvalidTokenError, create_oauth_state, verify_oauth_state

settings = get_settings()


def test_create_and_verify_oauth_state_round_trip():
    state = create_oauth_state("google")
    verify_oauth_state(state, expected_provider="google")  # should not raise


def test_verify_rejects_provider_mismatch():
    state = create_oauth_state("google")
    with pytest.raises(InvalidTokenError):
        verify_oauth_state(state, expected_provider="microsoft")


def test_verify_rejects_garbage_state():
    with pytest.raises(InvalidTokenError):
        verify_oauth_state("not-a-real-token", expected_provider="google")


def test_verify_rejects_expired_state():
    from datetime import UTC, datetime, timedelta

    import jose.jwt as jose_jwt

    expired_payload = {
        "provider": "google",
        "nonce": "abc",
        "purpose": "oauth_state",
        "exp": datetime.now(UTC) - timedelta(minutes=1),
    }
    expired_token = jose_jwt.encode(
        expired_payload, settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM
    )
    with pytest.raises(InvalidTokenError):
        verify_oauth_state(expired_token, expected_provider="google")


def test_verify_rejects_token_with_wrong_purpose():
    from app.core.security import create_access_token

    # An access token is a validly-signed JWT but was never meant to be an
    # OAuth state token -- it must be rejected.
    token = create_access_token("some-user-id")
    with pytest.raises(InvalidTokenError):
        verify_oauth_state(token, expected_provider="google")


def test_two_states_for_same_provider_are_different():
    state1 = create_oauth_state("google")
    state2 = create_oauth_state("google")
    assert state1 != state2
