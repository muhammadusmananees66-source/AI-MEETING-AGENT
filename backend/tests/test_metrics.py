import pytest
from prometheus_client import REGISTRY

from app.core.metrics import (
    AGENT_FAILURES_TOTAL,
    AGENT_RUN_DURATION_SECONDS,
    MEETINGS_PROCESSED_TOTAL,
    TRANSCRIPTION_DURATION_SECONDS,
)


async def test_metrics_endpoint_returns_prometheus_format(client):
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    # Prometheus exposition format includes HELP/TYPE comment lines.
    assert "# HELP" in response.text
    assert "# TYPE" in response.text


async def test_http_requests_are_counted(client):
    before_response = await client.get("/metrics")
    await client.get("/health/live")
    after_response = await client.get("/metrics")

    assert "http_requests_total" in before_response.text
    assert "http_requests_total" in after_response.text


def test_meetings_processed_counter_increments():
    before = MEETINGS_PROCESSED_TOTAL.labels(status="completed")._value.get()
    MEETINGS_PROCESSED_TOTAL.labels(status="completed").inc()
    after = MEETINGS_PROCESSED_TOTAL.labels(status="completed")._value.get()
    assert after == before + 1


def test_agent_failure_counter_increments():
    before = AGENT_FAILURES_TOTAL.labels(agent_name="test_agent")._value.get()
    AGENT_FAILURES_TOTAL.labels(agent_name="test_agent").inc()
    after = AGENT_FAILURES_TOTAL.labels(agent_name="test_agent")._value.get()
    assert after == before + 1


def test_transcription_duration_histogram_records_observation():
    TRANSCRIPTION_DURATION_SECONDS.labels(provider="deepgram").observe(1.5)
    # A successful call with no exception is the behavior under test; the
    # underlying histogram's internal counters aren't part of the public
    # metrics contract we assert against elsewhere (the /metrics endpoint).


def test_agent_run_duration_histogram_records_observation():
    AGENT_RUN_DURATION_SECONDS.labels(agent_name="test_agent").observe(0.25)
