import json
import logging

from app.core.logging_config import JSONFormatter


def make_record(
    msg: str, level: int = logging.INFO, exc_info=None, extra: dict | None = None
) -> logging.LogRecord:
    record = logging.LogRecord(
        name="test_logger",
        level=level,
        pathname=__file__,
        lineno=1,
        msg=msg,
        args=(),
        exc_info=exc_info,
    )
    if extra:
        for key, value in extra.items():
            setattr(record, key, value)
    return record


def test_format_produces_valid_json():
    formatter = JSONFormatter()
    record = make_record("hello world")
    output = formatter.format(record)

    parsed = json.loads(output)  # must not raise
    assert parsed["message"] == "hello world"
    assert parsed["level"] == "INFO"
    assert parsed["logger"] == "test_logger"


def test_format_handles_quotes_and_special_characters_safely():
    formatter = JSONFormatter()
    record = make_record('message with "quotes" and \n newlines and \\ backslashes')
    output = formatter.format(record)

    parsed = json.loads(output)  # the old string-templated formatter would break here
    assert "quotes" in parsed["message"]


def test_format_includes_extra_fields():
    formatter = JSONFormatter()
    record = make_record("request handled", extra={"method": "GET", "path": "/meetings"})
    output = formatter.format(record)

    parsed = json.loads(output)
    assert parsed["method"] == "GET"
    assert parsed["path"] == "/meetings"


def test_format_includes_exception_info():
    formatter = JSONFormatter()
    try:
        raise ValueError("something broke")
    except ValueError:
        import sys

        record = make_record("an error occurred", level=logging.ERROR, exc_info=sys.exc_info())

    output = formatter.format(record)
    parsed = json.loads(output)
    assert "exception" in parsed
    assert "ValueError" in parsed["exception"]
    assert "something broke" in parsed["exception"]


def test_format_skips_non_serializable_extra_values():
    formatter = JSONFormatter()
    record = make_record("test", extra={"obj": object()})
    output = formatter.format(record)

    parsed = json.loads(output)  # must not raise even with a non-JSON-serializable extra
    assert "obj" in parsed
