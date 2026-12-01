"""
Find-or-create for OAuth sign-in.

Three cases, in order:
1. A user already has this exact (provider, subject) linked -> that's them.
2. A user exists with the same email from a password-based signup -> link
   this OAuth identity to that existing account. This trusts the OAuth
   provider's assertion that the email is verified, which is standard
   practice for Google/Microsoft (both only return verified emails via
   these scopes) but is worth stating explicitly as a trust boundary.
3. Neither exists -> this is a brand new user; create an organization for
   them (same as a fresh password-based registration) with OWNER role.
"""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.organization import Organization
from app.models.user import OAuthProvider, User, UserRole
from app.services.oauth import OAuthUserInfo


async def get_or_create_oauth_user(
    db: AsyncSession, provider: OAuthProvider, user_info: OAuthUserInfo
) -> User:
    existing_by_identity = await db.execute(
        select(User).where(User.oauth_provider == provider, User.oauth_subject == user_info.subject)
    )
    user = existing_by_identity.scalar_one_or_none()
    if user is not None:
        return user

    existing_by_email = await db.execute(select(User).where(User.email == user_info.email))
    user = existing_by_email.scalar_one_or_none()
    if user is not None:
        user.oauth_provider = provider
        user.oauth_subject = user_info.subject
        await db.flush()
        return user

    import uuid as _uuid

    org_slug = (
        f"{user_info.email.split('@')[0].strip().lower().replace('.', '-')}-{_uuid.uuid4().hex[:8]}"
    )
    organization = Organization(name=f"{user_info.full_name}'s Organization", slug=org_slug)
    db.add(organization)
    await db.flush()

    new_user = User(
        email=user_info.email,
        hashed_password=None,
        full_name=user_info.full_name,
        role=UserRole.OWNER,
        organization_id=organization.id,
        oauth_provider=provider,
        oauth_subject=user_info.subject,
    )
    db.add(new_user)
    await db.flush()
    return new_user
