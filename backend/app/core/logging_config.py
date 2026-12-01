"""
Structured JSON logging.

The original logging setup used a format *string* that manually wrapped
fields in quotes -- which breaks (produces invalid JSON) the moment a log
message contains a quote character or newline. This replaces it with an
actual `logging.Formatter` subclass that builds a dict and serializes it
with `json.dumps`, so it's valid JSON regardless of message content, and
includes exception info, logger name, and request-scoped fields when
present (via `extra=`).
"""

import json
import logging
from datetime import UTC, datetime


class JSONFormatter(logging.Formatter):
    # Standard LogRecord attributes -- anything else in the record's __dict__
    # was passed via `extra=` and should be included in the output.
    _RESERVED_KEYS = {
        "name",
        "msg",
        "args",
        "levelname",
        "levelno",
        "pathname",
        "filename",
        "module",
        "exc_info",
        "exc_text",
        "stack_info",
        "lineno",
        "funcName",
        "created",
        "msecs",
        "relativeCreated",
        "thread",
        "threadName",
        "processName",
        "process",
        "message",
        "taskName",
    }

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }

        for key, value in record.__dict__.items():
            if key not in self._RESERVED_KEYS and not key.startswith("_"):
                try:
                    json.dumps(value)  # skip anything that isn't JSON-serializable
                    payload[key] = value
                except (TypeError, ValueError):
                    payload[key] = str(value)

        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(payload)


def configure_logging(log_level: str) -> None:
    handler = logging.StreamHandler()
    handler.setFormatter(JSONFormatter())

    root_logger = logging.getLogger()
    root_logger.handlers = [handler]
    root_logger.setLevel(log_level)

    # Quiet noisy third-party loggers down to WARNING regardless of our
    # own configured level, so app-level JSON logs aren't drowned out.
    for noisy_logger in ("httpx", "httpcore", "uvicorn.access"):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)
