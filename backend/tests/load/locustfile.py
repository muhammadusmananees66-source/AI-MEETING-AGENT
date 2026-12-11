"""
Locust load test scenarios against a running instance of the API.

Run against a real deployment (staging, or `docker compose up` locally),
NOT against the pytest/SQLite test suite -- this hits real HTTP, needs a
real Postgres/Redis/S3 behind it, and is meant to characterize latency and
throughput under concurrent load, which the unit/integration suite is
explicitly not designed to measure.

Usage:
    locust -f tests/load/locustfile.py --host http://localhost:8000

Headless smoke run (what CI runs -- see .github/workflows/ci.yml):
    locust -f tests/load/locustfile.py --host http://localhost:8000 \
        --headless -u 5 -r 1 --run-time 20s --only-summary
"""

import io
import random
import uuid

from locust import HttpUser, between, task


class MeetingPlatformUser(HttpUser):
    wait_time = between(1, 3)

    def on_start(self) -> None:
        """Each simulated user registers its own account -- this exercises
        the full auth path under load rather than sharing one token across
        all virtual users, which would hide auth-layer bottlenecks."""
        self.email = f"loadtest-{uuid.uuid4().hex[:12]}@example.com"
        self.password = "loadtest-password-123"

        self.client.post(
            "/api/v1/auth/register",
            json={
                "email": self.email,
                "password": self.password,
                "full_name": "Load Test User",
                "organization_name": f"Load Test Org {uuid.uuid4().hex[:8]}",
            },
            name="/auth/register",
        )

        login_response = self.client.post(
            "/api/v1/auth/login",
            data={"username": self.email, "password": self.password},
            name="/auth/login",
        )
        token = login_response.json().get("access_token", "")
        self.headers = {"Authorization": f"Bearer {token}"}
        self.meeting_ids: list[str] = []

    @task(3)
    def list_meetings(self) -> None:
        self.client.get("/api/v1/meetings", headers=self.headers, name="/meetings [list]")

    @task(2)
    def get_me(self) -> None:
        self.client.get("/api/v1/auth/me", headers=self.headers, name="/auth/me")

    @task(1)
    def upload_meeting(self) -> None:
        fake_audio = io.BytesIO(b"fake-mp3-bytes-for-load-testing" * 100)
        response = self.client.post(
            "/api/v1/meetings",
            params={"title": f"Load Test Meeting {uuid.uuid4().hex[:6]}"},
            files={"file": ("meeting.mp3", fake_audio, "audio/mpeg")},
            headers=self.headers,
            name="/meetings [upload]",
        )
        if response.status_code == 201:
            self.meeting_ids.append(response.json()["id"])

    @task(2)
    def get_meeting_detail(self) -> None:
        if not self.meeting_ids:
            return
        meeting_id = random.choice(self.meeting_ids)
        self.client.get(
            f"/api/v1/meetings/{meeting_id}", headers=self.headers, name="/meetings/[id] [detail]"
        )

    @task(1)
    def analytics_overview(self) -> None:
        self.client.get(
            "/api/v1/analytics/overview", headers=self.headers, name="/analytics/overview"
        )

    @task(1)
    def health_check(self) -> None:
        self.client.get("/health", name="/health")
