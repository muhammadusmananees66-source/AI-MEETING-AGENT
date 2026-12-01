from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.rate_limit import limiter
from app.core.security import (
    InvalidTokenError,
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.models.organization import Organization
from app.models.user import User, UserRole
from app.schemas.auth import RefreshRequest, Token, UserPublic, UserRegister
from app.services.audit import record_audit_event

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
@limiter.limit("5/minute")
async def register(
    request: Request, payload: UserRegister, db: AsyncSession = Depends(get_db)
) -> User:
    existing = await db.execute(select(User).where(User.email == payload.email))
    if existing.scalar_one_or_none() is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "An account with this email already exists.")

    slug = payload.organization_name.strip().lower().replace(" ", "-")
    org_result = await db.execute(select(Organization).where(Organization.slug == slug))
    organization = org_result.scalar_one_or_none()
    if organization is None:
        organization = Organization(name=payload.organization_name, slug=slug)
        db.add(organization)
        await db.flush()

    user = User(
        email=payload.email,
        hashed_password=hash_password(payload.password),
        full_name=payload.full_name,
        role=UserRole.OWNER,
        organization_id=organization.id,
    )
    db.add(user)
    await record_audit_event(
        db,
        organization_id=organization.id,
        actor_user_id=None,
        action="user.registered",
        detail=f"{payload.email} registered and created/joined organization {organization.name}",
    )
    await db.commit()
    await db.refresh(user)
    return user


@router.post("/login", response_model=Token)
@limiter.limit("10/minute")
async def login(
    request: Request,
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: AsyncSession = Depends(get_db),
) -> Token:
    result = await db.execute(select(User).where(User.email == form_data.username))
    user = result.scalar_one_or_none()

    if (
        user is None
        or user.hashed_password is None
        or not verify_password(form_data.password, user.hashed_password)
    ):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Incorrect email or password.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if not user.is_active:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "This account has been deactivated.")

    await record_audit_event(
        db,
        organization_id=user.organization_id,
        actor_user_id=user.id,
        action="user.logged_in",
    )
    await db.commit()

    return Token(
        access_token=create_access_token(str(user.id), str(user.organization_id), user.role.value),
        refresh_token=create_refresh_token(
            str(user.id), str(user.organization_id), user.role.value
        ),
    )


@router.post("/refresh", response_model=Token)
async def refresh(payload: RefreshRequest) -> Token:
    try:
        token_data = decode_token(payload.refresh_token)
    except InvalidTokenError as exc:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid refresh token.") from exc

    if token_data.type != "refresh":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not a refresh token.")

    return Token(
        access_token=create_access_token(token_data.sub, token_data.org_id, token_data.role),
        refresh_token=create_refresh_token(token_data.sub, token_data.org_id, token_data.role),
    )


@router.get("/me", response_model=UserPublic)
async def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user
