import io
import json
import textwrap
from typing import Any, Dict, List

from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer


def export_analysis_json(analysis: Dict[str, Any]) -> bytes:
    payload = json.dumps(analysis, ensure_ascii=True, indent=2)
    return payload.encode("utf-8")


def export_analysis_txt(analysis: Dict[str, Any], file_name: str) -> bytes:
    lines = [
        f"Sloth Structured Analysis Report: {file_name}",
        "=" * 72,
        "",
        "Executive Summary",
        "-" * 40,
        analysis.get("executive_summary") or analysis.get("summary") or "No summary available.",
        "",
        "Document Overview",
        "-" * 40,
        analysis.get("document_overview") or "No overview available.",
        "",
    ]

    lines.extend(_format_section("Key Findings", analysis.get("key_findings") or []))
    lines.extend(_format_section("Detected Inconsistencies", analysis.get("detected_inconsistencies") or analysis.get("issues_detected") or []))
    lines.extend(_format_section("Missing Information", analysis.get("missing_information") or []))
    lines.extend(_format_section("AI Inferences", analysis.get("ai_inferences") or analysis.get("assumptions_made") or []))
    lines.extend(_format_section("Recommendations", analysis.get("recommendations") or []))
    lines.extend(_format_section("Confidence Assessment", analysis.get("confidence_assessment") or analysis.get("confidence_notes") or []))

    extracted = analysis.get("extracted_data") or analysis.get("records") or []
    lines.append("Extracted Data")
    lines.append("-" * 40)
    if extracted:
        for index, record in enumerate(extracted[:50], start=1):
            lines.append(f"{index}. {json.dumps(record, ensure_ascii=True)}")
    else:
        lines.append("No extracted data available.")
    lines.append("")

    appendix = analysis.get("appendix") or {}
    lines.append("Appendix")
    lines.append("-" * 40)
    lines.append(json.dumps(appendix, ensure_ascii=True, indent=2))

    return "\n".join(lines).encode("utf-8")


def export_analysis_pdf(analysis: Dict[str, Any], file_name: str) -> bytes:
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(buffer, pagesize=letter, title=file_name)
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f"Structured Analysis Report: {file_name}", styles["Title"]))
    story.append(Spacer(1, 12))

    sections = [
        ("Executive Summary", analysis.get("executive_summary") or analysis.get("summary") or "No summary available."),
        ("Document Overview", analysis.get("document_overview") or "No overview available."),
    ]
    for heading, body in sections:
        story.append(Paragraph(heading, styles["Heading2"]))
        story.append(Paragraph(_escape_pdf_text(body), styles["BodyText"]))
        story.append(Spacer(1, 12))

    list_sections = [
        ("Key Findings", analysis.get("key_findings") or []),
        ("Detected Inconsistencies", analysis.get("detected_inconsistencies") or analysis.get("issues_detected") or []),
        ("Missing Information", analysis.get("missing_information") or []),
        ("AI Inferences", analysis.get("ai_inferences") or analysis.get("assumptions_made") or []),
        ("Recommendations", analysis.get("recommendations") or []),
        ("Confidence Assessment", analysis.get("confidence_assessment") or analysis.get("confidence_notes") or []),
    ]
    for heading, items in list_sections:
        story.append(Paragraph(heading, styles["Heading2"]))
        if items:
            for item in items[:30]:
                story.append(Paragraph(f"- {_escape_pdf_text(str(item))}", styles["BodyText"]))
        else:
            story.append(Paragraph("None recorded.", styles["BodyText"]))
        story.append(Spacer(1, 12))

    extracted = analysis.get("extracted_data") or analysis.get("records") or []
    story.append(Paragraph("Extracted Data", styles["Heading2"]))
    if extracted:
        for record in extracted[:20]:
            story.append(Paragraph(_escape_pdf_text(json.dumps(record, ensure_ascii=True)), styles["BodyText"]))
    else:
        story.append(Paragraph("No extracted data available.", styles["BodyText"]))
    story.append(Spacer(1, 12))

    appendix = analysis.get("appendix") or {}
    story.append(Paragraph("Appendix", styles["Heading2"]))
    story.append(Paragraph(_escape_pdf_text(json.dumps(appendix, ensure_ascii=True)), styles["BodyText"]))

    doc.build(story)
    pdf_bytes = buffer.getvalue()
    buffer.close()
    return pdf_bytes


def export_analysis_docx(analysis: Dict[str, Any], file_name: str) -> bytes:
    from docx import Document

    document = Document()
    document.add_heading(f"Structured Analysis Report: {file_name}", level=0)

    document.add_heading("Executive Summary", level=1)
    document.add_paragraph(analysis.get("executive_summary") or analysis.get("summary") or "No summary available.")

    document.add_heading("Document Overview", level=1)
    document.add_paragraph(analysis.get("document_overview") or "No overview available.")

    _add_docx_list_section(document, "Key Findings", analysis.get("key_findings") or [])
    _add_docx_list_section(document, "Detected Inconsistencies", analysis.get("detected_inconsistencies") or analysis.get("issues_detected") or [])
    _add_docx_list_section(document, "Missing Information", analysis.get("missing_information") or [])
    _add_docx_list_section(document, "AI Inferences", analysis.get("ai_inferences") or analysis.get("assumptions_made") or [])
    _add_docx_list_section(document, "Recommendations", analysis.get("recommendations") or [])
    _add_docx_list_section(document, "Confidence Assessment", analysis.get("confidence_assessment") or analysis.get("confidence_notes") or [])

    document.add_heading("Extracted Data", level=1)
    extracted = analysis.get("extracted_data") or analysis.get("records") or []
    if extracted:
        for record in extracted[:50]:
            document.add_paragraph(json.dumps(record, ensure_ascii=True), style="List Bullet")
    else:
        document.add_paragraph("No extracted data available.")

    document.add_heading("Appendix", level=1)
    document.add_paragraph(json.dumps(analysis.get("appendix") or {}, ensure_ascii=True, indent=2))

    buffer = io.BytesIO()
    document.save(buffer)
    payload = buffer.getvalue()
    buffer.close()
    return payload


def export_analysis_png(analysis: Dict[str, Any], file_name: str) -> bytes:
    from PIL import Image, ImageDraw, ImageFont

    lines: List[str] = [
        f"Sloth Analysis Report: {file_name}",
        "",
        "Executive Summary",
        analysis.get("executive_summary") or analysis.get("summary") or "No summary available.",
        "",
        "Key Findings",
    ]
    findings = analysis.get("key_findings") or []
    if findings:
        lines.extend([f"- {item}" for item in findings[:8]])
    else:
        lines.append("- None recorded.")

    lines.extend(["", "Recommendations"])
    recommendations = analysis.get("recommendations") or []
    if recommendations:
        lines.extend([f"- {item}" for item in recommendations[:8]])
    else:
        lines.append("- None recorded.")

    wrapped: List[str] = []
    for line in lines:
        if not line:
            wrapped.append("")
            continue
        wrapped.extend(textwrap.wrap(line, width=90) or [""])

    font = ImageFont.load_default()
    line_height = 18
    padding = 32
    width = 1200
    height = max(800, padding * 2 + line_height * len(wrapped))

    image = Image.new("RGB", (width, height), color=(10, 10, 16))
    draw = ImageDraw.Draw(image)
    y = padding
    for line in wrapped:
        draw.text((padding, y), line, fill=(235, 235, 245), font=font)
        y += line_height

    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    payload = buffer.getvalue()
    buffer.close()
    return payload


def _format_section(title: str, items: List[Any]) -> List[str]:
    lines = [title, "-" * 40]
    if items:
        for item in items:
            lines.append(f"- {item}")
    else:
        lines.append("- None recorded.")
    lines.append("")
    return lines


def _add_docx_list_section(document, title: str, items: List[Any]) -> None:
    document.add_heading(title, level=1)
    if items:
        for item in items:
            document.add_paragraph(str(item), style="List Bullet")
    else:
        document.add_paragraph("None recorded.")


def _escape_pdf_text(value: str) -> str:
    return (
        str(value)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )
