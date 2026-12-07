import uuid

import pytest
from jose import jwt as jose_jwt

from app.core.config import get_settings
from app.core.security import InvalidTokenError, decode_token, hash_password
from app.models.organization import Organization
from app.models.user import User, UserRole

settings = get_settings()


# --- JWT / token security ---


async def test_jwt_none_algorithm_attack_is_rejected():
    """Classic JWT vulnerability: crafting a token with alg=none and no
    signature, hoping a lenient verifier accepts it as valid. `decode_token`
    passes an explicit `algorithms=[...]` allowlist to jose, which must
    reject this outright rather than silently trusting the token's own
    header."""
    forged_payload = {
        "sub": str(uuid.uuid4()),
        "org_id": str(uuid.uuid4()),
        "role": "owner",
        "type": "access",
    }
    # jose refuses to encode with alg="none" by default via the normal API,
    # so we hand-construct the classic none-alg token: header.payload. (empty sig)
    import base64
    import json

    def b64url(data: bytes) -> str:
        return base64.urlsafe_b64encode(data).rstrip(b"=").decode()

    header = b64url(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    payload = b64url(json.dumps(forged_payload).encode())
    forged_token = f"{header}.{payload}."

    with pytest.raises(InvalidTokenError):
        decode_token(forged_token)


async def test_jwt_signed_with_wrong_secret_is_rejected():
    forged = jose_jwt.encode(
        {"sub": "attacker", "type": "access", "exp": 9999999999},
        "wrong-secret-not-the-real-one",
        algorithm="HS256",
    )
    with pytest.raises(InvalidTokenError):
        decode_token(forged)


async def test_expired_access_token_is_rejected(client, auth_headers):
    from datetime import UTC, datetime, timedelta

    expired = jose_jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "org_id": str(uuid.uuid4()),
            "role": "owner",
            "type": "access",
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        settings.JWT_SECRET_KEY,
        algorithm=settings.JWT_ALGORITHM,
    )
    response = await client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert response.status_code == 401


async def test_refresh_token_cannot_be_used_as_access_token(client, registered_user):
    payload, _ = registered_user
    login = await client.post(
        "/api/v1/auth/login", data={"username": payload["email"], "password": payload["password"]}
    )
    refresh_token = login.json()["refresh_token"]

    response = await client.get(
        "/api/v1/auth/me", headers={"Authorization": f"Bearer {refresh_token}"}
    )
    assert response.status_code == 401


# --- Sensitive data exposure ---


async def test_password_hash_never_appears_in_register_response(client):
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "secretcheck@example.com",
            "password": "supersecret123",
            "full_name": "Secret Check",
            "organization_name": "Secret Org",
        },
    )
    body_text = response.text
    assert "hashed_password" not in body_text
    assert "supersecret123" not in body_text


async def test_password_hash_never_appears_in_me_response(client, auth_headers):
    response = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert "hashed_password" not in response.text


async def test_password_hash_never_appears_in_admin_user_list(client, auth_headers):
    response = await client.get("/api/v1/admin/users", headers=auth_headers)
    assert "hashed_password" not in response.text


async def test_passwords_are_hashed_not_stored_plaintext(db_session, registered_user):
    from sqlalchemy import select

    _, body = registered_user
    result = await db_session.execute(select(User).where(User.email == body["email"]))
    user = result.scalar_one()
    assert user.hashed_password != "supersecret123"
    assert user.hashed_password.startswith("$2b$")  # bcrypt prefix


# --- RBAC escalation ---


async def test_member_role_cannot_access_admin_routes(client, db_session):
    org = Organization(name="RBAC Test Org", slug="rbac-test-org")
    db_session.add(org)
    await db_session.flush()

    member_user = User(
        email="member@example.com",
        hashed_password=hash_password("supersecret123"),
        full_name="Regular Member",
        role=UserRole.MEMBER,
        organization_id=org.id,
    )
    db_session.add(member_user)
    await db_session.commit()

    login = await client.post(
        "/api/v1/auth/login",
        data={"username": "member@example.com", "password": "supersecret123"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    response = await client.get("/api/v1/admin/users", headers=headers)
    assert response.status_code == 403


async def test_registration_cannot_set_arbitrary_role(client):
    """The registration schema must not accept a `role` field at all --
    otherwise anyone could self-register as an admin."""
    response = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "wannabe-admin@example.com",
            "password": "supersecret123",
            "full_name": "Wannabe Admin",
            "organization_name": "Escalation Org",
            "role": "admin",  # should simply be ignored by the schema
        },
    )
    assert response.status_code == 201
    # Extra fields are ignored by pydantic by default (not an error) but
    # must not result in an elevated role -- first user in a new org is
    # always OWNER regardless of what the client sent.
    assert response.json()["role"] == "owner"


# --- Input handling resilience (SQLi / path traversal) ---


async def test_sql_injection_style_meeting_title_is_handled_safely(
    client, auth_headers, sample_audio_file
):
    file_obj, filename, content_type = sample_audio_file
    malicious_title = "Sprint Planning'; DROP TABLE users; --"

    response = await client.post(
        "/api/v1/meetings",
        params={"title": malicious_title},
        files={"file": (filename, file_obj, content_type)},
        headers=auth_headers,
    )
    assert response.status_code == 201
    assert response.json()["title"] == malicious_title

    # The users table must still exist and be queryable -- proves the ORM's
    # parameterized queries were used, not raw string interpolation.
    me_response = await client.get("/api/v1/auth/me", headers=auth_headers)
    assert me_response.status_code == 200


async def test_export_filename_sanitizes_path_traversal_attempt(
    client, auth_headers, sample_audio_file
):
    file_obj, filename, content_type = sample_audio_file
    traversal_title = "../../etc/passwd"

    create_response = await client.post(
        "/api/v1/meetings",
        params={"title": traversal_title},
        files={"file": (filename, file_obj, content_type)},
        headers=auth_headers,
    )
    meeting_id = create_response.json()["id"]

    export_response = await client.get(
        f"/api/v1/meetings/{meeting_id}/export/json", headers=auth_headers
    )
    assert export_response.status_code == 200
    content_disposition = export_response.headers["content-disposition"]
    assert "/" not in content_disposition.split("filename=")[1]
    assert ".." not in content_disposition.split("filename=")[1]


# --- Cross-tenant authorization (IDOR) ---


async def test_cannot_export_another_orgs_meeting(client, sample_audio_file):
    org_a = {
        "email": "expa@orga.com",
        "password": "supersecret123",
        "full_name": "Org A",
        "organization_name": "Export Org A",
    }
    await client.post("/api/v1/auth/register", json=org_a)
    login_a = await client.post(
        "/api/v1/auth/login", data={"username": org_a["email"], "password": org_a["password"]}
    )
    headers_a = {"Authorization": f"Bearer {login_a.json()['access_token']}"}

    file_obj, filename, content_type = sample_audio_file
    create_response = await client.post(
        "/api/v1/meetings",
        params={"title": "Confidential Meeting"},
        files={"file": (filename, file_obj, content_type)},
        headers=headers_a,
    )
    meeting_id = create_response.json()["id"]

    org_b = {
        "email": "expb@orgb.com",
        "password": "supersecret123",
        "full_name": "Org B",
        "organization_name": "Export Org B",
    }
    await client.post("/api/v1/auth/register", json=org_b)
    login_b = await client.post(
        "/api/v1/auth/login", data={"username": org_b["email"], "password": org_b["password"]}
    )
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    response = await client.get(f"/api/v1/meetings/{meeting_id}/export/json", headers=headers_b)
    assert response.status_code == 404


async def test_cannot_deactivate_user_in_another_organization(client):
    org_a = {
        "email": "deacta@orga.com",
        "password": "supersecret123",
        "full_name": "Deact A",
        "organization_name": "Deact Org A",
    }
    reg_a = await client.post("/api/v1/auth/register", json=org_a)
    target_user_id = reg_a.json()["id"]

    org_b = {
        "email": "deactb@orgb.com",
        "password": "supersecret123",
        "full_name": "Deact B",
        "organization_name": "Deact Org B",
    }
    await client.post("/api/v1/auth/register", json=org_b)
    login_b = await client.post(
        "/api/v1/auth/login", data={"username": org_b["email"], "password": org_b["password"]}
    )
    headers_b = {"Authorization": f"Bearer {login_b.json()['access_token']}"}

    response = await client.patch(
        f"/api/v1/admin/users/{target_user_id}/deactivate", headers=headers_b
    )
    assert response.status_code == 404


# --- HTML export XSS-safety ---


async def test_html_export_escapes_script_tags_in_title(client, auth_headers, sample_audio_file):
    file_obj, filename, content_type = sample_audio_file
    xss_title = "<script>alert('xss')</script>"

    create_response = await client.post(
        "/api/v1/meetings",
        params={"title": xss_title},
        files={"file": (filename, file_obj, content_type)},
        headers=auth_headers,
    )
    meeting_id = create_response.json()["id"]

    response = await client.get(f"/api/v1/meetings/{meeting_id}/export/html", headers=auth_headers)
    assert response.status_code == 200
    assert b"<script>" not in response.content
    assert b"&lt;script&gt;" in response.content
