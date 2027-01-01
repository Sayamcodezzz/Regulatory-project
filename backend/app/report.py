"""Render saved evidence in memory without re-running retrieval or generation."""
from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path

import reportlab
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, LongTable, TableStyle, PageBreak

for name, face in (("ReviewBody", "Vera.ttf"), ("ReviewBold", "VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(name, str(Path(reportlab.__file__).parent / "fonts" / face)))

INK, TEAL, MUTED, RUST = "#153044", "#08685E", "#496373", "#A03919"
WIDTH, HEIGHT = A4


def para(value, size=10, color=INK, bold=False, after=6, together=False):
    # Never let uploaded text or notes become ReportLab markup.
    text = escape(" ".join(str(value).split()))
    return Paragraph(text, ParagraphStyle("copy", fontName="ReviewBold" if bold else "ReviewBody",
                     fontSize=size, leading=size*1.4, textColor=colors.HexColor(color),
                     spaceAfter=after, keepWithNext=together, splitLongWords=True))


def frame(canvas, doc):
    canvas.setFillColor(colors.HexColor(TEAL))
    canvas.setFont("ReviewBold", 10)
    canvas.drawString(48, HEIGHT-43, "RegulaCheck   /   DOCUMENT REVIEW")
    canvas.setFont("ReviewBody", 9)
    canvas.drawRightString(WIDTH-48, HEIGHT-43, "Preliminary assessment")
    canvas.setStrokeColor(colors.HexColor("#B5D1CE"))
    for y in (HEIGHT-54, 47):
        canvas.line(48, y, WIDTH-48, y)
    canvas.setFont("ReviewBody", 8)
    canvas.drawString(48, 31, "Human verification required   /   " + doc.review_id)
    canvas.drawRightString(WIDTH-48, 31, f"Page {doc.page}")


def pages(items):
    return ", ".join(dict.fromkeys(str(e["page"]) for e in items)) or "—"


def detail(f, admin):
    yield Spacer(1, 8)
    yield para(f'{f["rule_id"]}    {f["section"]}', 13, RUST, True, together=True)
    yield para(f["message"], 10)
    for ev in f.get("document_evidence", []):
        label = "Document" + (" (OCR)" if ev.get("extraction") == "OCR" else "")
        yield para(f'{label}  /  page {ev["page"]}', 9, TEAL, True, together=True)
        yield para(ev["content"], 9, MUTED)
    for ev in f.get("supporting_evidence", []):
        yield para(f'Supporting PDF  /  {ev["filename"]}  /  page {ev["page"]}', 9, TEAL, True, together=True)
        yield para(ev["content"], 9, MUTED)
        yield para("SHA-256  " + ev["sha256"], 8, MUTED)
    if f.get("layout"):
        delta = f["layout"]["margin_delta"]
        yield para("Margin differences in percentage points  /  " +
                   "  ·  ".join(f"{k} {v:+.2f}" for k, v in delta.items()), 9)
    for row in f.get("history", []) if admin else []:
        yield para(f'{row["decision"].replace("_"," ")}   /   {row["created_at"]:%Y-%m-%d %H:%M %Z}', 9, TEAL, True, together=True)
        yield para(row["note"], 10)


def issue_report(review, metadata, findings, admin):
    output = BytesIO()
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=42, rightMargin=42,
                            topMargin=64, bottomMargin=58, title="Review issue report", author="RegulaCheck")
    doc.review_id = review.id
    flags = [f for f in findings if f["rule_id"].startswith("SCI-")]
    checks = [f for f in findings if not f["rule_id"].startswith("SCI-")]
    gaps = [f for f in checks if f.get("validation") in ("CHECK_VALUE", "NO_TEXT_MATCH", "NO_SOURCE_MATCH")
            or f["status"] == "NOT_VERIFIABLE"]
    letter = review.document_type == "ADMINISTRATIVE_DOCUMENT"
    scope = metadata.scope if metadata else "Original scope unavailable"
    now = datetime.now(timezone.utc)
    reviewed = sum(bool(f.get("history")) for f in findings)
    story = [
        para("Issue report", 25, INK, True),
        para(review.filename, 12, TEAL, True),
        para(f'{review.document_type.replace("_", " ")}   /   {scope}   /   {review.page_count} pages', 9),
        para(f'Generated {now:%d %b %Y, %H:%M UTC}   /   {review.status.replace("_"," ")}', 9, MUTED),
        Spacer(1, 6),
        para(f"{len(flags)} scientific flags     /     {len(gaps)} evidence gaps in {len(checks)} checks", 11, TEAL, True),
        para(f"Checks with saved decisions  /  {reviewed}" if admin else "Reviewer notes excluded from this copy.", 9, MUTED),
    ]
    if letter:
        story.append(para("COVER WATER is a nonbinding layout example only.", 10, RUST, True))
    if metadata:
        story.append(para(metadata.warning, 9, MUTED))
    else:
        story.append(para("Original extraction warnings unavailable for this older review.", 9, RUST))
    if not findings:
        story.append(para("No findings available. Verify the document and review scope manually.", 11, RUST, True))
    elif not flags and not gaps:
        story.append(para("No automated flags or evidence gaps recorded. Verify the checks below manually.", 10))
    extra = [f for f in checks if f not in gaps and (f.get("layout") or (admin and f.get("history")))]
    for f in flags + gaps:
        story.extend(detail(f, admin))
    if extra:
        if flags or gaps:
            story.append(PageBreak())
        story.append(para("Additional review notes", 18, INK, True, together=True))
        for f in extra:
            if f.get("layout"):
                story.extend(detail(f, admin))
            else:
                story.extend(detail({**f, "message": "Document pages  /  " + pages(f.get("document_evidence", [])),
                                     "document_evidence": []}, admin))
    if checks:
        if flags or gaps or extra:
            story.append(PageBreak())
        story.append(para("Evidence checklist", 18, INK, True, together=True))
        story.append(para("Page references indicate where text was located. Verify completeness and applicability manually.", 9, MUTED))
        rows = [[para(x, 9, "#FFFFFF", True, 0) for x in ("Check", "Result", "PDF page", "Reference")]]
        for f in checks:
            refs = list(dict.fromkeys(f'{e["title"]} v{e["version"]} p. {e["page"]}' for e in f.get("guideline_evidence", [])))
            template = f.get("reference_template")
            if template:
                refs.append(f'{template["name"]} p. {template["page"]}')
            code = f.get("validation") or ("Layout comparison" if f.get("layout") else
                    "Text located" if f.get("document_evidence") else "Check manually")
            rows.append([para(x, 8.5, INK, after=0) for x in (
                f'{f["rule_id"]}  {f["section"]}', code.replace("_"," ").capitalize(),
                pages(f.get("document_evidence", [])), " · ".join(refs) or "—")])
        table = LongTable(rows, colWidths=[152,101,68,176], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND",(0,0),(-1,0),colors.HexColor(TEAL)),
            ("ROWBACKGROUNDS",(0,1),(-1,-1),[colors.HexColor("#EDF5F4"),colors.white]),
            ("VALIGN",(0,0),(-1,-1),"TOP"), ("TOPPADDING",(0,0),(-1,-1),7),
            ("BOTTOMPADDING",(0,0),(-1,-1),7)]))
        story.extend([table, Spacer(1, 12)])
    story.append(para("Source SHA-256  " + review.file_sha256, 8, MUTED))
    doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return output.getvalue()
