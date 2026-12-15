"""
Thin HTTP client for the AI Meeting Assistant FastAPI backend.

Deliberately mirrors frontend/lib/api.ts so both clients hit the exact same
endpoints and expect the exact same response shapes -- no separate/duplicate
routes were added to the backend for this Streamlit client. Every function
here maps 1:1 to a route already present in app/api/routes/.
"""

from __future__ import annotations

import os

import requests

API_BASE_URL = os.environ.get("API_BASE_URL", "http://localhost:8000/api/v1")
REQUEST_TIMEOUT = 30


class APIError(Exception):
    """Raised for any non-2xx response from the backend."""

    def __init__(self, status_code: int, detail: str):
        self.status_code = status_code
        self.detail = detail
        super().__init__(f"{status_code}: {detail}")


def _headers(token: str | None) -> dict:
    return {"Authorization": f"Bearer {token}"} if token else {}


def _raise_for_status(response: requests.Response) -> None:
    if not response.ok:
        try:
            detail = response.json().get("detail", response.text)
        except Exception:
            detail = response.text
        raise APIError(response.status_code, str(detail))


# --- Health -----------------------------------------------------------

def check_health() -> dict:
    """GET /health/live -- does the process respond at all."""
    response = requests.get(f"{API_BASE_URL}/health/live", timeout=REQUEST_TIMEOUT)
    _raise_for_status(response)
    return response.json()


def check_ready() -> dict:
    """GET /health/ready -- are dependencies (DB etc.) actually reachable."""
    response = requests.get(f"{API_BASE_URL}/health/ready", timeout=REQUEST_TIMEOUT)
    # /ready intentionally returns 503 when a dependency is down; still
    # parse and return the body rather than raising, so the caller can
    # render per-dependency status instead of just "it failed".
    try:
        return response.json()
    except Exception:
        return {"status": "unreachable"}


# --- Auth ---------------------------------------------------------------

def register(email: str, password: str, full_name: str, organization_name: str) -> dict:
    response = requests.post(
        f"{API_BASE_URL}/auth/register",
        json={
            "email": email,
            "password": password,
            "full_name": full_name,
            "organization_name": organization_name,
        },
        timeout=REQUEST_TIMEOUT,
    )
    _raise_for_status(response)
    return response.json()


def login(email: str, password: str) -> dict:
    response = requests.post(
        f"{API_BASE_URL}/auth/login",
        data={"username": email, "password": password},
        timeout=REQUEST_TIMEOUT,
    )
    _raise_for_status(response)
    return response.json()  # {"access_token": ..., "refresh_token": ...}


def get_current_user(token: str) -> dict:
    response = requests.get(
        f"{API_BASE_URL}/auth/me", headers=_headers(token), timeout=REQUEST_TIMEOUT
    )
    _raise_for_status(response)
    return response.json()


# --- Meetings -------------------------------------------------------------

def list_meetings(token: str) -> list[dict]:
    response = requests.get(
        f"{API_BASE_URL}/meetings", headers=_headers(token), timeout=REQUEST_TIMEOUT
    )
    _raise_for_status(response)
    return response.json()


def get_meeting(token: str, meeting_id: str) -> dict:
    response = requests.get(
        f"{API_BASE_URL}/meetings/{meeting_id}",
        headers=_headers(token),
        timeout=REQUEST_TIMEOUT,
    )
    _raise_for_status(response)
    return response.json()


def upload_meeting(token: str, title: str, filename: str, file_bytes: bytes, content_type: str) -> dict:
    """Matches the real signature: title is a query param, file is multipart."""
    response = requests.post(
        f"{API_BASE_URL}/meetings",
        params={"title": title},
        headers=_headers(token),
        files={"file": (filename, file_bytes, content_type)},
        timeout=REQUEST_TIMEOUT,
    )
    _raise_for_status(response)
    return response.json()  # {"id", "title", "status"}


# --- Analytics --------------------------------------------------------

def get_analytics_overview(token: str, days: int = 90) -> dict:
    response = requests.get(
        f"{API_BASE_URL}/analytics/overview",
        params={"days": days},
        headers=_headers(token),
        timeout=REQUEST_TIMEOUT,
    )
    _raise_for_status(response)
    return response.json()
