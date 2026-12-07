from urllib.parse import parse_qs, urlparse

from app.services.oauth import GoogleOAuthProvider, MicrosoftOAuthProvider, get_oauth_provider


def test_google_authorization_url_contains_required_params(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-google-client-id")

    provider = GoogleOAuthProvider()
    url = provider.build_authorization_url(state="test-state-123")

    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    assert parsed.netloc == "accounts.google.com"
    assert params["state"] == ["test-state-123"]
    assert params["response_type"] == ["code"]
    assert "email" in params["scope"][0]
    assert params["client_id"] == ["test-google-client-id"]


def test_microsoft_authorization_url_contains_required_params(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "MICROSOFT_CLIENT_ID", "test-microsoft-client-id")

    provider = MicrosoftOAuthProvider()
    url = provider.build_authorization_url(state="test-state-456")

    parsed = urlparse(url)
    params = parse_qs(parsed.query)

    assert "login.microsoftonline.com" in parsed.netloc
    assert params["state"] == ["test-state-456"]
    assert params["client_id"] == ["test-microsoft-client-id"]


def test_get_oauth_provider_returns_correct_client():
    assert isinstance(get_oauth_provider("google"), GoogleOAuthProvider)
    assert isinstance(get_oauth_provider("microsoft"), MicrosoftOAuthProvider)


def test_get_oauth_provider_rejects_unknown():
    import pytest

    with pytest.raises(ValueError, match="Unknown OAuth provider"):
        get_oauth_provider("facebook")


def test_google_provider_raises_when_unconfigured(monkeypatch):
    from app.core.config import get_settings

    settings = get_settings()
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", None)

    import pytest

    from app.services.oauth import GoogleOAuthProvider

    with pytest.raises(RuntimeError, match="not configured"):
        GoogleOAuthProvider()