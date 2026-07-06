# utils/longform_writer.py — Harkness v2.3
# Fourth output: the LONG-FORM DILIGENCE MEMO (Word .docx).
#
# A textbook-depth reference document. A few-page TL;DR (recommendation, core
# takeaways, flags, investment considerations, analyst takes) followed by deep
# sections condensed from the data room, and an appendix of exhibits (images)
# pulled from the source documents.
#
# Content is synthesized in meta_grader.synthesize_longform(); this module renders
# it to a clean, professional Word document with python-docx.

import os
import re
import hashlib

from docx import Document
from docx.shared import Pt, Inches, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement

# Palette (matches the PDF memo family)
NAVY   = RGBColor(0x0F, 0x24, 0x40)
ACCENT = RGBColor(0x1D, 0x4E, 0xD8)
INK    = RGBColor(0x11, 0x18, 0x27)
BODY   = RGBColor(0x1F, 0x29, 0x37)
GREY   = RGBColor(0x6B, 0x72, 0x80)
WHITE  = RGBColor(0xFF, 0xFF, 0xFF)
NAVY_HEX  = "0F2440"
GREEN_HEX = "F0FDF4"
RED_HEX   = "FEF2F2"
AMBER_HEX = "FFFBEB"
PANEL_HEX = "F8FAFC"
CONTENT_IN = 6.5  # 8.5" letter minus 1" margins each side


# ── Text cleaning ──────────────────────────────────────────────────────────────

def _clean_block(text):
    text = str(text or "")
    text = re.sub(r'^#{1,6}\s+', '', text, flags=re.MULTILINE)
    text = text.replace('`', '')
    text = re.sub(r'__(.+?)__', r'\1', text)
    text = re.sub(r'(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)', r'\1', text)  # single * emphasis
    text = text.replace('\u2014', ' ').replace(' — ', ', ').replace('—', ' ')
    return text.strip()


def _clean_inline(text):
    return _clean_block(text)


def _runs(paragraph, text, color=BODY, size=None, bold_all=False):
    """Add runs to a paragraph, honoring **bold** spans."""
    text = _clean_inline(text)
    for part in re.split(r'(\*\*.+?\*\*)', text):
        if not part:
            continue
        if part.startswith('**') and part.endswith('**'):
            r = paragraph.add_run(part[2:-2]); r.bold = True
        else:
            r = paragraph.add_run(part); r.bold = bold_all
        r.font.color.rgb = color
        if size:
            r.font.size = Pt(size)


def _add_rich(doc, text):
    """Render a prose field: paragraphs plus '- ' bullets, with inline bold."""
    text = _clean_block(text)
    if not text:
        doc.add_paragraph("Not addressed in the materials reviewed.")
        return
    buf = []
    def flush():
        if buf:
            p = doc.add_paragraph()
            _runs(p, ' '.join(buf))
            buf.clear()
    for raw in text.split('\n'):
        ln = raw.rstrip()
        if not ln.strip():
            flush(); continue
        if re.match(r'^\s*[-\u2022\u2013]\s+', ln):
            flush()
            item = re.sub(r'^\s*[-\u2022\u2013]\s+', '', ln).strip()
            p = doc.add_paragraph(style='List Bullet')
            _runs(p, item)
        else:
            buf.append(ln.strip())
    flush()


# ── Document furniture ───────────────────────────────────────────────────────

def _setup_styles(doc):
    # Repair default settings.xml zoom (percent attribute required by schema)
    try:
        st = doc.settings.element
        zoom = st.find(qn('w:zoom'))
        if zoom is not None and zoom.get(qn('w:percent')) is None:
            zoom.set(qn('w:percent'), '100')
    except Exception:
        pass

    section = doc.sections[0]
    section.page_width = Inches(8.5)
    section.page_height = Inches(11)
    for m in ("top_margin", "bottom_margin", "left_margin", "right_margin"):
        setattr(section, m, Inches(1))

    normal = doc.styles['Normal']
    normal.font.name = 'Arial'
    normal.font.size = Pt(11)
    normal.font.color.rgb = BODY
    pf = normal.paragraph_format
    pf.space_after = Pt(6)
    pf.line_spacing = 1.15

    for lvl, sz, col in [(1, 16, NAVY), (2, 12.5, NAVY), (3, 11, ACCENT)]:
        h = doc.styles[f'Heading {lvl}']
        h.font.name = 'Arial'; h.font.size = Pt(sz); h.font.bold = True
        h.font.color.rgb = col
        h.paragraph_format.space_before = Pt(14 if lvl == 1 else 8)
        h.paragraph_format.space_after = Pt(6 if lvl == 1 else 3)


def _footer(doc, company):
    footer = doc.sections[0].footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"{company}  |  Infinite Capital  |  Confidential  |  Page ")
    r.font.size = Pt(8); r.font.color.rgb = GREY
    # page number field
    fld_begin = OxmlElement('w:fldChar'); fld_begin.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve'); instr.text = 'PAGE'
    fld_end = OxmlElement('w:fldChar'); fld_end.set(qn('w:fldCharType'), 'end')
    run = p.add_run(); run.font.size = Pt(8); run.font.color.rgb = GREY
    run._r.append(fld_begin); run._r.append(instr); run._r.append(fld_end)


def _hrule(paragraph, color=NAVY_HEX, size=10):
    pPr = paragraph._p.get_or_add_pPr()
    pbdr = OxmlElement('w:pBdr')
    bottom = OxmlElement('w:bottom')
    bottom.set(qn('w:val'), 'single'); bottom.set(qn('w:sz'), str(size))
    bottom.set(qn('w:space'), '1'); bottom.set(qn('w:color'), color)
    pbdr.append(bottom); pPr.append(pbdr)


def _add_toc(doc):
    p = doc.add_paragraph()
    run = p.add_run()
    b = OxmlElement('w:fldChar'); b.set(qn('w:fldCharType'), 'begin')
    instr = OxmlElement('w:instrText'); instr.set(qn('xml:space'), 'preserve')
    instr.text = 'TOC \\o "1-2" \\h \\z \\u'
    sep = OxmlElement('w:fldChar'); sep.set(qn('w:fldCharType'), 'separate')
    t = OxmlElement('w:t'); t.text = "Right-click and select Update Field to build the table of contents."
    end = OxmlElement('w:fldChar'); end.set(qn('w:fldCharType'), 'end')
    for el in (b, instr, sep, t, end):
        run._r.append(el)


def _shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), hex_fill)
    tcPr.append(shd)


def _callout(doc, text, fill_hex, bar_color=ACCENT):
    table = doc.add_table(rows=1, cols=1)
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    cell = table.cell(0, 0)
    cell.width = Inches(CONTENT_IN)
    # left accent bar must be added BEFORE shading (schema order: tcBorders before shd)
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement('w:tcBorders')
    left = OxmlElement('w:left')
    left.set(qn('w:val'), 'single'); left.set(qn('w:sz'), '24'); left.set(qn('w:space'), '0')
    left.set(qn('w:color'), '1D4ED8')
    borders.append(left); tcPr.append(borders)
    _shade(cell, fill_hex)
    cell.paragraphs[0].text = ""
    _runs(cell.paragraphs[0], text)
    doc.add_paragraph()


def _styled_table(doc, headers, rows, widths):
    table = doc.add_table(rows=1, cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.LEFT
    table.autofit = False
    table.allow_autofit = False
    hdr = table.rows[0].cells
    for i, h in enumerate(headers):
        hdr[i].width = Inches(widths[i])
        _shade(hdr[i], NAVY_HEX)
        para = hdr[i].paragraphs[0]
        r = para.add_run(h); r.bold = True; r.font.color.rgb = WHITE; r.font.size = Pt(9)
    for row in rows:
        cells = table.add_row().cells
        for i, val in enumerate(row):
            cells[i].width = Inches(widths[i])
            if i % 2 == 0:
                _shade(cells[i], PANEL_HEX)
            para = cells[i].paragraphs[0]
            _runs(para, str(val), size=9)
    # light grid borders (must be inserted before tblLook in schema order)
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement('w:tblBorders')
    for edge in ('top', 'left', 'bottom', 'right', 'insideH', 'insideV'):
        e = OxmlElement(f'w:{edge}')
        e.set(qn('w:val'), 'single'); e.set(qn('w:sz'), '4'); e.set(qn('w:space'), '0'); e.set(qn('w:color'), 'D9DEE5')
        borders.append(e)
    ref = None
    after = {'tblBorders', 'shd', 'tblLayout', 'tblCellMar', 'tblLook', 'tblCaption', 'tblDescription'}
    for child in tblPr:
        tag = child.tag.split('}')[-1]
        if tag in after:
            ref = child
            break
    if ref is not None:
        ref.addprevious(borders)
    else:
        tblPr.append(borders)
    doc.add_paragraph()


# ── Image extraction from the data room ─────────────────────────────────────────

def extract_data_room_images(data_path, out_dir, cap=12, skip_first_page=True):
    """Pull substantial images from PDF documents in the data room. Returns a list
    of dicts: {path, source, page}. Dedupes by content hash, filters out logos and
    tiny icons by size, and (by default) skips page 1 of each document (covers)."""
    try:
        import fitz  # pymupdf
    except Exception:
        return []
    exhibits, seen = [], set()
    pdfs = []
    for root, _, files in os.walk(data_path):
        for f in files:
            if f.lower().endswith(".pdf") and not f.startswith("."):
                pdfs.append(os.path.join(root, f))
    os.makedirs(out_dir, exist_ok=True)
    idx = 0
    for pdf in sorted(pdfs):
        try:
            doc = fitz.open(pdf)
        except Exception:
            continue
        src = os.path.basename(pdf)
        for pno in range(len(doc)):
            if skip_first_page and pno == 0:
                continue
            for img in doc[pno].get_images(full=True):
                xref = img[0]
                try:
                    base = doc.extract_image(xref)
                except Exception:
                    continue
                w, h = base.get("width", 0), base.get("height", 0)
                if w < 240 or h < 180 or w * h < 100000:
                    continue
                data = base["image"]
                digest = hashlib.md5(data).hexdigest()
                if digest in seen:
                    continue
                seen.add(digest)
                idx += 1
                ext = base.get("ext", "png")
                path = os.path.join(out_dir, f"exhibit_{idx:02d}.{ext}")
                with open(path, "wb") as fh:
                    fh.write(data)
                exhibits.append({"path": path, "source": src, "page": pno + 1, "w": w, "h": h})
                if len(exhibits) >= cap:
                    doc.close()
                    return exhibits
        doc.close()
    return exhibits


def _add_image(doc, ex, fig_no):
    try:
        width = min(CONTENT_IN, 6.2)
        # portrait page-captures look better a bit narrower
        if ex.get("h", 0) > ex.get("w", 1) * 1.2:
            width = 4.6
        doc.add_picture(ex["path"], width=Inches(width))
        doc.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap = doc.add_paragraph()
        cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = cap.add_run(f"Exhibit {fig_no}. {ex['source']}, page {ex['page']}.")
        r.italic = True; r.font.size = Pt(8); r.font.color.rgb = GREY
    except Exception as e:
        print(f"    [exhibit skipped: {e}]")


# ── Main builder ─────────────────────────────────────────────────────────────

SECTION_ORDER = [
    ("Company Overview", "company_overview"),
    ("Industry & Market", "industry_and_market"),
    ("Niche & Positioning", "niche_and_positioning"),
    ("The Science", "the_science"),
    ("Technology & Product", "technology_and_product"),
    ("IP & Defensibility", "ip_and_defensibility"),
    ("Competition", "competition"),
    ("Business Model & Unit Economics", "business_model_and_unit_economics"),
    ("Capex & Capital Intensity", "capex_and_capital_intensity"),
    ("Scalability", "scalability"),
    ("Financials", "financials"),
    ("Team", "team"),
    ("Regulatory Environment", "regulatory_environment"),
    ("Valuation & Deal Terms", "valuation_and_deal_terms"),
    ("Scenario Analysis & Returns", "scenario_and_returns"),
    ("Adjacent Opportunities", "adjacent_opportunities"),
]


def write_longform_memo(company, sector, stage, round_num, timestamp,
                        longform, data_path, output_dir, state=None):
    """Render the long-form diligence memo to .docx. Returns the file path."""
    os.makedirs(output_dir, exist_ok=True)
    doc = Document()
    _setup_styles(doc)
    _footer(doc, company)

    # ── Title block ──────────────────────────────────────────────────────────
    title = doc.add_paragraph()
    r = title.add_run(company); r.bold = True; r.font.size = Pt(28); r.font.color.rgb = INK
    sub = doc.add_paragraph()
    r = sub.add_run("Long-Form Diligence Memo"); r.bold = True; r.font.size = Pt(13); r.font.color.rgb = ACCENT
    meta = doc.add_paragraph()
    r = meta.add_run(f"{sector}   |   {stage}   |   Round {round_num}   |   {timestamp}")
    r.font.size = Pt(10); r.font.color.rgb = GREY
    one = longform.get("company_one_liner", "")
    if one:
        ol = doc.add_paragraph()
        rr = ol.add_run(_clean_inline(one)); rr.italic = True; rr.font.size = Pt(11); rr.font.color.rgb = BODY
    _hrule(doc.add_paragraph())

    # ── Contents ───────────────────────────────────────────────────────────────
    doc.add_heading("Contents", level=2)
    _add_toc(doc)
    doc.add_page_break()

    # ── TL;DR ────────────────────────────────────────────────────────────────
    tldr = longform.get("tldr", {}) or {}
    doc.add_heading("TL;DR", level=1)

    if tldr.get("what_it_is"):
        _add_rich(doc, tldr["what_it_is"])

    if tldr.get("recommendation"):
        rec_txt = _clean_inline(str(tldr["recommendation"]))
        up = rec_txt.upper()
        fill = GREEN_HEX if any(k in up for k in ("INVEST", "LEAD", "SPV", "DIRECT", "TRACKING")) and "PASS" not in up[:20] else (RED_HEX if "PASS" in up[:20] else AMBER_HEX)
        doc.add_heading("Recommendation", level=2)
        _callout(doc, rec_txt, fill)

    for head, key in [("Core Takeaways", "core_takeaways"),
                      ("Key Flags", "key_flags"),
                      ("Investment Considerations", "investment_considerations")]:
        items = tldr.get(key, []) or []
        if items:
            doc.add_heading(head, level=2)
            for it in items:
                p = doc.add_paragraph(style='List Bullet')
                _runs(p, str(it))

    takes = tldr.get("agent_takes", []) or []
    if takes:
        doc.add_heading("Roundtable — Analyst Takes", level=2)
        rows = [[t.get("agent", ""), t.get("take", "")] for t in takes]
        _styled_table(doc, ["Analyst", "Their sharpest conclusion"], rows, [1.7, CONTENT_IN - 1.7])

    doc.add_page_break()

    # ── Deep sections ──────────────────────────────────────────────────────────
    for head, key in SECTION_ORDER:
        if key not in longform:
            continue
        doc.add_heading(head, level=1)
        _add_rich(doc, longform.get(key, ""))

    # Risks & mitigants table
    risks = longform.get("risks_and_mitigants", []) or []
    if risks:
        doc.add_heading("Risks & Mitigants", level=1)
        rows = [[r.get("risk", ""), r.get("severity", ""), r.get("mitigant", ""), r.get("our_view", "")]
                for r in risks]
        _styled_table(doc, ["Risk", "Severity", "Mitigant", "Our view"],
                      rows, [1.9, 0.8, 1.9, 1.9])

    # Open questions
    oq = longform.get("open_questions", []) or []
    if oq:
        doc.add_heading("Open Diligence Questions", level=1)
        for q in oq:
            p = doc.add_paragraph(style='List Bullet')
            _runs(p, str(q))

    # ── Exhibits from the data room ──────────────────────────────────────────
    ex_dir = os.path.join(output_dir, "exhibits")
    exhibits = extract_data_room_images(data_path, ex_dir) if data_path else []
    if exhibits:
        doc.add_page_break()
        doc.add_heading("Exhibits from the Data Room", level=1)
        intro = doc.add_paragraph()
        _runs(intro, "Figures, photographs, and tables pulled directly from the source documents, "
                     "for reference alongside the analysis above.")
        for i, ex in enumerate(exhibits, start=1):
            _add_image(doc, ex, i)

    filename = f"LongForm_Diligence_{company.replace(' ', '_')}_{timestamp}_R{round_num}.docx"
    path = os.path.join(output_dir, filename)
    doc.save(path)
    return path
