from urllib.parse import parse_qs, urlparse

import pytest

from app.services.oauth import OAuthUserInfo


class FakeOAuthClient:
    def __init__(self, user_info: OAuthUserInfo, fail: bool = False):
        self._user_info = user_info
        self._fail = fail

    def build_authorization_url(self, state: str) -> str:
        return f"https://fake-provider.example.com/authorize?state={state}"

    async def exchange_code_for_token(self, code: str) -> str:
        if self._fail:
            raise RuntimeError("simulated token exchange failure")
        return "fake-access-token"

    async def fetch_user_info(self, access_token: str) -> OAuthUserInfo:
        return self._user_info


async def test_oauth_login_returns_authorization_url(client):
    response = await client.get("/api/v1/auth/oauth/google/login")
    assert response.status_code == 200
    assert "authorization_url" in response.json()
    assert "state=" in response.json()["authorization_url"]


async def test_oauth_login_rejects_unknown_provider(client):
    response = await client.get("/api/v1/auth/oauth/facebook/login")
    assert response.status_code == 404


async def test_oauth_callback_creates_new_user_and_redirects_with_tokens(client, monkeypatch):
    fake_user_info = OAuthUserInfo(
        subject="google-sub-abc", email="oauthnew@example.com", full_name="OAuth New"
    )
    monkeypatch.setattr(
        "app.api.routes.oauth.get_oauth_provider",
        lambda provider: FakeOAuthClient(fake_user_info),
    )

    from app.core.security import create_oauth_state

    state = create_oauth_state("google")

    response = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "fake-code", "state": state},
        follow_redirects=False,
    )

    assert response.status_code in (302, 307)
    location = response.headers["location"]
    parsed = urlparse(location)
    params = parse_qs(parsed.query)
    assert "access_token" in params
    assert "refresh_token" in params

    # The new user should now be able to use that access token.
    access_token = params["access_token"][0]
    me_response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {access_token}"}
    )
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "oauthnew@example.com"


async def test_oauth_callback_rejects_invalid_state(client, monkeypatch):
    fake_user_info = OAuthUserInfo(subject="x", email="x@example.com", full_name="X")
    monkeypatch.setattr(
        "app.api.routes.oauth.get_oauth_provider",
        lambda provider: FakeOAuthClient(fake_user_info),
    )

    response = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "fake-code", "state": "not-a-real-state"},
    )
    assert response.status_code == 400


async def test_oauth_callback_rejects_state_from_different_provider(client, monkeypatch):
    fake_user_info = OAuthUserInfo(subject="x", email="x@example.com", full_name="X")
    monkeypatch.setattr(
        "app.api.routes.oauth.get_oauth_provider",
        lambda provider: FakeOAuthClient(fake_user_info),
    )

    from app.core.security import create_oauth_state

    microsoft_state = create_oauth_state("microsoft")

    response = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "fake-code", "state": microsoft_state},
    )
    assert response.status_code == 400


async def test_oauth_callback_surfaces_provider_failure_as_502(client, monkeypatch):
    fake_user_info = OAuthUserInfo(subject="x", email="x@example.com", full_name="X")
    monkeypatch.setattr(
        "app.api.routes.oauth.get_oauth_provider",
        lambda provider: FakeOAuthClient(fake_user_info, fail=True),
    )

    from app.core.security import create_oauth_state

    state = create_oauth_state("google")

    response = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "fake-code", "state": state},
    )
    assert response.status_code == 502


async def test_oauth_callback_logs_in_existing_user_on_repeat(client, monkeypatch):
    fake_user_info = OAuthUserInfo(
        subject="google-sub-repeat", email="repeatlogin@example.com", full_name="Repeat"
    )
    monkeypatch.setattr(
        "app.api.routes.oauth.get_oauth_provider",
        lambda provider: FakeOAuthClient(fake_user_info),
    )
    from app.core.security import create_oauth_state

    first_state = create_oauth_state("google")
    first_response = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "code1", "state": first_state},
        follow_redirects=False,
    )
    first_params = parse_qs(urlparse(first_response.headers["location"]).query)

    second_state = create_oauth_state("google")
    second_response = await client.get(
        "/api/v1/auth/oauth/google/callback",
        params={"code": "code2", "state": second_state},
        follow_redirects=False,
    )
    second_params = parse_qs(urlparse(second_response.headers["location"]).query)

    # Different tokens (fresh JWTs each time), same underlying user.
    first_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {first_params['access_token'][0]}"},
    )
    second_me = await client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {second_params['access_token'][0]}"},
    )
    assert first_me.json()["id"] == second_me.json()["id"]
