"""
Export a completed meeting's intelligence in several formats.

Markdown/JSON/CSV need no extra dependencies and are generated directly.
DOCX/PDF use python-docx/reportlab respectively -- both pure-Python,
no external binaries required (unlike e.g. wkhtmltopdf), which keeps the
container image simple.
"""

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import datetime


@dataclass
class ExportableMeeting:
    title: str
    status: str
    created_at: datetime
    transcript_text: str | None
    executive_summary: str | None
    decisions: list[str] = field(default_factory=list)
    action_items: list[dict] = field(default_factory=list)
    risks: list[str] = field(default_factory=list)
    deadlines: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    sentiment: str | None = None


def to_markdown(meeting: ExportableMeeting) -> str:
    lines = [f"# {meeting.title}", "", f"_Recorded: {meeting.created_at.isoformat()}_", ""]

    if meeting.executive_summary:
        lines += ["## Executive Summary", meeting.executive_summary, ""]

    def _section(title: str, items: list[str]) -> list[str]:
        if not items:
            return []
        out = [f"## {title}"]
        out += [f"- {item}" for item in items]
        out.append("")
        return out

    lines += _section("Decisions", meeting.decisions)

    if meeting.action_items:
        lines.append("## Action Items")
        for item in meeting.action_items:
            owner = item.get("owner") or "unassigned"
            due = item.get("due_date") or "no due date"
            lines.append(f"- {item.get('description', '')} (Owner: {owner}, Due: {due})")
        lines.append("")

    lines += _section("Risks", meeting.risks)
    lines += _section("Deadlines", meeting.deadlines)
    lines += _section("Open Questions", meeting.open_questions)

    if meeting.sentiment:
        lines += ["## Sentiment", meeting.sentiment, ""]

    if meeting.transcript_text:
        lines += ["## Full Transcript", meeting.transcript_text, ""]

    return "\n".join(lines)


def to_json(meeting: ExportableMeeting) -> str:
    return json.dumps(
        {
            "title": meeting.title,
            "status": meeting.status,
            "created_at": meeting.created_at.isoformat(),
            "executive_summary": meeting.executive_summary,
            "decisions": meeting.decisions,
            "action_items": meeting.action_items,
            "risks": meeting.risks,
            "deadlines": meeting.deadlines,
            "open_questions": meeting.open_questions,
            "sentiment": meeting.sentiment,
            "transcript_text": meeting.transcript_text,
        },
        indent=2,
    )


def to_csv(meeting: ExportableMeeting) -> str:
    """Flattens action items into rows -- the one part of a meeting export
    that's naturally tabular. Everything else is in the header comment rows."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["meeting_title", meeting.title])
    writer.writerow(["status", meeting.status])
    writer.writerow(["created_at", meeting.created_at.isoformat()])
    writer.writerow([])
    writer.writerow(["action_item_description", "owner", "due_date"])
    for item in meeting.action_items:
        writer.writerow(
            [item.get("description", ""), item.get("owner") or "", item.get("due_date") or ""]
        )
    return buffer.getvalue()


def to_docx(meeting: ExportableMeeting) -> bytes:
    from docx import Document

    doc = Document()
    doc.add_heading(meeting.title, level=1)
    doc.add_paragraph(f"Recorded: {meeting.created_at.isoformat()}")

    if meeting.executive_summary:
        doc.add_heading("Executive Summary", level=2)
        doc.add_paragraph(meeting.executive_summary)

    def _bullets(title: str, items: list[str]) -> None:
        if not items:
            return
        doc.add_heading(title, level=2)
        for item in items:
            doc.add_paragraph(item, style="List Bullet")

    _bullets("Decisions", meeting.decisions)

    if meeting.action_items:
        doc.add_heading("Action Items", level=2)
        for item in meeting.action_items:
            owner = item.get("owner") or "unassigned"
            due = item.get("due_date") or "no due date"
            doc.add_paragraph(
                f"{item.get('description', '')} (Owner: {owner}, Due: {due})", style="List Bullet"
            )

    _bullets("Risks", meeting.risks)
    _bullets("Deadlines", meeting.deadlines)
    _bullets("Open Questions", meeting.open_questions)

    if meeting.transcript_text:
        doc.add_heading("Full Transcript", level=2)
        doc.add_paragraph(meeting.transcript_text)

    output = io.BytesIO()
    doc.save(output)
    return output.getvalue()


def to_pdf(meeting: ExportableMeeting) -> bytes:
    from reportlab.lib.pagesizes import LETTER
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=LETTER)
    styles = getSampleStyleSheet()
    story = [Paragraph(meeting.title, styles["Title"]), Spacer(1, 12)]
    story.append(Paragraph(f"Recorded: {meeting.created_at.isoformat()}", styles["Normal"]))
    story.append(Spacer(1, 12))

    if meeting.executive_summary:
        story.append(Paragraph("Executive Summary", styles["Heading2"]))
        story.append(Paragraph(meeting.executive_summary, styles["Normal"]))
        story.append(Spacer(1, 12))

    def _bullets(title: str, items: list[str]) -> None:
        if not items:
            return
        story.append(Paragraph(title, styles["Heading2"]))
        for item in items:
            story.append(Paragraph(f"\u2022 {item}", styles["Normal"]))
        story.append(Spacer(1, 12))

    _bullets("Decisions", meeting.decisions)

    if meeting.action_items:
        story.append(Paragraph("Action Items", styles["Heading2"]))
        for item in meeting.action_items:
            owner = item.get("owner") or "unassigned"
            due = item.get("due_date") or "no due date"
            story.append(
                Paragraph(
                    f"\u2022 {item.get('description', '')} (Owner: {owner}, Due: {due})",
                    styles["Normal"],
                )
            )
        story.append(Spacer(1, 12))

    _bullets("Risks", meeting.risks)
    _bullets("Deadlines", meeting.deadlines)
    _bullets("Open Questions", meeting.open_questions)

    if meeting.transcript_text:
        story.append(Paragraph("Full Transcript", styles["Heading2"]))
        # Long transcripts: reportlab paragraphs handle wrapping fine, but
        # literal newlines need converting to <br/> or they're swallowed.
        story.append(Paragraph(meeting.transcript_text.replace("\n", "<br/>"), styles["Normal"]))

    doc.build(story)
    return buffer.getvalue()


def to_html(meeting: ExportableMeeting) -> str:
    def _list_html(items: list[str]) -> str:
        return "<ul>" + "".join(f"<li>{_escape(i)}</li>" for i in items) + "</ul>" if items else ""

    def _escape(text: str) -> str:
        return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

    action_items_html = ""
    if meeting.action_items:
        rows = "".join(
            f"<li>{_escape(item.get('description', ''))} "
            f"(Owner: {_escape(item.get('owner') or 'unassigned')}, "
            f"Due: {_escape(item.get('due_date') or 'no due date')})</li>"
            for item in meeting.action_items
        )
        action_items_html = f"<h2>Action Items</h2><ul>{rows}</ul>"

    transcript_html = (
        f"<h2>Full Transcript</h2><p>{_escape(meeting.transcript_text).replace(chr(10), '<br/>')}</p>"
        if meeting.transcript_text
        else ""
    )

    return f"""<!DOCTYPE html>
<html>
<head><meta charset="utf-8"><title>{_escape(meeting.title)}</title></head>
<body>
<h1>{_escape(meeting.title)}</h1>
<p><em>Recorded: {meeting.created_at.isoformat()}</em></p>
{f"<h2>Executive Summary</h2><p>{_escape(meeting.executive_summary)}</p>" if meeting.executive_summary else ""}
{f"<h2>Decisions</h2>{_list_html(meeting.decisions)}" if meeting.decisions else ""}
{action_items_html}
{f"<h2>Risks</h2>{_list_html(meeting.risks)}" if meeting.risks else ""}
{f"<h2>Deadlines</h2>{_list_html(meeting.deadlines)}" if meeting.deadlines else ""}
{f"<h2>Open Questions</h2>{_list_html(meeting.open_questions)}" if meeting.open_questions else ""}
{f"<h2>Sentiment</h2><p>{_escape(meeting.sentiment)}</p>" if meeting.sentiment else ""}
{transcript_html}
</body>
</html>"""


SUPPORTED_FORMATS = {"md", "json", "csv", "docx", "pdf", "html"}

CONTENT_TYPES = {
    "md": "text/markdown",
    "json": "application/json",
    "csv": "text/csv",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "pdf": "application/pdf",
    "html": "text/html",
}


def export_meeting(meeting: ExportableMeeting, fmt: str) -> tuple[bytes, str]:
    """Returns (content_bytes, content_type). Raises ValueError for unknown format."""
    if fmt not in SUPPORTED_FORMATS:
        raise ValueError(
            f"Unsupported export format '{fmt}'. Supported: {sorted(SUPPORTED_FORMATS)}"
        )

    if fmt == "md":
        return to_markdown(meeting).encode("utf-8"), CONTENT_TYPES[fmt]
    if fmt == "json":
        return to_json(meeting).encode("utf-8"), CONTENT_TYPES[fmt]
    if fmt == "csv":
        return to_csv(meeting).encode("utf-8"), CONTENT_TYPES[fmt]
    if fmt == "docx":
        return to_docx(meeting), CONTENT_TYPES[fmt]
    if fmt == "pdf":
        return to_pdf(meeting), CONTENT_TYPES[fmt]
    if fmt == "html":
        return to_html(meeting).encode("utf-8"), CONTENT_TYPES[fmt]

    raise AssertionError("unreachable")  # pragma: no cover
