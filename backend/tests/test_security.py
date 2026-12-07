import time

import pytest

from app.core.security import (
    InvalidTokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)


def test_hash_password_is_not_plaintext():
    hashed = hash_password("mypassword")
    assert hashed != "mypassword"


def test_verify_password_correct():
    hashed = hash_password("mypassword")
    assert verify_password("mypassword", hashed) is True


def test_verify_password_incorrect():
    hashed = hash_password("mypassword")
    assert verify_password("wrongpassword", hashed) is False


def test_access_token_round_trip():
    token = create_access_token("user-123", org_id="org-456", role="member")
    payload = decode_token(token)
    assert payload.sub == "user-123"
    assert payload.org_id == "org-456"
    assert payload.type == "access"


def test_refresh_token_round_trip():
    token = create_refresh_token("user-123")
    payload = decode_token(token)
    assert payload.type == "refresh"


def test_decode_garbage_token_raises():
    with pytest.raises(InvalidTokenError):
        decode_token("not-a-real-token")


def test_decode_tampered_token_raises():
    token = create_access_token("user-123")
    tampered = token[:-2] + ("aa" if token[-2:] != "aa" else "bb")
    with pytest.raises(InvalidTokenError):
        decode_token(tampered)
