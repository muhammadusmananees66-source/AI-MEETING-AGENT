"""
OpenTelemetry tracing.

Exports to an OTLP collector when `OTEL_EXPORTER_OTLP_ENDPOINT` is set
(the standard env var OTel SDKs read directly -- no custom wiring needed
for that part). Falls back to a console exporter in local dev, so traces
are visible without standing up a collector, rather than silently doing
nothing until someone notices spans aren't going anywhere.
"""

import logging
import os

from fastapi import FastAPI
from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
from opentelemetry.instrumentation.sqlalchemy import SQLAlchemyInstrumentor
from opentelemetry.sdk.resources import SERVICE_NAME, Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, ConsoleSpanExporter

logger = logging.getLogger(__name__)

_tracing_configured = False


def configure_tracing(app: FastAPI, service_name: str) -> None:
    global _tracing_configured
    if _tracing_configured:
        return  # idempotent -- app factory may be called more than once in tests

    resource = Resource.create({SERVICE_NAME: service_name})
    provider = TracerProvider(resource=resource)

    otlp_endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT")
    if otlp_endpoint:
        exporter = OTLPSpanExporter(endpoint=otlp_endpoint)
        logger.info("Tracing configured with OTLP exporter at %s", otlp_endpoint)
    else:
        exporter = ConsoleSpanExporter()
        logger.info("OTEL_EXPORTER_OTLP_ENDPOINT not set; tracing to console (dev mode).")

    provider.add_span_processor(BatchSpanProcessor(exporter))
    trace.set_tracer_provider(provider)

    FastAPIInstrumentor.instrument_app(app)
    HTTPXClientInstrumentor().instrument()
    SQLAlchemyInstrumentor().instrument()

    _tracing_configured = True
