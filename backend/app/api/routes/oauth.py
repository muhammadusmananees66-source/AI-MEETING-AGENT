from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    create_oauth_state,
    create_refresh_token,
    verify_oauth_state,
)
from app.models.user import OAuthProvider
from app.services.oauth import get_oauth_provider
from app.services.oauth_accounts import get_or_create_oauth_user

router = APIRouter(prefix="/auth/oauth", tags=["oauth"])
settings = get_settings()

SUPPORTED_PROVIDERS = {"google", "microsoft"}


class AuthorizationUrlResponse(BaseModel):
    authorization_url: str


def _validate_provider(provider: str) -> None:
    if provider not in SUPPORTED_PROVIDERS:
        raise HTTPException(
            status.HTTP_404_NOT_FOUND,
            f"Unknown OAuth provider '{provider}'. Supported: {sorted(SUPPORTED_PROVIDERS)}",
        )


@router.get("/{provider}/login", response_model=AuthorizationUrlResponse)
async def oauth_login(provider: str) -> AuthorizationUrlResponse:
    """Returns the provider's authorization URL for the frontend to redirect
    the browser to. (Not a 302 itself: a JSON API returning a URL lets the
    frontend control the redirect explicitly, which is easier to test and
    avoids surprising CORS/redirect behavior from a fetch() call.)"""
    _validate_provider(provider)
    try:
        client = get_oauth_provider(provider)
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    state = create_oauth_state(provider)
    return AuthorizationUrlResponse(authorization_url=client.build_authorization_url(state))


@router.get("/{provider}/callback")
async def oauth_callback(
    provider: str,
    code: str = Query(...),
    state: str = Query(...),
    db: AsyncSession = Depends(get_db),
) -> RedirectResponse:
    _validate_provider(provider)

    try:
        verify_oauth_state(state, expected_provider=provider)
    except InvalidTokenError as exc:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid or expired OAuth state.") from exc

    try:
        client = get_oauth_provider(provider)
    except RuntimeError as exc:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, str(exc)) from exc

    try:
        access_token = await client.exchange_code_for_token(code)
        user_info = await client.fetch_user_info(access_token)
    except Exception as exc:  # noqa: BLE001 - provider/network failures surface as one clear error
        raise HTTPException(
            status.HTTP_502_BAD_GATEWAY, f"Failed to complete {provider} sign-in: {exc}"
        ) from exc

    user = await get_or_create_oauth_user(db, OAuthProvider(provider), user_info)
    if not user.is_active:
        await db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated.")
    await db.commit()
    await db.refresh(user)

    our_access_token = create_access_token(str(user.id), str(user.organization_id), user.role.value)
    our_refresh_token = create_refresh_token(
        str(user.id), str(user.organization_id), user.role.value
    )

    redirect_params = urlencode(
        {"access_token": our_access_token, "refresh_token": our_refresh_token}
    )
    return RedirectResponse(url=f"{settings.APP_BASE_URL}/oauth/callback?{redirect_params}")
