import pytest

from app.core.security import hash_password
from app.models.organization import Organization
from app.models.user import OAuthProvider, User, UserRole
from app.services.oauth import OAuthUserInfo
from app.services.oauth_accounts import get_or_create_oauth_user


async def test_creates_new_user_and_organization_for_first_time_oauth_login(db_session):
    user_info = OAuthUserInfo(
        subject="google-sub-123", email="new@example.com", full_name="New Person"
    )

    user = await get_or_create_oauth_user(db_session, OAuthProvider.GOOGLE, user_info)
    await db_session.commit()

    assert user.email == "new@example.com"
    assert user.oauth_provider == OAuthProvider.GOOGLE
    assert user.oauth_subject == "google-sub-123"
    assert user.role == UserRole.OWNER
    assert user.hashed_password is None


async def test_returns_existing_user_on_repeat_login_with_same_identity(db_session):
    user_info = OAuthUserInfo(
        subject="google-sub-999", email="repeat@example.com", full_name="Repeat Person"
    )

    first_login = await get_or_create_oauth_user(db_session, OAuthProvider.GOOGLE, user_info)
    await db_session.commit()

    second_login = await get_or_create_oauth_user(db_session, OAuthProvider.GOOGLE, user_info)
    await db_session.commit()

    assert first_login.id == second_login.id


async def test_links_oauth_identity_to_existing_password_account_by_email(db_session):
    org = Organization(name="Existing Org", slug="existing-org")
    db_session.add(org)
    await db_session.flush()

    password_user = User(
        email="hybrid@example.com",
        hashed_password=hash_password("supersecret123"),
        full_name="Hybrid User",
        role=UserRole.MEMBER,
        organization_id=org.id,
    )
    db_session.add(password_user)
    await db_session.commit()

    user_info = OAuthUserInfo(
        subject="google-sub-777", email="hybrid@example.com", full_name="Hybrid User"
    )
    linked_user = await get_or_create_oauth_user(db_session, OAuthProvider.GOOGLE, user_info)
    await db_session.commit()

    assert linked_user.id == password_user.id
    assert linked_user.oauth_provider == OAuthProvider.GOOGLE
    assert linked_user.oauth_subject == "google-sub-777"
    # The original password login path must still work after linking.
    assert linked_user.hashed_password is not None


async def test_same_email_different_provider_links_to_same_account(db_session):
    google_login = await get_or_create_oauth_user(
        db_session,
        OAuthProvider.GOOGLE,
        OAuthUserInfo(subject="g-1", email="crossprovider@example.com", full_name="Cross Provider"),
    )
    await db_session.commit()

    ms_login = await get_or_create_oauth_user(
        db_session,
        OAuthProvider.MICROSOFT,
        OAuthUserInfo(
            subject="ms-sub-1", email="crossprovider@example.com", full_name="Cross Provider"
        ),
    )
    await db_session.commit()

    # Same email -> same underlying account, now linked to whichever
    # provider logged in most recently (single-slot linking per account,
    # not multi-provider-per-account -- documented limitation).
    assert google_login.id == ms_login.id
    assert ms_login.oauth_provider == OAuthProvider.MICROSOFT
