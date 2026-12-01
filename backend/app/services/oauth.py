"""
OAuth2 "authorization code" flow clients for Google and Microsoft.

Deliberately implemented directly against each provider's OAuth2/OIDC
endpoints via httpx rather than through a generic library like Authlib:
there are exactly two providers, both flows are the standard 4-step
authorization-code exchange, and hand-rolling it here keeps the whole flow
in ~100 lines that are easy to read, test, and audit -- appropriate for two
providers. If a third/fourth provider gets added, revisit that trade-off.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

from app.core.config import get_settings

settings = get_settings()


@dataclass
class OAuthUserInfo:
    subject: str
    email: str
    full_name: str


class OAuthProviderClient(ABC):
    provider_name: str

    @abstractmethod
    def build_authorization_url(self, state: str) -> str: ...

    @abstractmethod
    async def exchange_code_for_token(self, code: str) -> str:
        """Returns an access token."""

    @abstractmethod
    async def fetch_user_info(self, access_token: str) -> OAuthUserInfo: ...


class GoogleOAuthProvider(OAuthProviderClient):
    provider_name = "google"

    AUTHORIZATION_ENDPOINT = "https://accounts.google.com/o/oauth2/v2/auth"
    TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
    USERINFO_ENDPOINT = "https://openidconnect.googleapis.com/v1/userinfo"

    def __init__(self) -> None:
        if not settings.GOOGLE_CLIENT_ID or not settings.GOOGLE_CLIENT_SECRET:
            raise RuntimeError("GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET are not configured.")
        self.client_id = settings.GOOGLE_CLIENT_ID
        self.client_secret = settings.GOOGLE_CLIENT_SECRET
        self.redirect_uri = settings.GOOGLE_REDIRECT_URI

    def build_authorization_url(self, state: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "access_type": "online",
            "prompt": "select_account",
        }
        return f"{self.AUTHORIZATION_ENDPOINT}?{urlencode(params)}"

    async def exchange_code_for_token(self, code: str) -> str:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                self.TOKEN_ENDPOINT,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            response.raise_for_status()
            return response.json()["access_token"]

    async def fetch_user_info(self, access_token: str) -> OAuthUserInfo:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                self.USERINFO_ENDPOINT, headers={"Authorization": f"Bearer {access_token}"}
            )
            response.raise_for_status()
            data = response.json()
        return OAuthUserInfo(
            subject=data["sub"], email=data["email"], full_name=data.get("name", data["email"])
        )


class MicrosoftOAuthProvider(OAuthProviderClient):
    provider_name = "microsoft"

    USERINFO_ENDPOINT = "https://graph.microsoft.com/v1.0/me"

    def __init__(self) -> None:
        if not settings.MICROSOFT_CLIENT_ID or not settings.MICROSOFT_CLIENT_SECRET:
            raise RuntimeError("MICROSOFT_CLIENT_ID / MICROSOFT_CLIENT_SECRET are not configured.")
        self.client_id = settings.MICROSOFT_CLIENT_ID
        self.client_secret = settings.MICROSOFT_CLIENT_SECRET
        self.redirect_uri = settings.MICROSOFT_REDIRECT_URI
        self.tenant_id = settings.MICROSOFT_TENANT_ID

    @property
    def authorization_endpoint(self) -> str:
        return f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/authorize"

    @property
    def token_endpoint(self) -> str:
        return f"https://login.microsoftonline.com/{self.tenant_id}/oauth2/v2.0/token"

    def build_authorization_url(self, state: str) -> str:
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "response_mode": "query",
            "scope": "openid email profile User.Read",
            "state": state,
        }
        return f"{self.authorization_endpoint}?{urlencode(params)}"

    async def exchange_code_for_token(self, code: str) -> str:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.post(
                self.token_endpoint,
                data={
                    "code": code,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                    "grant_type": "authorization_code",
                },
            )
            response.raise_for_status()
            return response.json()["access_token"]

    async def fetch_user_info(self, access_token: str) -> OAuthUserInfo:
        async with httpx.AsyncClient(timeout=15) as client:
            response = await client.get(
                self.USERINFO_ENDPOINT, headers={"Authorization": f"Bearer {access_token}"}
            )
            response.raise_for_status()
            data = response.json()
        # Personal Microsoft accounts often lack `mail`; fall back to the
        # sign-in identifier, which is always present.
        email = data.get("mail") or data["userPrincipalName"]
        return OAuthUserInfo(
            subject=data["id"], email=email, full_name=data.get("displayName", email)
        )


def get_oauth_provider(provider_name: str) -> OAuthProviderClient:
    if provider_name == "google":
        return GoogleOAuthProvider()
    if provider_name == "microsoft":
        return MicrosoftOAuthProvider()
    raise ValueError(f"Unknown OAuth provider '{provider_name}'.")
