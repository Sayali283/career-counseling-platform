from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import LETTER
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer

TEMPLATE_ACCENTS = {
    "modern": colors.HexColor("#2c5282"),
    "professional": colors.HexColor("#1f2937"),
    "creative": colors.HexColor("#6b46c1"),
}


def _safe_html(text: str) -> str:
    return escape(text or "").replace("\r\n", "\n").replace("\n", "<br/>")


def render_resume_pdf(resume) -> bytes:
    """Generate a clean, selectable-text ATS-friendly PDF resume."""
    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=LETTER,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title=f"{resume.full_name} - Resume",
    )

    accent = TEMPLATE_ACCENTS.get(resume.template, TEMPLATE_ACCENTS["modern"])
    base_styles = getSampleStyleSheet()

    name_style = ParagraphStyle(
        "ResumeName",
        parent=base_styles["Heading1"],
        fontName="Helvetica-Bold",
        fontSize=20,
        leading=24,
        textColor=accent,
        alignment=1,
        spaceAfter=4,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#4a5568"),
        alignment=1,
        spaceAfter=10,
    )
    section_style = ParagraphStyle(
        "SectionTitle",
        parent=base_styles["Heading2"],
        fontName="Helvetica-Bold",
        fontSize=11,
        leading=14,
        textColor=accent,
        spaceBefore=10,
        spaceAfter=4,
    )
    item_title_style = ParagraphStyle(
        "ItemTitle",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10,
        leading=13,
        textColor=colors.HexColor("#1a202c"),
        spaceAfter=2,
    )
    body_style = ParagraphStyle(
        "ResumeBody",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#2d3748"),
        spaceAfter=6,
    )

    story = [
        Paragraph(escape(resume.full_name), name_style),
        Paragraph(
            f"{escape(resume.email)}  |  {escape(resume.country_code)} {escape(resume.phone)}",
            contact_style,
        ),
        HRFlowable(width="100%", thickness=1.2, color=accent, spaceAfter=8),
    ]

    educations = list(resume.educations.all())
    if educations:
        story.append(Paragraph("EDUCATION", section_style))
        for edu in educations:
            level_txt = f" ({escape(edu.get_level_display())})" if edu.level != "other" else ""
            story.append(
                Paragraph(
                    f"{escape(edu.degree)}{level_txt} — {escape(edu.year)}",
                    item_title_style,
                )
            )
            details = escape(edu.institution)
            if edu.grade:
                details += f" | Grade: {escape(edu.grade)}"
            story.append(Paragraph(details, body_style))

    experiences = list(resume.experiences.all())
    if experiences:
        story.append(Paragraph("WORK EXPERIENCE", section_style))
        for exp in experiences:
            story.append(
                Paragraph(
                    f"{escape(exp.job_title)} — {escape(exp.company)} ({escape(exp.start_date)} – {escape(exp.end_date)})",
                    item_title_style,
                )
            )
            if exp.description:
                story.append(Paragraph(_safe_html(exp.description), body_style))

    if resume.skills:
        story.append(Paragraph("SKILLS", section_style))
        story.append(Paragraph(_safe_html(resume.skills), body_style))

    if resume.projects:
        story.append(Paragraph("PROJECTS", section_style))
        story.append(Paragraph(_safe_html(resume.projects), body_style))

    if resume.certifications:
        story.append(Paragraph("CERTIFICATIONS & ACHIEVEMENTS", section_style))
        story.append(Paragraph(_safe_html(resume.certifications), body_style))

    story.append(Spacer(1, 4))
    doc.build(story)
    return buffer.getvalue()
