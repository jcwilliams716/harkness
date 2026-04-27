# utils/memo_writer.py — Harkness v2
# Generates structured investment memos from debate rounds.
# Organizes by analysis dimension (not by agent) for readability.
# Outputs both Markdown and a formatted PDF.

import os
import re
from datetime import datetime
from agents.personas import MEMO_SECTIONS as SECTION_MAP

# ── ReportLab imports ────────────────────────────────────────────────────────
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak, KeepTogether,
)
from reportlab.platypus.flowables import Flowable


# ── Colour palette (matches Valar memo aesthetic) ────────────────────────────
DARK_BG    = colors.HexColor("#0D1117")
ACCENT     = colors.HexColor("#2563EB")   # Blue
ACCENT2    = colors.HexColor("#10B981")   # Green for INVEST
DANGER     = colors.HexColor("#EF4444")   # Red for PASS
GOLD       = colors.HexColor("#F59E0B")   # Amber for warnings
MID_GREY   = colors.HexColor("#374151")
LIGHT_GREY = colors.HexColor("#9CA3AF")
BORDER     = colors.HexColor("#1F2937")
WHITE      = colors.white
OFF_WHITE  = colors.HexColor("#F9FAFB")
CARD_BG    = colors.HexColor("#111827")


def _build_styles():
    base = getSampleStyleSheet()

    def s(name, **kw):
        return ParagraphStyle(name, **kw)

    return {
        "cover_company": s("cover_company",
            fontName="Helvetica-Bold", fontSize=32, textColor=WHITE,
            spaceAfter=6, alignment=TA_LEFT),

        "cover_sub": s("cover_sub",
            fontName="Helvetica", fontSize=13, textColor=LIGHT_GREY,
            spaceAfter=4, alignment=TA_LEFT),

        "cover_meta": s("cover_meta",
            fontName="Helvetica", fontSize=10, textColor=LIGHT_GREY,
            spaceAfter=2, alignment=TA_LEFT),

        "recommendation": s("recommendation",
            fontName="Helvetica-Bold", fontSize=22, textColor=WHITE,
            spaceAfter=4, alignment=TA_LEFT),

        "confidence": s("confidence",
            fontName="Helvetica", fontSize=12, textColor=LIGHT_GREY,
            spaceAfter=0, alignment=TA_LEFT),

        "section_header": s("section_header",
            fontName="Helvetica-Bold", fontSize=14, textColor=WHITE,
            spaceBefore=18, spaceAfter=8, alignment=TA_LEFT),

        "agent_name": s("agent_name",
            fontName="Helvetica-Bold", fontSize=11, textColor=ACCENT,
            spaceBefore=12, spaceAfter=2),

        "agent_meta": s("agent_meta",
            fontName="Helvetica-Oblique", fontSize=9, textColor=LIGHT_GREY,
            spaceAfter=6),

        "body": s("body",
            fontName="Helvetica", fontSize=9, textColor=OFF_WHITE,
            spaceAfter=6, leading=14),

        "body_bold": s("body_bold",
            fontName="Helvetica-Bold", fontSize=9, textColor=OFF_WHITE,
            spaceAfter=4, leading=14),

        "callout": s("callout",
            fontName="Helvetica-Oblique", fontSize=9, textColor=GOLD,
            spaceAfter=6, leading=13,
            leftIndent=12, borderPad=4),

        "meta_feedback": s("meta_feedback",
            fontName="Helvetica-Oblique", fontSize=8.5, textColor=LIGHT_GREY,
            spaceAfter=6, leading=12, leftIndent=12),

        "bullet": s("bullet",
            fontName="Helvetica", fontSize=9, textColor=OFF_WHITE,
            spaceAfter=3, leading=13, leftIndent=14, bulletIndent=4),

        "footer": s("footer",
            fontName="Helvetica", fontSize=8, textColor=LIGHT_GREY,
            alignment=TA_CENTER),

        "scorecard_header": s("scorecard_header",
            fontName="Helvetica-Bold", fontSize=8, textColor=WHITE),

        "scorecard_cell": s("scorecard_cell",
            fontName="Helvetica", fontSize=8, textColor=OFF_WHITE),
    }


def _safe(text: str) -> str:
    """Escape XML special chars for ReportLab Paragraph."""
    if not text:
        return ""
    text = text.replace("&", "&amp;")
    text = text.replace("<", "&lt;")
    text = text.replace(">", "&gt;")
    return text


def _clean_markdown(text: str) -> str:
    """Strip markdown formatting for PDF body text."""
    # Remove bold/italic markers
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*', r'\1', text)
    text = re.sub(r'__(.+?)__', r'\1', text)
    text = re.sub(r'_(.+?)_', r'\1', text)
    # Remove markdown headers
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    # Remove horizontal rules
    text = re.sub(r'^---+$', '', text, flags=re.MULTILINE)
    # Remove backticks
    text = text.replace('`', '')
    return text.strip()


def _recommendation_color(direction: str) -> colors.Color:
    d = direction.upper()
    if "PASS" in d:
        return DANGER
    if "INVEST" in d or "LEAD" in d or "PARTICIPATION" in d or "TRACKING" in d:
        return ACCENT2
    return GOLD


class DarkRect(Flowable):
    """Full-width dark rectangle background block."""
    def __init__(self, height, fill_color=CARD_BG, radius=4):
        Flowable.__init__(self)
        self.height = height
        self.fill_color = fill_color
        self.radius = radius

    def draw(self):
        self.canv.setFillColor(self.fill_color)
        self.canv.roundRect(0, 0, self.width, self.height,
                            self.radius, fill=1, stroke=0)


def _header_footer(canvas, doc):
    """Draw header bar and footer on every page."""
    w, h = letter
    canvas.saveState()

    # Top accent bar
    canvas.setFillColor(ACCENT)
    canvas.rect(0, h - 36, w, 36, fill=1, stroke=0)
    canvas.setFillColor(WHITE)
    canvas.setFont("Helvetica-Bold", 11)
    canvas.drawString(0.5 * inch, h - 23, "HARKNESS")
    canvas.setFont("Helvetica", 9)
    canvas.drawRightString(w - 0.5 * inch, h - 23, "Infinite Capital — Investment Diligence")

    # Bottom footer
    canvas.setFillColor(DARK_BG)
    canvas.rect(0, 0, w, 28, fill=1, stroke=0)
    canvas.setFillColor(LIGHT_GREY)
    canvas.setFont("Helvetica", 7.5)
    canvas.drawCentredString(w / 2, 10,
        f"Confidential — Generated by Harkness v2 — Page {doc.page}")

    canvas.restoreState()


def _build_cover(company, sector, stage, date_str, consensus, memo_score, story, styles):
    """Build the cover / executive summary section."""
    w = 7.5 * inch  # usable width

    direction = consensus.get("direction", "N/A")
    confidence = consensus.get("confidence", "?")
    summary = consensus.get("summary", "")
    rec_color = _recommendation_color(direction)

    # ── Cover card background ────────────────────────────────────────────────
    story.append(Spacer(1, 0.15 * inch))

    # Company name
    story.append(Paragraph(_safe(company), styles["cover_company"]))
    story.append(HRFlowable(width="100%", thickness=2, color=ACCENT, spaceAfter=8))

    # Metadata row as a table
    meta_data = [
        [Paragraph("Sector", styles["cover_meta"]),
         Paragraph(_safe(sector), styles["cover_meta"]),
         Paragraph("Stage", styles["cover_meta"]),
         Paragraph(_safe(stage), styles["cover_meta"]),
         Paragraph("Date", styles["cover_meta"]),
         Paragraph(date_str, styles["cover_meta"]),
         Paragraph("Memo Quality", styles["cover_meta"]),
         Paragraph(f"{memo_score}/10", styles["cover_meta"])],
    ]
    meta_table = Table(meta_data, colWidths=[0.7*inch, 1.4*inch, 0.5*inch,
                                              1.0*inch, 0.4*inch, 1.1*inch,
                                              0.9*inch, 0.55*inch])
    meta_table.setStyle(TableStyle([
        ("TEXTCOLOR", (0, 0), (-1, -1), LIGHT_GREY),
        ("FONTNAME", (0, 0), (0, 0), "Helvetica-Bold"),
        ("FONTNAME", (2, 0), (2, 0), "Helvetica-Bold"),
        ("FONTNAME", (4, 0), (4, 0), "Helvetica-Bold"),
        ("FONTNAME", (6, 0), (6, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
    ]))
    story.append(meta_table)
    story.append(Spacer(1, 0.2 * inch))

    # Recommendation banner
    rec_data = [[
        Paragraph(f"RECOMMENDATION: {_safe(direction)}", ParagraphStyle(
            "rec_big", fontName="Helvetica-Bold", fontSize=20,
            textColor=rec_color, alignment=TA_LEFT)),
        Paragraph(f"Confidence: {confidence}/10", ParagraphStyle(
            "conf", fontName="Helvetica", fontSize=12,
            textColor=LIGHT_GREY, alignment=TA_RIGHT)),
    ]]
    rec_table = Table(rec_data, colWidths=[4.5*inch, 3.0*inch])
    rec_table.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("BACKGROUND", (0, 0), (-1, -1), CARD_BG),
        ("ROUNDEDCORNERS", [6]),
        ("TOPPADDING", (0, 0), (-1, -1), 10),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (0, 0), 14),
        ("RIGHTPADDING", (-1, 0), (-1, 0), 14),
    ]))
    story.append(rec_table)
    story.append(Spacer(1, 0.15 * inch))

    # Summary text
    if summary:
        for line in _clean_markdown(summary).split("\n"):
            line = line.strip()
            if line:
                story.append(Paragraph(_safe(line), styles["body"]))

    story.append(Spacer(1, 0.1 * inch))


def _build_meta_callouts(groupthink, gaps, strongest, weakest, story, styles):
    """Groupthink warning, gaps, strongest/weakest."""
    if groupthink.get("detected"):
        story.append(Paragraph(
            f"Groupthink Warning: {_safe(groupthink.get('details', ''))}",
            styles["callout"]))

    if gaps:
        story.append(Paragraph("Critical Gaps Identified:", styles["body_bold"]))
        for gap in gaps:
            story.append(Paragraph(f"• {_safe(gap)}", styles["bullet"]))
        story.append(Spacer(1, 4))

    if strongest.get("agent"):
        story.append(Paragraph(
            f"Strongest Analysis: {_safe(strongest['agent'])} — {_safe(strongest.get('reason', ''))}",
            styles["body"]))
    if weakest.get("agent"):
        story.append(Paragraph(
            f"Weakest Analysis: {_safe(weakest['agent'])} — {_safe(weakest.get('reason', ''))}",
            styles["body"]))

    story.append(Spacer(1, 0.15 * inch))


def _build_agent_block(r, agent_grade, story, styles):
    """Render one agent's response block."""
    overall = agent_grade.get("overall", "?")
    specificity = agent_grade.get("deal_specificity", {}).get("score", "?")

    block = []
    block.append(Paragraph(
        f"{_safe(r['name'])}  <font color='#9CA3AF' size='9'>({_safe(r.get('role', ''))})</font>",
        styles["agent_name"]))
    block.append(Paragraph(
        f"Score: {overall}/10  |  Deal Specificity: {specificity}/10",
        styles["agent_meta"]))

    # Render response body — split into paragraphs
    response_text = _clean_markdown(r.get("response", ""))
    for line in response_text.split("\n"):
        line = line.strip()
        if not line:
            continue
        if line.startswith(("- ", "* ", "• ")):
            block.append(Paragraph(f"• {_safe(line[2:])}", styles["bullet"]))
        elif re.match(r'^\d+\.', line):
            block.append(Paragraph(_safe(line), styles["bullet"]))
        else:
            block.append(Paragraph(_safe(line), styles["body"]))

    # Meta feedback
    fb = agent_grade.get("feedback", "")
    if fb:
        block.append(Paragraph(
            f"Meta-Grader: {_safe(_clean_markdown(fb))}",
            styles["meta_feedback"]))

    story.append(KeepTogether(block[:6]))  # keep name + first few lines together
    for item in block[6:]:
        story.append(item)

    story.append(HRFlowable(width="100%", thickness=0.5,
                             color=BORDER, spaceAfter=6, spaceBefore=6))


def _build_scorecard(responses, agent_grades, story, styles):
    """Render the agent scorecard table."""
    story.append(Paragraph("Agent Scorecard", styles["section_header"]))
    story.append(HRFlowable(width="100%", thickness=1, color=ACCENT, spaceAfter=8))

    headers = ["Agent", "Overall", "Clarity", "Sourcing", "Depth", "Role Fit", "Specificity"]
    data = [[Paragraph(h, styles["scorecard_header"]) for h in headers]]

    for r in responses:
        ag = agent_grades.get(r["name"], {})
        row = [
            Paragraph(_safe(r["name"]), styles["scorecard_cell"]),
            Paragraph(str(ag.get("overall", "?")), styles["scorecard_cell"]),
            Paragraph(str(ag.get("clarity", {}).get("score", "?")), styles["scorecard_cell"]),
            Paragraph(str(ag.get("sourcing", {}).get("score", "?")), styles["scorecard_cell"]),
            Paragraph(str(ag.get("analytical_depth", {}).get("score", "?")), styles["scorecard_cell"]),
            Paragraph(str(ag.get("role_alignment", {}).get("score", "?")), styles["scorecard_cell"]),
            Paragraph(str(ag.get("deal_specificity", {}).get("score", "?")), styles["scorecard_cell"]),
        ]
        data.append(row)

    col_widths = [2.2*inch, 0.7*inch, 0.7*inch, 0.75*inch, 0.6*inch, 0.7*inch, 0.85*inch]
    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), WHITE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [CARD_BG, BORDER]),
        ("TEXTCOLOR", (0, 1), (-1, -1), OFF_WHITE),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ("LEFTPADDING", (0, 0), (0, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.3, BORDER),
    ]))
    story.append(table)
    story.append(Spacer(1, 0.2 * inch))


def _build_diligence(responses, story, styles):
    """Consolidated outstanding diligence requests."""
    story.append(PageBreak())
    story.append(Paragraph("Outstanding Diligence Request List", styles["section_header"]))
    story.append(HRFlowable(width="100%", thickness=1, color=ACCENT, spaceAfter=8))
    story.append(Paragraph(
        "Consolidated from all agent analyses. Send this list to the company to fill critical gaps.",
        styles["body"]))
    story.append(Spacer(1, 8))

    request_num = 1
    found_any = False
    for r in responses:
        response_text = r.get("response", "")
        dr_match = re.search(
            r'\*\*Outstanding Diligence Requests?\*\*:?\s*\n(.*?)(?=\n\*\*|\n---|\n##|\Z)',
            response_text, re.DOTALL)
        if not dr_match:
            continue
        items = []
        for line in dr_match.group(1).strip().split('\n'):
            line = line.strip()
            if line and (line.startswith('-') or line.startswith('*') or
                         (line and line[0].isdigit())):
                clean = re.sub(r'^[-*\d.)\s]+', '', line).strip()
                if clean:
                    items.append(clean)
        if items:
            found_any = True
            story.append(Paragraph(
                f"{_safe(r['name'])}  <font color='#9CA3AF'>({_safe(r.get('role', ''))})</font>",
                styles["agent_name"]))
            for item in items:
                story.append(Paragraph(f"{request_num}. {_safe(item)}", styles["bullet"]))
                request_num += 1
            story.append(Spacer(1, 6))

    if not found_any:
        story.append(Paragraph("No specific diligence requests were generated this round.", styles["body"]))


def write_pdf(
    question: str,
    company: str,
    sector: str,
    stage: str,
    round_num: int,
    responses: list,
    grades: dict,
    output_dir: str,
    timestamp: str,
) -> str:
    """Generate a formatted PDF memo. Returns the PDF file path."""
    os.makedirs(output_dir, exist_ok=True)
    filename = f"harkness_memo_{company.replace(' ', '_')}_{timestamp}_R{round_num}.pdf"
    filepath = os.path.join(output_dir, filename)

    doc = SimpleDocTemplate(
        filepath,
        pagesize=letter,
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.5 * inch,
        title=f"Harkness — {company}",
        author="Harkness v2 / Infinite Capital",
    )

    styles = _build_styles()
    story = []

    # Extract grading data
    consensus    = grades.get("consensus_recommendation", {})
    memo_score   = grades.get("memo_quality_score", "?")
    groupthink   = grades.get("groupthink_alert", {})
    gaps         = grades.get("critical_gaps", [])
    agent_grades = {ag["agent"]: ag for ag in grades.get("agent_grades", [])}
    strongest    = grades.get("strongest_response", {})
    weakest      = grades.get("weakest_response", {})
    struct       = grades.get("structural_recommendations", {})

    response_map = {r["name"]: r for r in responses}
    date_str = datetime.strptime(timestamp, "%Y%m%d_%H%M").strftime("%B %d, %Y") \
               if len(timestamp) == 13 else timestamp

    # ── Cover + Executive Summary ────────────────────────────────────────────
    _build_cover(company, sector, stage, date_str, consensus, memo_score, story, styles)
    _build_meta_callouts(groupthink, gaps, strongest, weakest, story, styles)

    # ── Analysis Sections ────────────────────────────────────────────────────
    for section_name, agents in SECTION_MAP.items():
        if section_name == "Executive Summary":
            continue
        section_responses = [response_map[a] for a in agents if a in response_map]
        if not section_responses:
            continue

        story.append(Paragraph(section_name, styles["section_header"]))
        story.append(HRFlowable(width="100%", thickness=1, color=ACCENT, spaceAfter=8))

        for r in section_responses:
            _build_agent_block(r, agent_grades.get(r["name"], {}), story, styles)

    # ── Scorecard ────────────────────────────────────────────────────────────
    story.append(PageBreak())
    _build_scorecard(responses, agent_grades, story, styles)

    # ── Structural Recommendations ───────────────────────────────────────────
    if struct:
        story.append(Paragraph("Structural Recommendations", styles["section_header"]))
        story.append(HRFlowable(width="100%", thickness=1, color=ACCENT, spaceAfter=8))
        for key, label in [
            ("agents_to_improve", "Agents needing improvement"),
            ("agents_to_consider_adding", "Consider adding"),
            ("agents_to_consider_removing", "Consider removing"),
        ]:
            val = struct.get(key, [])
            if val:
                story.append(Paragraph(f"{label}: {_safe(', '.join(val))}", styles["body_bold"]))
        reasoning = struct.get("reasoning", "")
        if reasoning:
            story.append(Paragraph(_safe(_clean_markdown(reasoning)), styles["body"]))
        story.append(Spacer(1, 8))

    # ── Diligence Requests ───────────────────────────────────────────────────
    _build_diligence(responses, story, styles)

    # ── Build ────────────────────────────────────────────────────────────────
    doc.build(story, onFirstPage=_header_footer, onLaterPages=_header_footer)
    return filepath


# ── Public entry point ────────────────────────────────────────────────────────

def write_memo(
    question: str,
    company: str,
    sector: str,
    stage: str,
    round_num: int,
    responses: list[dict],
    grades: dict,
    output_dir: str = "output",
    timestamp: str = None,
) -> str:
    """
    Write a structured Markdown memo AND a formatted PDF from a debate round.
    Returns the file path of the generated Markdown memo.
    """
    os.makedirs(output_dir, exist_ok=True)
    if not timestamp:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")

    filename = f"harkness_memo_{company.replace(' ', '_')}_{timestamp}_R{round_num}.md"
    filepath = os.path.join(output_dir, filename)

    # Build response lookup
    response_map = {r["name"]: r for r in responses}

    # Extract meta-grader data
    consensus  = grades.get("consensus_recommendation", {})
    memo_score = grades.get("memo_quality_score", "?")
    groupthink = grades.get("groupthink_alert", {})
    gaps       = grades.get("critical_gaps", [])
    agent_grades = {ag["agent"]: ag for ag in grades.get("agent_grades", [])}
    strongest  = grades.get("strongest_response", {})
    weakest    = grades.get("weakest_response", {})

    lines = []

    # ── Markdown header ──────────────────────────────────────────────────────
    lines.append(f"# Harkness Investment Memo")
    lines.append(f"\n**{company}**")
    lines.append(f"**Sector**: {sector}")
    lines.append(f"**Stage**: {stage}")
    lines.append(f"**Date**: {timestamp}")
    lines.append(f"**Memo Quality**: {memo_score}/10")
    lines.append("")
    lines.append("---")
    lines.append("\n## Executive Summary\n")
    lines.append(f"**Recommendation**: {consensus.get('direction', 'N/A')} "
                 f"(Confidence: {consensus.get('confidence', '?')}/10)\n")
    lines.append(consensus.get("summary", "No summary available."))
    lines.append("")

    if groupthink.get("detected"):
        lines.append(f"> **Groupthink Warning**: {groupthink.get('details', '')}\n")

    if gaps:
        lines.append("**Critical Gaps Identified**:\n")
        for gap in gaps:
            lines.append(f"- {gap}")
        lines.append("")

    lines.append(f"**Strongest Analysis**: {strongest.get('agent', '?')} — "
                 f"{strongest.get('reason', '')}\n")
    lines.append(f"**Weakest Analysis**: {weakest.get('agent', '?')} — "
                 f"{weakest.get('reason', '')}\n")

    # ── Analysis sections ────────────────────────────────────────────────────
    for section_name, agents in SECTION_MAP.items():
        if section_name == "Executive Summary":
            continue
        section_responses = [response_map[a] for a in agents if a in response_map]
        if not section_responses:
            continue

        lines.append("---")
        lines.append(f"\n## {section_name}\n")

        for r in section_responses:
            ag = agent_grades.get(r["name"], {})
            overall     = ag.get("overall", "?")
            specificity = ag.get("deal_specificity", {}).get("score", "?")
            lines.append(f"### {r['name']} ({r.get('role', '')})")
            lines.append(f"*Score: {overall}/10 | Deal Specificity: {specificity}/10*\n")
            lines.append(r["response"])
            lines.append("")
            fb = ag.get("feedback", "")
            if fb:
                lines.append(f"> **Meta-Grader Feedback**: {fb}\n")

    # ── Scorecard ────────────────────────────────────────────────────────────
    lines.append("---")
    lines.append("\n## Agent Scorecard\n")
    lines.append("| Agent | Overall | Clarity | Sourcing | Depth | Role Fit | Deal Specificity |")
    lines.append("|-------|---------|---------|----------|-------|----------|-----------------|")
    for r in responses:
        ag = agent_grades.get(r["name"], {})
        lines.append(
            f"| {r['name']} "
            f"| {ag.get('overall', '?')}/10 "
            f"| {ag.get('clarity', {}).get('score', '?')}/10 "
            f"| {ag.get('sourcing', {}).get('score', '?')}/10 "
            f"| {ag.get('analytical_depth', {}).get('score', '?')}/10 "
            f"| {ag.get('role_alignment', {}).get('score', '?')}/10 "
            f"| {ag.get('deal_specificity', {}).get('score', '?')}/10 |"
        )
    lines.append("")

    # ── Diligence requests ───────────────────────────────────────────────────
    lines.append("---")
    lines.append("\n## Outstanding Diligence Request List\n")
    lines.append("*Consolidated from all agent analyses.*\n")
    import re as _re
    request_num = 1
    found = False
    for r in responses:
        dr_match = _re.search(
            r'\*\*Outstanding Diligence Requests?\*\*:?\s*\n(.*?)(?=\n\*\*|\n---|\n##|\Z)',
            r.get("response", ""), _re.DOTALL)
        if dr_match:
            items = []
            for line in dr_match.group(1).strip().split('\n'):
                line = line.strip()
                if line and (line.startswith('-') or line.startswith('*') or
                             (line and line[0].isdigit())):
                    clean = _re.sub(r'^[-*\d.)\s]+', '', line).strip()
                    if clean:
                        items.append(clean)
            if items:
                found = True
                lines.append(f"### {r['name']} ({r.get('role', '')})\n")
                for item in items:
                    lines.append(f"{request_num}. {item}")
                    request_num += 1
                lines.append("")
    if not found:
        lines.append("*No specific diligence requests were generated this round.*\n")

    # ── Structural recommendations ───────────────────────────────────────────
    struct = grades.get("structural_recommendations", {})
    if struct:
        lines.append("---")
        lines.append("\n## Structural Recommendations\n")
        for val, label in [
            (struct.get("agents_to_improve", []), "Agents needing improvement"),
            (struct.get("agents_to_consider_adding", []), "Consider adding"),
            (struct.get("agents_to_consider_removing", []), "Consider removing"),
        ]:
            if val:
                lines.append(f"**{label}**: {', '.join(val)}")
        if struct.get("reasoning"):
            lines.append(f"\n{struct['reasoning']}")
        lines.append("")

    lines.append("---")
    lines.append(f"\n*Generated by Harkness v2 — {timestamp}*\n")

    # Write Markdown
    with open(filepath, "w") as f:
        f.write("\n".join(lines))

    # ── Generate PDF ─────────────────────────────────────────────────────────
    try:
        pdf_path = write_pdf(
            question=question,
            company=company,
            sector=sector,
            stage=stage,
            round_num=round_num,
            responses=responses,
            grades=grades,
            output_dir=output_dir,
            timestamp=timestamp,
        )
        print(f"PDF saved to  {pdf_path}")
    except Exception as e:
        print(f"[PDF generation failed: {e}]")

    return filepath
