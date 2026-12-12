from io import BytesIO
from xml.sax.saxutils import escape, quoteattr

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


def _append_bullet_section(story, heading, entries, section_style, bullet_style):
    if not entries:
        return
    story.append(Paragraph(heading, section_style))
    for entry in entries:
        if entry["title"]:
            line = f"&bull; <b>{escape(entry['title'])}</b>"
            if entry["detail"]:
                line += f" — {escape(entry['detail'])}"
        else:
            line = f"&bull; {escape(entry['detail'])}"
        story.append(Paragraph(line, bullet_style))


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
        spaceAfter=3,
    )
    headline_style = ParagraphStyle(
        "ResumeHeadline",
        parent=base_styles["Normal"],
        fontName="Helvetica-Bold",
        fontSize=10.5,
        leading=13,
        textColor=colors.HexColor("#2d3748"),
        alignment=1,
        spaceAfter=3,
    )
    contact_style = ParagraphStyle(
        "ResumeContact",
        parent=base_styles["Normal"],
        fontName="Helvetica",
        fontSize=9.5,
        leading=13,
        textColor=colors.HexColor("#4a5568"),
        alignment=1,
        spaceAfter=4,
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
    bullet_style = ParagraphStyle(
        "ResumeBullet",
        parent=body_style,
        leftIndent=12,
        firstLineIndent=-8,
        spaceAfter=3.5,
    )

    story = [Paragraph(escape(resume.full_name), name_style)]
    if (resume.headline or "").strip():
        story.append(Paragraph(escape(resume.headline.strip()), headline_style))

    contact_line = "  |  ".join(escape(item) for item in resume.contact_items())
    links = resume.profile_links()
    if contact_line:
        story.append(
            Paragraph(
                contact_line,
                contact_style if links else ParagraphStyle(
                    "ResumeContactLast", parent=contact_style, spaceAfter=8
                ),
            )
        )
    if links:
        links_markup = "  |  ".join(
            f'<link href={quoteattr(lk["url"])}>{escape(lk["label"])}: {escape(lk["display"])}</link>'
            for lk in links
        )
        story.append(
            Paragraph(
                links_markup,
                ParagraphStyle(
                    "ResumeLinks",
                    parent=contact_style,
                    textColor=accent,
                    spaceAfter=8,
                ),
            )
        )

    story.append(HRFlowable(width="100%", thickness=1.2, color=accent, spaceAfter=8))

    if (resume.summary or "").strip():
        story.append(Paragraph("PROFESSIONAL SUMMARY", section_style))
        story.append(Paragraph(_safe_html(resume.summary.strip()), body_style))

    educations = list(resume.educations.all())
    if educations:
        story.append(Paragraph("EDUCATION", section_style))
        for edu in educations:
            story.append(
                Paragraph(
                    f"{escape(edu.format_heading())} — {escape(edu.year)}",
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

    skill_groups = resume.parsed_skill_groups()
    if skill_groups:
        story.append(Paragraph("SKILLS", section_style))
        for group in skill_groups:
            joined = escape(", ".join(group["items"]))
            if group["label"]:
                story.append(
                    Paragraph(f"<b>{escape(group['label'])}:</b> {joined}", body_style)
                )
            else:
                story.append(Paragraph(joined, body_style))

    _append_bullet_section(story, "PROJECTS", resume.parsed_projects(), section_style, bullet_style)
    _append_bullet_section(
        story,
        "CERTIFICATIONS & ACHIEVEMENTS",
        resume.parsed_certifications(),
        section_style,
        bullet_style,
    )

    story.append(Spacer(1, 4))
    doc.build(story)
    return buffer.getvalue()
