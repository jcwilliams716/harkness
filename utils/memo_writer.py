# utils/memo_writer.py — Harkness v2.3
# Produces three output documents per run:
#   1. IC Memo (GP-ready, single voice, 7 sections)
#   2. DD Summary Appendix (organized by diligence area)
#   3. Diligence Question Bank (agent mandatory + standard DD gaps)
#
# v2.3 design pass:
#   - All multi-column layouts constrained to the printable text column. No more
#     10-inch rows overflowing a 7-inch page.
#   - No hard truncation. Text wraps and paginates instead of being chopped.
#   - Real conviction scorecard with score bars (was placeholder dashes).
#   - Restrained single-accent palette on white. No rainbow section headers.
#   - Robust value rendering: strings, bullet lists, and dict rows all handled.

import os
import re
from datetime import datetime

from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, PageBreak, KeepTogether,
)
from reportlab.platypus.flowables import Flowable

W, H = letter
LM = RM = 0.7 * inch
TM = 0.7 * inch
BM = 0.6 * inch
CONTENT_W = W - LM - RM          # 7.1"
GUTTER = 0.25 * inch

# ── Palette (restrained, white-paper institutional) ───────────────────────────
INK     = colors.HexColor("#111827")   # near-black, headings
BODYINK = colors.HexColor("#1F2937")   # body text
NAVY    = colors.HexColor("#0F2440")   # primary accent / table headers
ACCENT  = colors.HexColor("#1D4ED8")   # blue, used sparingly (bars, labels)
GREY    = colors.HexColor("#6B7280")   # labels, subtitles
FAINT   = colors.HexColor("#9CA3AF")
HAIR    = colors.HexColor("#E5E7EB")   # rules, grid lines
PANEL   = colors.HexColor("#F8FAFC")   # light panel fill
PANEL2  = colors.HexColor("#F1F5F9")
GREEN   = colors.HexColor("#15803D")
RED     = colors.HexColor("#B91C1C")
AMBER   = colors.HexColor("#B45309")
GREEN_BG = colors.HexColor("#F0FDF4")
RED_BG   = colors.HexColor("#FEF2F2")
AMBER_BG = colors.HexColor("#FFFBEB")
WHITE   = colors.white


# ── Text helpers ───────────────────────────────────────────────────────────────

def _s(text):
    if text is None:
        return ""
    return (str(text)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;"))


def _clean(text):
    """Strip markdown artifacts, kill em dashes (house style), normalize space."""
    text = str(text or "")
    text = re.sub(r'\*\*(.+?)\*\*', r'\1', text)
    text = re.sub(r'\*(.+?)\*',     r'\1', text)
    text = re.sub(r'__(.+?)__',     r'\1', text)
    text = re.sub(r'_(.+?)_',       r'\1', text)
    text = re.sub(r'^#{1,6}\s+',    '',    text, flags=re.MULTILINE)
    text = text.replace('`', '')
    text = text.replace('\u2014', ' ').replace(' — ', ', ').replace('—', ' ')
    text = re.sub(r'[ \t]{2,}', ' ', text)
    return text.strip()


def _styles():
    def s(name, **kw):
        return ParagraphStyle(name, **kw)
    return {
        "company":  s("company",  fontName="Helvetica-Bold", fontSize=24, leading=27, textColor=INK, spaceAfter=2),
        "sub":      s("sub",      fontName="Helvetica",      fontSize=9.5, leading=13, textColor=GREY),
        "label":    s("label",    fontName="Helvetica-Bold", fontSize=6.5, leading=9, textColor=GREY, spaceAfter=1),
        "rec_big":  s("rec_big",  fontName="Helvetica-Bold", fontSize=17, leading=20, textColor=INK),
        "rec_conf": s("rec_conf", fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=INK),
        "rec_line": s("rec_line", fontName="Helvetica-Oblique", fontSize=9.5, leading=13.5, textColor=BODYINK),
        "section":  s("section",  fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=INK, spaceBefore=2, spaceAfter=2),
        "h3":       s("h3",       fontName="Helvetica-Bold", fontSize=9.5, leading=12.5, textColor=NAVY, spaceBefore=8, spaceAfter=2),
        "body":     s("body",     fontName="Helvetica", fontSize=9.5, leading=14, textColor=BODYINK, spaceAfter=6, alignment=TA_LEFT),
        "body_sm":  s("body_sm",  fontName="Helvetica", fontSize=8.5, leading=12, textColor=BODYINK, spaceAfter=2),
        "bullet":   s("bullet",   fontName="Helvetica", fontSize=9.5, leading=13.5, textColor=BODYINK, leftIndent=11, firstLineIndent=-9, spaceAfter=3),
        "bullet_sm":s("bullet_sm",fontName="Helvetica", fontSize=8.5, leading=12, textColor=BODYINK, leftIndent=10, firstLineIndent=-8, spaceAfter=2),
        "kv_k":     s("kv_k",     fontName="Helvetica-Bold", fontSize=8.5, leading=12, textColor=GREY),
        "kv_v":     s("kv_v",     fontName="Helvetica", fontSize=8.5, leading=12, textColor=INK),
        "th":       s("th",       fontName="Helvetica-Bold", fontSize=8, leading=10, textColor=WHITE),
        "td":       s("td",       fontName="Helvetica", fontSize=8.5, leading=11.5, textColor=BODYINK),
        "td_b":     s("td_b",     fontName="Helvetica-Bold", fontSize=8.5, leading=11.5, textColor=INK),
        "callout":  s("callout",  fontName="Helvetica-Oblique", fontSize=8.5, leading=12, textColor=AMBER),
        "footer":   s("footer",   fontName="Helvetica", fontSize=7, textColor=FAINT, alignment=TA_CENTER),
        "q_text":   s("q_text",   fontName="Helvetica", fontSize=9, leading=12.5, textColor=INK, spaceAfter=1),
        "q_why":    s("q_why",    fontName="Helvetica-Oblique", fontSize=8, leading=11, textColor=GREY, spaceAfter=4),
        "chip":     s("chip",     fontName="Helvetica-Bold", fontSize=7, leading=9, textColor=WHITE, alignment=TA_CENTER),
    }


def sp(n=6):
    return Spacer(1, n)


def rule(color=HAIR, thickness=0.6, before=3, after=6):
    return HRFlowable(width="100%", thickness=thickness, color=color,
                      spaceBefore=before, spaceAfter=after)


def section_hdr(text, ST):
    return [sp(2), Paragraph(_s(text), ST["section"]), rule(NAVY, 1.2, 2, 8)]


def _rec_palette(direction):
    d = str(direction).upper()
    if "PASS" in d:
        return RED, RED_BG
    if any(x in d for x in ["INVEST", "LEAD", "SPV", "DIRECT", "TRACKING"]):
        return GREEN, GREEN_BG
    return AMBER, AMBER_BG


# ── Robust value rendering ─────────────────────────────────────────────────────

def _value_flowables(val, ST, style="body", bullet_style="bullet"):
    """Render a memo field that may be a string, a list, or a list of dicts."""
    out = []
    if val is None or val == "":
        return [Paragraph("Not addressed in the materials reviewed.", ST[style])]
    if isinstance(val, dict):
        for k, v in val.items():
            out.append(Paragraph(f"<b>{_s(_clean(str(k)))}:</b> {_s(_clean(str(v)))}", ST[bullet_style]))
        return out
    if isinstance(val, list):
        for item in val:
            if isinstance(item, dict):
                # Render a dict item as "label: rest"
                label = item.get("label") or item.get("name") or item.get("scenario") or ""
                rest = "; ".join(f"{k}: {v}" for k, v in item.items()
                                 if k not in ("label", "name", "scenario"))
                txt = f"<b>{_s(_clean(str(label)))}</b> {_s(_clean(rest))}" if label else _s(_clean(rest))
                out.append(Paragraph(f"\u2013  {txt}", ST[bullet_style]))
            else:
                out.append(Paragraph(f"\u2013  {_s(_clean(str(item)))}", ST[bullet_style]))
        return out or [Paragraph("Not addressed in the materials reviewed.", ST[style])]
    # string — split paragraphs on blank lines, bullets on leading dashes
    text = _clean(str(val))
    for chunk in re.split(r'\n\s*\n', text):
        chunk = chunk.strip()
        if not chunk:
            continue
        if re.match(r'^[-\u2022\u2013]\s', chunk):
            for line in chunk.split('\n'):
                line = re.sub(r'^[-\u2022\u2013]\s*', '', line.strip())
                if line:
                    out.append(Paragraph(f"\u2013  {_s(line)}", ST[bullet_style]))
        else:
            out.append(Paragraph(_s(chunk.replace('\n', ' ')), ST[style]))
    return out or [Paragraph("Not addressed in the materials reviewed.", ST[style])]


def _subhead_block(label, val, ST):
    out = [Paragraph(_s(label), ST["h3"])]
    out += _value_flowables(val, ST)
    return out


# ── Score bar flowable ─────────────────────────────────────────────────────────

class ScoreBar(Flowable):
    """Five-segment bar; fills `score` of `maxv`."""
    def __init__(self, score, maxv=5, width=1.15*inch, height=8, color=ACCENT):
        super().__init__()
        try:
            self.score = max(0, min(int(round(float(score))), maxv))
        except (ValueError, TypeError):
            self.score = 0
        self.maxv = maxv
        self.width = width
        self.height = height
        self.color = color

    def wrap(self, *args):
        return (self.width, self.height)

    def draw(self):
        c = self.canv
        gap = 2
        seg = (self.width - gap * (self.maxv - 1)) / self.maxv
        for i in range(self.maxv):
            x = i * (seg + gap)
            if i < self.score:
                c.setFillColor(self.color)
            else:
                c.setFillColor(HAIR)
            c.roundRect(x, 0, seg, self.height, 1.2, stroke=0, fill=1)


def _chip(text, bg, ST):
    t = Table([[Paragraph(_s(str(text).upper()), ST["chip"])]], colWidths=[0.85*inch])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0,0),(-1,-1), bg),
        ("TOPPADDING", (0,0),(-1,-1), 2),
        ("BOTTOMPADDING",(0,0),(-1,-1), 2),
        ("LEFTPADDING",(0,0),(-1,-1), 2), ("RIGHTPADDING",(0,0),(-1,-1), 2),
    ]))
    return t


def _two_col(left, right, lw, rw, gutter=GUTTER, valign="TOP"):
    """Place two flowable-lists side by side, widths guaranteed to fit."""
    t = Table([[left, "", right]], colWidths=[lw, gutter, rw])
    t.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1), valign),
        ("LEFTPADDING",(0,0),(-1,-1),0), ("RIGHTPADDING",(0,0),(-1,-1),0),
        ("TOPPADDING",(0,0),(-1,-1),0), ("BOTTOMPADDING",(0,0),(-1,-1),0),
    ]))
    return t


def _table_style(header=True, zebra=True, grid=True):
    cmds = [
        ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),4), ("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("LEFTPADDING",(0,0),(-1,-1),6), ("RIGHTPADDING",(0,0),(-1,-1),6),
    ]
    if header:
        cmds += [("BACKGROUND",(0,0),(-1,0), NAVY), ("TOPPADDING",(0,0),(-1,0),5),
                 ("BOTTOMPADDING",(0,0),(-1,0),5)]
    if zebra:
        cmds += [("ROWBACKGROUNDS",(0,1),(-1,-1),[WHITE, PANEL])]
    if grid:
        cmds += [("LINEBELOW",(0,0),(-1,-1),0.4,HAIR), ("BOX",(0,0),(-1,-1),0.5,HAIR)]
    return TableStyle(cmds)


# ── Page furniture ──────────────────────────────────────────────────────────────

def _make_header_footer(doc_title, round_num):
    def _cb(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(HAIR); canvas.setLineWidth(0.5)
        canvas.line(LM, H-0.45*inch, W-RM, H-0.45*inch)
        canvas.setFont("Helvetica-Bold", 7); canvas.setFillColor(ACCENT)
        canvas.drawString(LM, H-0.38*inch, "HARKNESS")
        hw = canvas.stringWidth("HARKNESS", "Helvetica-Bold", 7)
        canvas.setFont("Helvetica", 7); canvas.setFillColor(FAINT)
        canvas.drawString(LM + hw + 8, H-0.38*inch, _s(str(doc_title).replace("—", "·")))
        canvas.drawRightString(W-RM, H-0.38*inch, "Round %s  |  Infinite Capital  |  Confidential" % round_num)
        canvas.setStrokeColor(HAIR); canvas.setLineWidth(0.5)
        canvas.line(LM, 0.45*inch, W-RM, 0.45*inch)
        canvas.setFont("Helvetica", 7); canvas.setFillColor(FAINT)
        canvas.drawCentredString(W/2, 0.3*inch, f"Page {doc.page}")
        canvas.restoreState()
    return _cb


def _doc(path, title, round_num):
    return SimpleDocTemplate(path, pagesize=letter,
        leftMargin=LM, rightMargin=RM, topMargin=TM, bottomMargin=BM,
        title=title), _make_header_footer(title, round_num)


# ═══════════════════════════════════════════════════════════════════════════════
# DOCUMENT 1 — IC MEMO
# ═══════════════════════════════════════════════════════════════════════════════

def _build_ic_memo(company, sector, stage, round_num, timestamp, memo, state, delta, output_dir):
    filename = f"IC_Memo_{company.replace(' ','_')}_{timestamp}_R{round_num}.pdf"
    path = os.path.join(output_dir, filename)
    doc, cb = _doc(path, f"{company} — IC Memo", round_num)
    ST = _styles()
    story = []

    rec    = memo.get("recommendation", {})
    score  = memo.get("conviction_scorecard", [])
    thesis = memo.get("investment_thesis", {})
    team   = memo.get("team", {})
    market = memo.get("market_and_competition", {})
    fin    = memo.get("financial_analysis", {})
    risks  = memo.get("risks_and_mitigants", [])
    terms  = memo.get("deal_terms", {})
    scen   = memo.get("scenario_analysis", {})
    gt     = memo.get("groupthink_alert", {})
    bulls  = memo.get("bull_case", [])
    bears  = memo.get("bear_case", [])
    grades = memo.get("agent_grades", [])

    # ── Title ────────────────────────────────────────────────────────────────
    story.append(Paragraph(_s(company), ST["company"]))
    story.append(Paragraph(
        f"{_s(sector)}   ·   {_s(stage)}   ·   {_s(timestamp)}   ·   Round {round_num}", ST["sub"]))
    story.append(rule(NAVY, 1.4, 5, 9))

    # Delta banner (round 2+)
    if delta and delta.get("conviction_changed"):
        bt = (f"CONVICTION SHIFT: {delta.get('prev_recommendation','?')} "
              f"({delta.get('prev_confidence','?')}/10) to {delta.get('curr_recommendation','?')} "
              f"({delta.get('curr_confidence','?')}/10)   |   {delta.get('questions_resolved',0)} resolved   |   "
              f"{delta.get('questions_still_open',0)} open   |   {len(delta.get('new_docs',[]))} new docs")
        b = Table([[Paragraph(_s(bt), ST["body_sm"])]], colWidths=[CONTENT_W])
        b.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),AMBER_BG),("BOX",(0,0),(-1,-1),0.6,AMBER),
            ("LEFTPADDING",(0,0),(-1,-1),8),("TOPPADDING",(0,0),(-1,-1),5),("BOTTOMPADDING",(0,0),(-1,-1),5)]))
        story.append(b); story.append(sp(8))

    # ── Recommendation banner ─────────────────────────────────────────────────
    direction = _clean(rec.get("direction", "N/A"))
    conf = rec.get("confidence", "?")
    rc, rbg = _rec_palette(direction)
    banner_inner = [
        [Paragraph(_s(direction), ST["rec_big"]),
         Paragraph(f"Conviction<br/><font size=15>{_s(str(conf))}/10</font>", ST["rec_conf"])],
        [Paragraph(_s(_clean(rec.get("one_line",""))), ST["rec_line"]), ""],
    ]
    banner = Table(banner_inner, colWidths=[CONTENT_W-1.3*inch, 1.3*inch])
    banner.setStyle(TableStyle([
        ("BACKGROUND",(0,0),(-1,-1), rbg),
        ("LINEBEFORE",(0,0),(0,-1), 3, rc),
        ("SPAN",(0,1),(1,1)),
        ("VALIGN",(0,0),(-1,0),"MIDDLE"),
        ("ALIGN",(1,0),(1,0),"RIGHT"),
        ("TEXTCOLOR",(1,0),(1,0), rc),
        ("LEFTPADDING",(0,0),(-1,-1),12),("RIGHTPADDING",(0,0),(-1,-1),12),
        ("TOPPADDING",(0,0),(-1,0),10),("BOTTOMPADDING",(0,0),(-1,0),2),
        ("TOPPADDING",(0,1),(-1,1),2),("BOTTOMPADDING",(0,1),(-1,1),10),
    ]))
    story.append(banner)
    story.append(sp(10))

    # ── Snapshot (left) + Scorecard (right) ───────────────────────────────────
    snap_pairs = [
        ("Position Size", rec.get("position_size","TBD")),
        ("Valuation",     terms.get("valuation","Not disclosed")),
        ("Instrument",    terms.get("instrument","TBD")),
        ("Ownership",     terms.get("ownership","TBD")),
        ("Memo Quality",  f"{memo.get('memo_quality_score','?')}/10"),
    ]
    snap_rows = [[Paragraph("DEAL SNAPSHOT", ST["label"]), ""]]
    for k, v in snap_pairs:
        snap_rows.append([Paragraph(_s(k), ST["kv_k"]),
                          Paragraph(_s(_clean(str(v))), ST["kv_v"])])
    LW = 3.25*inch
    snap = Table(snap_rows, colWidths=[1.15*inch, LW-1.15*inch])
    snap.setStyle(TableStyle([
        ("SPAN",(0,0),(1,0)),
        ("BACKGROUND",(0,0),(-1,-1), PANEL),
        ("BOX",(0,0),(-1,-1),0.5,HAIR),
        ("LINEBELOW",(0,0),(-1,0),0.5,HAIR),
        ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),6),
    ]))

    RW = CONTENT_W - LW - GUTTER
    sc_rows = [[Paragraph("CONVICTION SCORECARD", ST["label"]), "", ""]]
    if score:
        for d in score:
            sc_rows.append([
                Paragraph(_s(_clean(str(d.get("driver","")))), ST["td_b"]),
                ScoreBar(d.get("score",0), width=0.95*inch, height=8),
                Paragraph(f"{_s(str(d.get('score','?')))}/5", ST["td"]),
            ])
    else:
        sc_rows.append([Paragraph("Scorecard not generated.", ST["td"]), "", ""])
    scard = Table(sc_rows, colWidths=[RW-1.45*inch, 1.0*inch, 0.45*inch])
    scard.setStyle(TableStyle([
        ("SPAN",(0,0),(2,0)),
        ("BACKGROUND",(0,0),(-1,-1), PANEL),
        ("BOX",(0,0),(-1,-1),0.5,HAIR),
        ("LINEBELOW",(0,0),(-1,0),0.5,HAIR),
        ("VALIGN",(0,1),(-1,-1),"MIDDLE"),("VALIGN",(0,0),(-1,0),"TOP"),
        ("TOPPADDING",(0,0),(-1,-1),4),("BOTTOMPADDING",(0,0),(-1,-1),4),
        ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),6),
    ]))
    story.append(_two_col(snap, scard, LW, RW))
    story.append(sp(10))

    # ── Bull / Bear ────────────────────────────────────────────────────────────
    if not bulls:
        bulls = [str(thesis.get("path_to_10x",""))] if thesis.get("path_to_10x") else []
    if not bears:
        bears = [str(r.get("risk","")) for r in risks[:3]]
    half = (CONTENT_W - GUTTER) / 2
    bull_cell = [Paragraph("BULL CASE", ST["label"])] + \
        [Paragraph(f"\u2013  {_s(_clean(str(x)))}", ST["bullet_sm"]) for x in bulls[:4] if str(x).strip()]
    bear_cell = [Paragraph("BEAR CASE", ST["label"])] + \
        [Paragraph(f"\u2013  {_s(_clean(str(x)))}", ST["bullet_sm"]) for x in bears[:4] if str(x).strip()]
    bb = Table([[bull_cell, "", bear_cell]], colWidths=[half, GUTTER, half])
    bb.setStyle(TableStyle([
        ("VALIGN",(0,0),(-1,-1),"TOP"),
        ("BACKGROUND",(0,0),(0,0), GREEN_BG),
        ("BACKGROUND",(2,0),(2,0), RED_BG),
        ("BOX",(0,0),(0,0),0.5,HAIR),("BOX",(2,0),(2,0),0.5,HAIR),
        ("LEFTPADDING",(0,0),(0,0),8),("RIGHTPADDING",(0,0),(0,0),8),
        ("LEFTPADDING",(2,0),(2,0),8),("RIGHTPADDING",(2,0),(2,0),8),
        ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7),
        ("LEFTPADDING",(1,0),(1,0),0),("RIGHTPADDING",(1,0),(1,0),0),
    ]))
    story.append(bb)
    story.append(sp(10))

    # ── Scenario analysis ───────────────────────────────────────────────────────
    scenarios = scen.get("scenarios", [])
    story.append(Paragraph("SCENARIO ANALYSIS", ST["label"]))
    story.append(sp(2))
    sc_hdr = ["Scenario","What happens","Prob.","Exit value","Return","Yrs"]
    rows = [[Paragraph(_s(h), ST["th"]) for h in sc_hdr]]
    for sc in scenarios:
        rows.append([
            Paragraph(_s(_clean(str(sc.get("label","")))), ST["td_b"]),
            Paragraph(_s(_clean(str(sc.get("description","")))), ST["td"]),
            Paragraph(_s(str(sc.get("probability",""))), ST["td"]),
            Paragraph(_s(str(sc.get("exit_value",""))), ST["td"]),
            Paragraph(_s(str(sc.get("return_to_ic",""))), ST["td"]),
            Paragraph(_s(str(sc.get("years",""))), ST["td"]),
        ])
    if scenarios:
        rows.append([
            Paragraph("Weighted", ST["td_b"]), Paragraph("Probability-weighted outcome", ST["td"]),
            Paragraph("100%", ST["td_b"]),
            Paragraph(f"{_s(str(scen.get('weighted_irr','')).replace('IRR','').strip())} IRR", ST["td"]),
            Paragraph(_s(str(scen.get("weighted_expected_return","?"))), ST["td_b"]),
            Paragraph("", ST["td"]),
        ])
    scen_t = Table(rows, colWidths=[1.05*inch, 2.85*inch, 0.6*inch, 0.95*inch, 0.7*inch, 0.4*inch])
    sstyle = _table_style()
    if scenarios:
        sstyle.add("BACKGROUND",(0,-1),(-1,-1), PANEL2)
        sstyle.add("LINEABOVE",(0,-1),(-1,-1),0.6,NAVY)
    scen_t.setStyle(sstyle)
    story.append(scen_t if scenarios else Paragraph("No scenario data available.", ST["body"]))

    # consensus + groupthink
    pos = sum(1 for ag in grades if int(ag.get("overall",0) or 0) >= 7)
    story.append(sp(8))
    story.append(Paragraph(
        f"Agent consensus: {pos}/{len(grades)} analysts scored the deal 7+/10.   |   "
        f"Memo quality {memo.get('memo_quality_score','?')}/10.".replace("—","|"),
        ST["body_sm"]))
    if gt.get("detected"):
        story.append(sp(3))
        story.append(Paragraph(f"<b>Groupthink flag:</b> {_s(_clean(str(gt.get('details',''))))}", ST["callout"]))

    # ── PAGE 2: THESIS & BUSINESS ──────────────────────────────────────────────
    story.append(PageBreak())
    story += section_hdr("Investment Thesis & Business Overview", ST)

    # Conviction read (uses the per-driver takes the dashboard couldn't fit)
    if score and any(d.get("our_take") for d in score):
        cr = [[Paragraph(_s(h), ST["th"]) for h in ("Driver","Score","Our read")]]
        for d in score:
            cr.append([Paragraph(_s(_clean(str(d.get("driver","")))), ST["td_b"]),
                       Paragraph(f"{_s(str(d.get('score','?')))}/5", ST["td"]),
                       Paragraph(_s(_clean(str(d.get("our_take","")))), ST["td"])])
        crt = Table(cr, colWidths=[1.6*inch, 0.6*inch, CONTENT_W-2.2*inch])
        crt.setStyle(_table_style())
        story.append(Paragraph("Conviction Read", ST["h3"]))
        story.append(crt); story.append(sp(6))

    story += _subhead_block("Why This Fits Infinite Capital's Mandate", thesis.get("why_this_fits_ic_mandate",""), ST)
    story += _subhead_block("What They Do", thesis.get("what_they_do",""), ST)
    story += _subhead_block("Why Now", thesis.get("why_now",""), ST)
    story += _subhead_block("The Path to a 10x", thesis.get("path_to_10x",""), ST)

    evo = memo.get("thesis_evolution","")
    if evo and str(evo).strip().lower() not in ("none",""):
        story += section_hdr("Thesis Evolution Since Last Round", ST)
        story += _value_flowables(evo, ST)

    # ── PAGE 3: TEAM ────────────────────────────────────────────────────────────
    story.append(PageBreak())
    story += section_hdr("Team Assessment", ST)
    story += _subhead_block("What We Like", team.get("what_we_like",""), ST)
    story += _subhead_block("What Concerns Us", team.get("what_concerns_us",""), ST)
    story += _subhead_block("Key Hires Needed", team.get("key_hires_needed",""), ST)
    story += _subhead_block("Our View", team.get("our_view",""), ST)

    # ── PAGE 4: MARKET & COMPETITION ────────────────────────────────────────────
    story.append(PageBreak())
    story += section_hdr("Market & Competitive Landscape", ST)
    story += _subhead_block("Market Size & Methodology", market.get("tam_sam",""), ST)
    story += _subhead_block("Demand Catalyst", market.get("why_now_market",""), ST)
    story += _subhead_block("Competitive Landscape", market.get("competitive_map",""), ST)
    story += _subhead_block("Moat Assessment", market.get("moat_assessment",""), ST)

    # ── PAGE 5: FINANCIAL ───────────────────────────────────────────────────────
    story.append(PageBreak())
    story += section_hdr("Financial Analysis", ST)
    story += _subhead_block("Financial Snapshot", fin.get("snapshot",""), ST)
    story += _subhead_block("Model Quality", fin.get("model_quality",""), ST)
    story += _subhead_block("Unit Economics", fin.get("unit_economics",""), ST)
    story += _subhead_block("Stress Tests", fin.get("stress_tests",""), ST)
    story += _subhead_block("Missing Data & Gaps", fin.get("missing_data",""), ST)

    # ── PAGE 6: RISKS & MITIGANTS ───────────────────────────────────────────────
    story.append(PageBreak())
    story += section_hdr("Risks & Mitigants", ST)
    story.append(Paragraph(
        "For each risk we state the strongest contrarian take we already weighed and our honest "
        "view of whether that rebuttal holds.", ST["body"]))
    story.append(sp(4))
    order = {"FATAL":0,"HIGH":1,"MEDIUM":2,"LOW":3}
    for i, r in enumerate(sorted(risks, key=lambda r: order.get(str(r.get("severity","")).upper(),4))):
        sev = str(r.get("severity","")).upper() or "MEDIUM"
        sev_color = {"FATAL":RED,"HIGH":AMBER}.get(sev, GREY)
        head = Table([[Paragraph(f"{i+1}.  {_s(_clean(str(r.get('risk',''))))}", ST["td_b"]),
                       _chip(sev, sev_color, ST)]],
                     colWidths=[CONTENT_W-1.0*inch-16, 0.85*inch+16])
        head.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("ALIGN",(1,0),(1,0),"RIGHT"),
            ("LEFTPADDING",(0,0),(-1,-1),0),("RIGHTPADDING",(0,0),(-1,-1),0),
            ("TOPPADDING",(0,0),(-1,-1),0),("BOTTOMPADDING",(0,0),(-1,-1),3)]))
        body = [head,
                Paragraph(f"<b>Contrarian take.</b> {_s(_clean(str(r.get('contrarian_take',''))))}", ST["body_sm"]),
                Paragraph(f"<b>Our view.</b> {_s(_clean(str(r.get('our_view',''))))}", ST["body_sm"])]
        card = Table([[body]], colWidths=[CONTENT_W])
        card.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1), PANEL if i%2==0 else WHITE),
            ("BOX",(0,0),(-1,-1),0.5,HAIR),("LEFTPADDING",(0,0),(-1,-1),9),("RIGHTPADDING",(0,0),(-1,-1),9),
            ("TOPPADDING",(0,0),(-1,-1),6),("BOTTOMPADDING",(0,0),(-1,-1),6)]))
        story.append(card); story.append(sp(5))

    # ── PAGE 7: DEAL TERMS & STRUCTURE ──────────────────────────────────────────
    story.append(PageBreak())
    story += section_hdr("Deal Terms & Structure", ST)
    for lbl, key in [("Valuation","valuation"),("Instrument","instrument"),("Ownership","ownership"),
                     ("Milestone Triggers","milestone_triggers"),("Our Ask","our_ask")]:
        story += _subhead_block(lbl, terms.get(key,""), ST)

    story += section_hdr("GP Sign-Off", ST)
    so = [[Paragraph(_s(h), ST["th"]) for h in ("Decision","Partner","Date","Signature")],
          [Paragraph("\u2610 Pass<br/>\u2610 Tracking<br/>\u2610 Direct<br/>\u2610 SPV<br/>\u2610 Lead", ST["td"]),
           Paragraph("", ST["td"]), Paragraph("", ST["td"]), Paragraph("", ST["td"])]]
    so_t = Table(so, colWidths=[1.6*inch, 1.9*inch, 1.3*inch, CONTENT_W-4.8*inch])
    so_t.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,0),NAVY),("BOX",(0,0),(-1,-1),0.5,HAIR),
        ("INNERGRID",(0,0),(-1,-1),0.4,HAIR),("TOPPADDING",(0,0),(-1,-1),6),
        ("BOTTOMPADDING",(0,0),(-1,0),6),("BOTTOMPADDING",(0,1),(-1,1),34),
        ("LEFTPADDING",(0,0),(-1,-1),8),("VALIGN",(0,0),(-1,-1),"TOP")]))
    story.append(so_t)
    story.append(sp(10)); story.append(rule())
    story.append(Paragraph(
        f"Generated by Harkness v2.3  |  {_s(timestamp)}  |  Confidential — Infinite Capital Investment Committee".replace("—","|"),
        ST["footer"]))

    doc.build(story, onFirstPage=cb, onLaterPages=cb)
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# DOCUMENT 2 — DD SUMMARY
# ═══════════════════════════════════════════════════════════════════════════════

def _build_dd_summary(company, round_num, timestamp, dd_summary, output_dir):
    filename = f"DD_Summary_{company.replace(' ','_')}_{timestamp}_R{round_num}.pdf"
    path = os.path.join(output_dir, filename)
    doc, cb = _doc(path, f"{company} — DD Summary", round_num)
    ST = _styles()
    story = []

    story.append(Paragraph(_s(company), ST["company"]))
    story.append(Paragraph(f"Due Diligence Summary   ·   Round {round_num}   ·   {_s(timestamp)}", ST["sub"]))
    story.append(rule(NAVY, 1.4, 5, 9))
    story.append(Paragraph(
        "Organized by diligence area. Each section gives key findings, red flags, and open items "
        "from the roundtable. This is the work product that backs the IC Memo.", ST["body"]))
    story.append(sp(6))

    areas = dd_summary.get("dd_areas", [])
    for area in areas:
        name = str(area.get("area","Unknown Area"))
        findings = area.get("key_findings", []) or []
        flags = area.get("red_flags", []) or []
        opens = area.get("open_items", []) or []
        sources = area.get("sources_cited", []) or []

        hdr = Table([[Paragraph(_s(name.upper()), ST["th"])]], colWidths=[CONTENT_W])
        hdr.setStyle(TableStyle([("BACKGROUND",(0,0),(-1,-1),NAVY),("TOPPADDING",(0,0),(-1,-1),6),
            ("BOTTOMPADDING",(0,0),(-1,-1),6),("LEFTPADDING",(0,0),(-1,-1),10)]))

        def col(title, items, glyph, color):
            cell = [Paragraph(_s(title), ST["label"])]
            if items:
                for it in items:
                    cs = ParagraphStyle("c", parent=ST["bullet_sm"], textColor=color, leftIndent=9, firstLineIndent=-8)
                    cell.append(Paragraph(f"{glyph}  {_s(_clean(str(it)))}", cs))
            else:
                cell.append(Paragraph("None identified.", ST["body_sm"]))
            return cell

        cw = (CONTENT_W) / 3
        body = Table([[col("KEY FINDINGS", findings, "\u2013", BODYINK),
                       col("RED FLAGS", flags, "\u25B8", RED),
                       col("OPEN ITEMS", opens, "\u25A1", AMBER)]],
                     colWidths=[cw, cw, cw])
        body.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),("BACKGROUND",(0,0),(-1,-1),PANEL),
            ("BOX",(0,0),(-1,-1),0.5,HAIR),("LINEAFTER",(0,0),(1,-1),0.4,HAIR),
            ("LEFTPADDING",(0,0),(-1,-1),8),("RIGHTPADDING",(0,0),(-1,-1),8),
            ("TOPPADDING",(0,0),(-1,-1),7),("BOTTOMPADDING",(0,0),(-1,-1),7)]))

        block = [hdr, sp(0), body]
        if sources:
            block.append(Paragraph(f"<b>Sources:</b> {_s(', '.join(str(s) for s in sources[:6]))}", ST["q_why"]))
        story.append(KeepTogether(block) if len(findings)+len(flags)+len(opens) <= 9 else block[0])
        if not (len(findings)+len(flags)+len(opens) <= 9):
            story += block[1:]
        story.append(sp(9))

    story.append(rule())
    story.append(Paragraph(f"Generated by Harkness v2.3  |  {_s(timestamp)}  |  Confidential", ST["footer"]))
    doc.build(story, onFirstPage=cb, onLaterPages=cb)
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# DOCUMENT 3 — QUESTION BANK
# ═══════════════════════════════════════════════════════════════════════════════

def _build_question_bank(company, round_num, timestamp, questions, state, output_dir):
    filename = f"Question_Bank_{company.replace(' ','_')}_{timestamp}_R{round_num}.pdf"
    path = os.path.join(output_dir, filename)
    doc, cb = _doc(path, f"{company} — Question Bank", round_num)
    ST = _styles()
    story = []

    story.append(Paragraph(_s(company), ST["company"]))
    story.append(Paragraph(f"Diligence Question Bank   ·   Round {round_num}   ·   {_s(timestamp)}", ST["sub"]))
    story.append(rule(NAVY, 1.4, 5, 9))
    story.append(Paragraph(
        f"Use these in the follow-up CEO/team call. Upload answers to intake/ to trigger Round {round_num+1}.",
        ST["body"]))
    story.append(sp(6))

    b1 = questions.get("bucket_1_agent_questions", [])
    story += section_hdr(f"Bucket 1 — Agent Mandatory Questions ({len(b1)})", ST)
    story.append(Paragraph(
        "Each analyst's most important unanswered questions, curated and deduplicated by the Memo Author, "
        "ranked by priority.", ST["body_sm"]))
    story.append(sp(6))

    groups = {}
    for q in b1:
        groups.setdefault(str(q.get("area","General")), []).append(q)
    for area, qs in groups.items():
        story.append(Paragraph(_s(area), ST["h3"]))
        for q in sorted(qs, key=lambda x: x.get("priority",9)):
            blk = Table([
                [_chip(f"P{q.get('priority','?')}", ACCENT, ST),
                 Paragraph(_s(_clean(str(q.get("question","")))), ST["q_text"])],
                ["", Paragraph(f"<i>{_s(str(q.get('agent','')))}</i>  ·  {_s(_clean(str(q.get('why_critical',''))))}", ST["q_why"])],
            ], colWidths=[0.55*inch, CONTENT_W-0.55*inch])
            blk.setStyle(TableStyle([("VALIGN",(0,0),(-1,-1),"TOP"),
                ("LEFTPADDING",(0,0),(0,-1),0),("LEFTPADDING",(1,0),(1,-1),6),
                ("TOPPADDING",(0,0),(-1,-1),2),("BOTTOMPADDING",(0,0),(-1,-1),2)]))
            story.append(blk)
        story.append(sp(4))

    b2 = questions.get("bucket_2_standard_dd_gaps", [])
    story += section_hdr(f"Bucket 2 — Standard DD Gaps ({len(b2)} missing)", ST)
    story.append(Paragraph(
        "Items a complete Series B data room should contain but were not provided. Request these "
        "before completing diligence.", ST["body_sm"]))
    story.append(sp(6))

    def urgency(x): return str(x.get("urgency","")).lower()
    buckets = [("Gating — required before any commitment", [x for x in b2 if urgency(x)=="gating"], RED),
               ("Important — needed for full analysis", [x for x in b2 if urgency(x)=="important"], AMBER),
               ("Nice to have", [x for x in b2 if urgency(x) not in ("gating","important")], GREY)]
    for label, items, color in buckets:
        if not items:
            continue
        story.append(Paragraph(_s(label), ST["h3"]))
        rows = [[Paragraph(_s(h), ST["th"]) for h in ("Missing item","Why a Series B investor needs it")]]
        for it in items:
            rows.append([Paragraph(_s(_clean(str(it.get("item","")))), ST["td_b"]),
                         Paragraph(_s(_clean(str(it.get("why_needed","")))), ST["td"])])
        t = Table(rows, colWidths=[2.3*inch, CONTENT_W-2.3*inch])
        t.setStyle(_table_style())
        story.append(t); story.append(sp(8))

    all_qs = state.get("questions", []) if state else []
    prior = [q for q in all_qs if q.get("status")=="unanswered" and q.get("round_asked",round_num) < round_num]
    if prior:
        story += section_hdr(f"Carried Over — Unanswered from Prior Rounds ({len(prior)})", ST)
        for q in prior:
            story.append(Paragraph(
                f"<b>[R{q.get('round_asked','?')} · {_s(str(q.get('agent','')))}]</b>  {_s(_clean(str(q.get('question',''))))}",
                ST["body_sm"]))
            story.append(sp(2))

    story.append(rule())
    story.append(Paragraph(
        f"Generated by Harkness v2.3  |  {_s(timestamp)}  |  Upload answers to intake/ to begin Round {round_num+1}",
        ST["footer"]))
    doc.build(story, onFirstPage=cb, onLaterPages=cb)
    return path


# ═══════════════════════════════════════════════════════════════════════════════
# PUBLIC ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

def write_memo(question, company, sector, stage, round_num, responses, grades,
               output_dir="output", timestamp=None, synthesis=None, state=None, delta=None):
    """Generate all three Harkness output documents. Returns path to IC Memo PDF."""
    os.makedirs(output_dir, exist_ok=True)
    if not timestamp:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M")

    if synthesis is None:
        synthesis = grades.get("_synthesis", {})
    memo       = synthesis.get("memo", grades) if synthesis else grades
    questions  = synthesis.get("questions", {}) if synthesis else {}
    dd_summary = synthesis.get("dd_summary", {}) if synthesis else {}
    state = state or {}
    delta = delta or {}

    ic_path = ""
    try:
        ic_path = _build_ic_memo(company, sector, stage, round_num, timestamp, memo, state, delta, output_dir)
        print(f"  IC Memo      -> {ic_path}")
    except Exception as e:
        print(f"  [IC Memo failed: {e}]")
    try:
        dd_path = _build_dd_summary(company, round_num, timestamp, dd_summary, output_dir)
        print(f"  DD Summary   -> {dd_path}")
    except Exception as e:
        print(f"  [DD Summary failed: {e}]")
    try:
        qb_path = _build_question_bank(company, round_num, timestamp, questions, state, output_dir)
        print(f"  Question Bank-> {qb_path}")
    except Exception as e:
        print(f"  [Question Bank failed: {e}]")
    return ic_path
