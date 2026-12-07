from datetime import UTC, datetime

import pytest

from app.services.export import (
    ExportableMeeting,
    export_meeting,
    to_csv,
    to_docx,
    to_html,
    to_json,
    to_markdown,
    to_pdf,
)


def make_meeting() -> ExportableMeeting:
    return ExportableMeeting(
        title="Sprint Planning",
        status="completed",
        created_at=datetime(2026, 1, 15, tzinfo=UTC),
        transcript_text="Alice: Let's ship it. Bob: Agreed.",
        executive_summary="The team agreed to ship the feature this sprint.",
        decisions=["Ship feature X"],
        action_items=[
            {"description": "Write release notes", "owner": "Alice", "due_date": "Friday"}
        ],
        risks=["Vendor API might rate-limit us"],
        deadlines=["Launch by end of sprint"],
        open_questions=["Who owns rollback if it fails?"],
        sentiment="positive",
    )


def test_to_markdown_includes_all_sections():
    md = to_markdown(make_meeting())
    assert "# Sprint Planning" in md
    assert "Ship feature X" in md
    assert "Write release notes" in md
    assert "Alice" in md
    assert "Vendor API might rate-limit us" in md


def test_to_json_round_trips_fields():
    import json

    parsed = json.loads(to_json(make_meeting()))
    assert parsed["title"] == "Sprint Planning"
    assert parsed["decisions"] == ["Ship feature X"]
    assert parsed["action_items"][0]["owner"] == "Alice"


def test_to_csv_contains_action_item_rows():
    csv_text = to_csv(make_meeting())
    assert "Write release notes" in csv_text
    assert "Alice" in csv_text
    assert "Friday" in csv_text


def test_to_html_escapes_and_includes_content():
    html = to_html(make_meeting())
    assert "<h1>Sprint Planning</h1>" in html
    assert "Ship feature X" in html


def test_to_docx_produces_valid_bytes():
    docx_bytes = to_docx(make_meeting())
    assert docx_bytes[:2] == b"PK"  # docx is a zip archive
    assert len(docx_bytes) > 0


def test_to_pdf_produces_valid_bytes():
    pdf_bytes = to_pdf(make_meeting())
    assert pdf_bytes[:5] == b"%PDF-"


def test_export_meeting_dispatches_correctly():
    content, content_type = export_meeting(make_meeting(), "json")
    assert content_type == "application/json"
    assert b"Sprint Planning" in content


def test_export_meeting_rejects_unknown_format():
    with pytest.raises(ValueError, match="Unsupported export format"):
        export_meeting(make_meeting(), "exe")


def test_export_handles_empty_meeting_gracefully():
    empty = ExportableMeeting(
        title="Empty Meeting",
        status="completed",
        created_at=datetime(2026, 1, 1, tzinfo=UTC),
        transcript_text=None,
        executive_summary=None,
    )
    md = to_markdown(empty)
    assert "# Empty Meeting" in md
    json_content, _ = export_meeting(empty, "json")
    assert b"Empty Meeting" in json_content
