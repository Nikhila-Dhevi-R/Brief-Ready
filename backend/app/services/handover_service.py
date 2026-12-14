"""Dedicated Project Handover Document builder and PDF renderer.

Produces a structured 12-section handover document strictly from existing
project documentation, development progress, technical decisions, and tasks.
Never dumps full raw client requests, full requirement audits, clarification
transcripts, or complete specification documents.
"""

import io
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Dict, List, Optional
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer


HANDOVER_SECTION_TITLES = (
    "Project Title and Overview",
    "Project Purpose and Objectives",
    "Project Scope",
    "Implemented Features and Functionality",
    "Current Development Progress",
    "Technical Architecture and Technology Stack",
    "Important Technical Decisions",
    "Dependencies and Integrations",
    "Pending Tasks and Outstanding Work",
    "Known Issues and Limitations",
    "Maintenance Notes",
    "Next Development Steps",
)

# Normalized Latin-1 replacements for Helvetica PDF output.
_UNICODE_FALLBACKS = {
    "\u2014": "--",
    "\u2013": "-",
    "\u2018": "'",
    "\u2019": "'",
    "\u201c": '"',
    "\u201d": '"',
    "\u2022": "-",
    "\u2026": "...",
    "\u00a0": " ",
    "\u2192": "->",
}


@dataclass
class HandoverSection:
    """Single structured section in a Project Handover Document."""

    number: int
    title: str
    paragraphs: List[str] = field(default_factory=list)
    items: List[str] = field(default_factory=list)


@dataclass
class HandoverDocument:
    """Dedicated Project Handover Document data model."""

    project_title: str
    generated_at: str
    sections: List[HandoverSection] = field(default_factory=list)


def _clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value).strip()
    return text


def _is_placeholder_only(text: str) -> bool:
    lowered = text.strip().lower().rstrip(".")
    return lowered in ("", "to be confirmed", "tbc", "n/a", "none")


def _brief_section_content(brief: Dict, target_title: str) -> str:
    if not isinstance(brief, dict):
        return ""
    for section in brief.get("sections") or []:
        if not isinstance(section, dict):
            continue
        if str(section.get("title", "")).strip().lower() == target_title.strip().lower():
            return _clean_text(section.get("content"))
    return ""


def _normalize_list_items(raw_items: object) -> List[str]:
    if not raw_items:
        return []
    if isinstance(raw_items, str):
        return [line.strip("- ").strip() for line in raw_items.splitlines() if line.strip()]
    if not isinstance(raw_items, list):
        return [_clean_text(raw_items)] if _clean_text(raw_items) else []

    results: List[str] = []
    for item in raw_items:
        if isinstance(item, str):
            cleaned = item.strip()
            if cleaned:
                results.append(cleaned)
        elif isinstance(item, dict):
            title = _clean_text(
                item.get("title")
                or item.get("name")
                or item.get("decision")
                or item.get("feature")
                or item.get("requirement")
                or item.get("notes")
            )
            status = _clean_text(item.get("status"))
            notes = _clean_text(item.get("notes") or item.get("rationale") or item.get("description"))
            if not title and not notes:
                continue
            parts = []
            if status and title:
                parts.append(f"[{status}] {title}")
            elif title:
                parts.append(title)
            if notes and notes != title:
                parts.append(notes)
            results.append(" — ".join(parts))
    return results


def _dedupe(items: List[str]) -> List[str]:
    seen = set()
    unique: List[str] = []
    for item in items:
        key = item.strip().lower()
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(item.strip())
    return unique


def _format_progress_line(title: str, status: str, category: str, notes: str) -> str:
    prefix = f"[{status}]" if status else ""
    cat = f"({category})" if category else ""
    head = " ".join(part for part in (prefix, title, cat) if part)
    return f"{head} — {notes}" if notes else head


def build_handover_document(conn, project_row) -> HandoverDocument:
    """Build the dedicated 12-section HandoverDocument from existing project data."""
    project_id = project_row["id"]
    document = json.loads(project_row["document_json"] or "{}")
    brief = document.get("approvedBrief") if isinstance(document.get("approvedBrief"), dict) else {}

    project_title = (
        _clean_text(project_row["title"])
        or _clean_text(brief.get("project_title"))
        or "Untitled Project"
    )

    progress_rows = conn.execute(
        "SELECT id, status, category, title, notes, created_at FROM development_progress_entries "
        "WHERE project_id=? ORDER BY created_at ASC",
        (project_id,),
    ).fetchall()

    decision_rows = conn.execute(
        "SELECT title, decision, rationale FROM technical_decisions "
        "WHERE project_id=? ORDER BY created_at ASC",
        (project_id,),
    ).fetchall()

    task_rows = conn.execute(
        "SELECT title, description, priority, status FROM collaboration_tasks "
        "WHERE project_id=? ORDER BY created_at ASC",
        (project_id,),
    ).fetchall()

    approved_change_rows = conn.execute(
        "SELECT kind, proposed_content, reason FROM proposed_changes "
        "WHERE project_id=? AND status='approved' ORDER BY created_at ASC",
        (project_id,),
    ).fetchall()

    # 1. Project Title and Overview
    overview_text = (
        _clean_text(document.get("projectOverview"))
        or _brief_section_content(brief, "Project overview")
    )
    overview_paragraphs = [f"Project Title: {project_title}"]
    if overview_text and not _is_placeholder_only(overview_text):
        overview_paragraphs.append(overview_text)
    else:
        overview_paragraphs.append("Project overview has not been recorded yet.")

    # 2. Project Purpose and Objectives
    purpose_text = (
        _clean_text(document.get("projectPurpose"))
        or _clean_text(document.get("projectObjectives"))
        or _brief_section_content(brief, "Project objectives")
    )
    purpose_paragraphs = (
        [purpose_text]
        if purpose_text and not _is_placeholder_only(purpose_text)
        else ["Not recorded in project documentation."]
    )

    # 3. Project Scope
    scope_text = (
        _clean_text(document.get("projectScope"))
        or _brief_section_content(brief, "Scope and deliverables")
    )
    scope_paragraphs = (
        [scope_text]
        if scope_text and not _is_placeholder_only(scope_text)
        else ["Not recorded in project documentation."]
    )

    # 4. Implemented Features and Functionality
    implemented_items = _normalize_list_items(document.get("implementedFunctionality"))
    for entry in document.get("developmentProgress") or []:
        if isinstance(entry, dict) and entry.get("status") == "Completed" and entry.get("category") in ("Task", "Implementation Note"):
            implemented_items.append(_clean_text(entry.get("title")))
    for row in progress_rows:
        if row["status"] == "Completed" and row["category"] in ("Task", "Implementation Note"):
            implemented_items.append(
                f"{row['title']} — {row['notes']}" if _clean_text(row["notes"]) else row["title"]
            )
    for item in document.get("deliverablesChecklist") or []:
        if isinstance(item, dict) and item.get("completed") and _clean_text(item.get("title")):
            implemented_items.append(_clean_text(item.get("title")))
    for task in task_rows:
        if task["status"] == "Completed":
            implemented_items.append(task["title"])
    implemented_items = _dedupe(implemented_items)

    # 5. Current Development Progress
    progress_items: List[str] = []
    for row in progress_rows:
        progress_items.append(
            _format_progress_line(
                _clean_text(row["title"]),
                _clean_text(row["status"]),
                _clean_text(row["category"]),
                _clean_text(row["notes"]),
            )
        )
    for entry in document.get("developmentProgress") or []:
        if isinstance(entry, dict):
            progress_items.append(
                _format_progress_line(
                    _clean_text(entry.get("title")),
                    _clean_text(entry.get("status")),
                    _clean_text(entry.get("category")),
                    _clean_text(entry.get("notes")),
                )
            )
        elif isinstance(entry, str) and entry.strip():
            progress_items.append(entry.strip())
    progress_items = _dedupe(progress_items)

    progress_paragraphs: List[str] = []
    if task_rows or progress_items:
        completed_tasks = sum(1 for t in task_rows if t["status"] == "Completed")
        in_progress_tasks = sum(1 for t in task_rows if t["status"] == "In Progress")
        blocked_tasks = sum(1 for t in task_rows if t["status"] == "Blocked")
        not_started_tasks = sum(1 for t in task_rows if t["status"] == "Not Started")
        if task_rows:
            progress_paragraphs.append(
                f"Tracked workspace tasks: {len(task_rows)} total "
                f"({completed_tasks} Completed, {in_progress_tasks} In Progress, "
                f"{not_started_tasks} Not Started, {blocked_tasks} Blocked)."
            )
    if not progress_items and not progress_paragraphs:
        progress_paragraphs = ["No development progress recorded yet."]

    # 6. Technical Architecture and Technology Stack
    arch_text = (
        _clean_text(document.get("technicalArchitecture"))
        or _clean_text(document.get("techStack"))
        or _brief_section_content(brief, "Technical constraints and integrations")
    )
    arch_items = _normalize_list_items(document.get("technologyStack"))
    arch_paragraphs: List[str] = []
    if arch_text and not _is_placeholder_only(arch_text):
        arch_paragraphs.append(arch_text)
    elif not arch_items:
        arch_paragraphs.append("Not recorded in project documentation.")

    # 7. Important Technical Decisions
    decision_items: List[str] = []
    for row in decision_rows:
        line = _clean_text(row["title"])
        if _clean_text(row["decision"]):
            line = f"{line}: {row['decision']}"
        if _clean_text(row["rationale"]):
            line = f"{line} (Rationale: {row['rationale']})"
        decision_items.append(line)
    for row in progress_rows:
        if row["category"] == "Technical Decision":
            decision_items.append(
                f"{row['title']} — {row['notes']}" if _clean_text(row["notes"]) else row["title"]
            )
    decision_items.extend(_normalize_list_items(document.get("technicalDecisions")))
    for change in approved_change_rows:
        if change["kind"] in ("technical_decision", "team_decision"):
            reason = _clean_text(change["reason"])
            text = _clean_text(change["proposed_content"])
            decision_items.append(f"{text} (Approved decision: {reason})" if reason else text)
    decision_items = _dedupe(decision_items)

    # 8. Dependencies and Integrations
    dependency_items = _dedupe(
        _normalize_list_items(document.get("dependencies"))
        + _normalize_list_items(document.get("integrations"))
    )

    # 9. Pending Tasks and Outstanding Work
    pending_items: List[str] = []
    for task in task_rows:
        if task["status"] != "Completed":
            desc = _clean_text(task["description"])
            prio = _clean_text(task["priority"])
            label = f"[{task['status']} · {prio}] {task['title']}" if prio else f"[{task['status']}] {task['title']}"
            pending_items.append(f"{label} — {desc}" if desc else label)
    for entry in document.get("pendingTasks") or []:
        if isinstance(entry, dict) and entry.get("status") == "Completed":
            continue
        pending_items.extend(_normalize_list_items([entry]))
    for row in progress_rows:
        if row["status"] in ("Not Started", "In Progress", "Blocked") and row["category"] == "Task":
            pending_items.append(
                _format_progress_line(
                    _clean_text(row["title"]),
                    _clean_text(row["status"]),
                    "",
                    _clean_text(row["notes"]),
                )
            )
    pending_items = _dedupe(pending_items)

    # 10. Known Issues and Limitations
    issue_items = _normalize_list_items(document.get("knownIssues")) + _normalize_list_items(document.get("limitations"))
    for task in task_rows:
        if task["status"] == "Blocked":
            desc = _clean_text(task["description"])
            issue_items.append(f"[Blocked] {task['title']}" + (f" — {desc}" if desc else ""))
    for row in progress_rows:
        if row["status"] == "Blocked":
            issue_items.append(f"[Blocked] {row['title']}" + (f" — {row['notes']}" if _clean_text(row["notes"]) else ""))
    for change in approved_change_rows:
        if change["kind"] == "pending_issue":
            issue_items.append(_clean_text(change["proposed_content"]))
    issue_items = _dedupe(issue_items)

    # 11. Maintenance Notes
    maintenance_items = _normalize_list_items(document.get("maintenanceNotes"))
    for row in progress_rows:
        if row["category"] == "Maintenance Note":
            maintenance_items.append(
                f"{row['title']} — {row['notes']}" if _clean_text(row["notes"]) else row["title"]
            )
    for entry in document.get("developmentProgress") or []:
        if isinstance(entry, dict) and entry.get("category") == "Maintenance Note":
            maintenance_items.append(
                f"{entry.get('title', '')} — {entry.get('notes', '')}".strip(" —")
            )
    maintenance_items = _dedupe(maintenance_items)

    # 12. Next Development Steps
    next_step_items = _dedupe(_normalize_list_items(document.get("nextSteps")))

    sections = [
        HandoverSection(1, HANDOVER_SECTION_TITLES[0], paragraphs=overview_paragraphs),
        HandoverSection(2, HANDOVER_SECTION_TITLES[1], paragraphs=purpose_paragraphs),
        HandoverSection(3, HANDOVER_SECTION_TITLES[2], paragraphs=scope_paragraphs),
        HandoverSection(
            4,
            HANDOVER_SECTION_TITLES[3],
            paragraphs=[] if implemented_items else ["No implemented features recorded yet."],
            items=implemented_items,
        ),
        HandoverSection(
            5,
            HANDOVER_SECTION_TITLES[4],
            paragraphs=progress_paragraphs,
            items=progress_items,
        ),
        HandoverSection(
            6,
            HANDOVER_SECTION_TITLES[5],
            paragraphs=arch_paragraphs,
            items=arch_items,
        ),
        HandoverSection(
            7,
            HANDOVER_SECTION_TITLES[6],
            paragraphs=[] if decision_items else ["No technical decisions recorded yet."],
            items=decision_items,
        ),
        HandoverSection(
            8,
            HANDOVER_SECTION_TITLES[7],
            paragraphs=[] if dependency_items else ["No dependencies or integrations recorded yet."],
            items=dependency_items,
        ),
        HandoverSection(
            9,
            HANDOVER_SECTION_TITLES[8],
            paragraphs=[] if pending_items else ["No pending tasks or outstanding work recorded."],
            items=pending_items,
        ),
        HandoverSection(
            10,
            HANDOVER_SECTION_TITLES[9],
            paragraphs=[] if issue_items else ["No known issues or limitations recorded."],
            items=issue_items,
        ),
        HandoverSection(
            11,
            HANDOVER_SECTION_TITLES[10],
            paragraphs=[] if maintenance_items else ["No maintenance notes recorded yet."],
            items=maintenance_items,
        ),
        HandoverSection(
            12,
            HANDOVER_SECTION_TITLES[11],
            paragraphs=[] if next_step_items else ["No next development steps recorded yet."],
            items=next_step_items,
        ),
    ]

    return HandoverDocument(
        project_title=project_title,
        generated_at=datetime.now(timezone.utc).isoformat(),
        sections=sections,
    )


def handover_to_markdown(doc: HandoverDocument) -> str:
    """Render a HandoverDocument as clean, structured Markdown."""
    blocks = [f"# Project Handover Document: {doc.project_title}"]
    for section in doc.sections:
        lines = [f"## {section.number}. {section.title}"]
        for paragraph in section.paragraphs:
            lines.append(paragraph)
        for item in section.items:
            lines.append(f"- {item}")
        blocks.append("\n\n".join(lines))
    return "\n\n".join(blocks)


def parse_handover_markdown(markdown: str, fallback_title: str = "Untitled Project") -> HandoverDocument:
    """Parse a handover Markdown preview back into a HandoverDocument for PDF export."""
    text = (markdown or "").strip()
    if not text:
        return HandoverDocument(
            project_title=fallback_title or "Untitled Project",
            generated_at=datetime.now(timezone.utc).isoformat(),
            sections=[],
        )

    title = fallback_title or "Untitled Project"
    sections: List[HandoverSection] = []
    current_section: Optional[HandoverSection] = None

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("# "):
            heading = line[2:].strip()
            if heading.lower().startswith("project handover document:"):
                parsed_title = heading.split(":", 1)[1].strip()
                if parsed_title:
                    title = parsed_title
            elif heading.lower() != "project handover document":
                title = heading
            continue
        if line.startswith("## "):
            heading = line[3:].strip()
            match = re.match(r"^(\d+)\.\s*(.+)$", heading)
            if match:
                number = int(match.group(1))
                sec_title = match.group(2).strip()
            else:
                number = len(sections) + 1
                sec_title = heading
            current_section = HandoverSection(number=number, title=sec_title)
            sections.append(current_section)
            continue

        if current_section is None:
            current_section = HandoverSection(number=1, title="Project Overview")
            sections.append(current_section)

        if line.startswith("- ") or line.startswith("* "):
            current_section.items.append(line[2:].strip())
        else:
            current_section.paragraphs.append(line)

    return HandoverDocument(
        project_title=title,
        generated_at=datetime.now(timezone.utc).isoformat(),
        sections=sections,
    )


def build_handover_filename(project_title: str) -> str:
    """Return a clean, meaningful PDF filename for the handover export."""
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", (project_title or "").strip()).strip("_")
    if not cleaned or cleaned.lower() == "briefready":
        return "BriefReady_Project_Handover.pdf"
    if cleaned.lower().startswith("briefready_"):
        return f"{cleaned[:64]}_Handover.pdf"
    return f"BriefReady_{cleaned[:50]}_Handover.pdf"


def _pdf_safe_text(text: str) -> str:
    normalized = text or ""
    for src, target in _UNICODE_FALLBACKS.items():
        normalized = normalized.replace(src, target)
    normalized = normalized.encode("latin-1", "replace").decode("latin-1")
    return escape(normalized)


class _NumberedCanvas(canvas.Canvas):
    """Canvas that renders 'Page X of Y' footers and subtle headers."""

    def __init__(self, *args, document_title: str = "Project Handover Document", **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []
        self._document_title = document_title

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        total_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self._draw_chrome(total_pages)
            super().showPage()
        super().save()

    def _draw_chrome(self, total_pages: int) -> None:
        page_num = self._pageNumber
        width, height = LETTER
        self.saveState()
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)

        if page_num > 1:
            self.setFont("Helvetica", 8.5)
            self.setFillColor(colors.HexColor("#64748B"))
            header_title = self._document_title[:70]
            self.drawString(0.75 * inch, height - 0.5 * inch, f"BriefReady Project Handover -- {header_title}")
            self.line(0.75 * inch, height - 0.56 * inch, width - 0.75 * inch, height - 0.56 * inch)

        self.line(0.75 * inch, 0.58 * inch, width - 0.75 * inch, 0.58 * inch)
        self.setFont("Helvetica", 8.5)
        self.setFillColor(colors.HexColor("#64748B"))
        self.drawString(0.75 * inch, 0.42 * inch, "BriefReady -- Project Handover Document")
        self.drawRightString(width - 0.75 * inch, 0.42 * inch, f"Page {page_num} of {total_pages}")
        self.restoreState()


def render_handover_pdf(doc: HandoverDocument) -> bytes:
    """Render a HandoverDocument to a cleanly formatted PDF byte stream."""
    buffer = io.BytesIO()
    pdf_doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.75 * inch,
        rightMargin=0.75 * inch,
        topMargin=0.78 * inch,
        bottomMargin=0.78 * inch,
        title=f"{doc.project_title} - Project Handover Document",
        author="BriefReady",
    )

    styles = getSampleStyleSheet()
    kicker_style = ParagraphStyle(
        "HandoverKicker",
        parent=styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=9,
        leading=12,
        textColor=colors.HexColor("#047857"),
        spaceAfter=4,
    )
    title_style = ParagraphStyle(
        "HandoverTitle",
        parent=styles["Title"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=25,
        textColor=colors.HexColor("#064E3B"),
        alignment=0,
        spaceAfter=6,
    )
    meta_style = ParagraphStyle(
        "HandoverMeta",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#64748B"),
        spaceAfter=10,
    )
    heading_style = ParagraphStyle(
        "HandoverSectionHeading",
        parent=styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=12.5,
        leading=17,
        textColor=colors.HexColor("#064E3B"),
        spaceBefore=12,
        spaceAfter=5,
        keepWithNext=True,
    )
    body_style = ParagraphStyle(
        "HandoverBody",
        parent=styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=14.5,
        textColor=colors.HexColor("#1F2937"),
        spaceAfter=5,
    )
    bullet_style = ParagraphStyle(
        "HandoverBullet",
        parent=body_style,
        leftIndent=16,
        firstLineIndent=-10,
        spaceAfter=4,
    )

    generated_label = doc.generated_at[:10] if doc.generated_at else datetime.now(timezone.utc).strftime("%Y-%m-%d")

    story = [
        Paragraph("PROJECT HANDOVER DOCUMENT", kicker_style),
        Paragraph(_pdf_safe_text(doc.project_title), title_style),
        Paragraph(_pdf_safe_text(f"Generated: {generated_label}"), meta_style),
        HRFlowable(width="100%", thickness=1, color=colors.HexColor("#047857"), spaceAfter=10),
    ]

    for section in doc.sections:
        story.append(Paragraph(_pdf_safe_text(f"{section.number}. {section.title}"), heading_style))
        for paragraph in section.paragraphs:
            story.append(Paragraph(_pdf_safe_text(paragraph), body_style))
        for item in section.items:
            story.append(Paragraph(f"-&nbsp;&nbsp;{_pdf_safe_text(item)}", bullet_style))
        story.append(Spacer(1, 4))

    safe_title = doc.project_title
    for src, target in _UNICODE_FALLBACKS.items():
        safe_title = safe_title.replace(src, target)
    safe_title = safe_title.encode("latin-1", "replace").decode("latin-1")

    pdf_doc.build(
        story,
        canvasmaker=lambda *args, **kwargs: _NumberedCanvas(*args, document_title=safe_title, **kwargs),
    )
    return buffer.getvalue()
