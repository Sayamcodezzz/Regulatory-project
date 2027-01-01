"""RegulaCheck prototype: evidence retrieval, never automated regulatory approval."""
import hashlib, hmac, os, secrets
from fastapi.responses import Response
from .report import issue_report
from contextlib import asynccontextmanager
from typing import Literal
import fitz
from fastapi import Depends, FastAPI, File, Form, Header, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field
from .layout import compare_layout, REFERENCE_HASH
from .db import FindingDecision, Guideline, Review, ReviewExport, get_db, init_db
from .rag import ingest
from .embeddings import EmbeddingError, MODEL_ID, encode
from .reviewer import review_document
from .letter_template import evaluate_template
from .ocr import read_scanned_letter
from .clinical import assess

DocumentType = Literal["CSR_SYNOPSIS", "LABEL_SECTION", "ADMINISTRATIVE_DOCUMENT"]
MAX_BYTES=15*1024*1024
@asynccontextmanager
async def lifespan(app):
    init_db()
    yield
app = FastAPI(title="RegulaCheck RAG API", version="0.2.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware,allow_origins=os.getenv("FRONTEND_ORIGIN","http://localhost:5173").split(","),allow_methods=["GET","POST"],allow_headers=["*"])

def require_admin(x_admin_token: str | None=Header(default=None)):
    expected=os.getenv("ADMIN_API_TOKEN")
    if not expected: raise HTTPException(503,"Admin disabled: configure ADMIN_API_TOKEN")
    if not x_admin_token or not hmac.compare_digest(expected,x_admin_token): raise HTTPException(403,"Administrator token required")

def extract_pages(raw:bytes)->list[str]:
    try:
        doc=fitz.open(stream=raw,filetype="pdf")
        try:
            if doc.needs_pass: raise HTTPException(422,"Password-protected PDFs not supported")
            if not (0<len(doc)<=150): raise HTTPException(413,"PDF page count outside allowed range")
            return [page.get_text("text") for page in doc]
        finally: doc.close()
    except HTTPException: raise
    except Exception: raise HTTPException(422,"Unable to parse PDF") from None

def upload_pdf(file:UploadFile):
    if not file.filename or not file.filename.lower().endswith(".pdf"): raise HTTPException(415,"PDF only")
    raw=file.file.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES: raise HTTPException(413,"PDF exceeds 15 MB")
    if not raw.startswith(b"%PDF-"): raise HTTPException(415,"Invalid PDF signature")
    return raw,extract_pages(raw)

@app.get("/health")
def health(): return {"status":"ok"}

@app.get("/health/embeddings", dependencies=[Depends(require_admin)])
def embedding_health():
    try:
        vector = encode(["Study objectives"])[0]
    except EmbeddingError as exc:
        raise HTTPException(503, str(exc)) from exc
    return {"status": "ready", "model": MODEL_ID, "dimensions": len(vector)}


@app.get("/api/document-types")
def types(db:Session=Depends(get_db)):
    names={"CSR_SYNOPSIS":"CSR Synopsis","LABEL_SECTION":"Selected Label Section","ADMINISTRATIVE_DOCUMENT":"Cover Letter / Administrative Summary"}
    return [{"id":k,"name":v,"guideline_status":"APPROVED_AVAILABLE" if db.scalar(select(Guideline.id).where(Guideline.document_type==k,Guideline.approved.is_(True))) else "MISSING_OR_UNAPPROVED"} for k,v in names.items()]

@app.get("/api/guidelines")
def guidelines(document_type:DocumentType|None=None,db:Session=Depends(get_db)):
    query=select(Guideline).order_by(Guideline.created_at.desc())
    if document_type: query=query.where(Guideline.document_type==document_type)
    return [{"id":g.id,"title":g.title,"authority":g.authority,"jurisdiction":g.jurisdiction,"document_type":g.document_type,"version":g.version,"approved":g.approved,"source_sha256":g.source_sha256} for g in db.scalars(query).all()]

@app.post("/api/guidelines",dependencies=[Depends(require_admin)])
def create_guideline(document_type:DocumentType=Form(...),jurisdiction:str=Form(...),title:str=Form(...),version:str=Form(...),authority:str=Form(...),file:UploadFile=File(...),db:Session=Depends(get_db)):
    if any(not v.strip() for v in (jurisdiction,title,version,authority)): raise HTTPException(422,"Guideline metadata missing")
    raw,pages=upload_pdf(file)
    if document_type == "ADMINISTRATIVE_DOCUMENT" or hashlib.sha256(raw).hexdigest() == REFERENCE_HASH:
        raise HTTPException(422, "The cover letter is a nonbinding layout reference only.")
    try: g=ingest(db,title=title.strip(),authority=authority.strip(),jurisdiction=jurisdiction.strip().upper(),document_type=document_type,version=version.strip(),raw=raw,pages=pages)
    except EmbeddingError as e: raise HTTPException(503, str(e)) from e
    except ValueError as e: raise HTTPException(409,str(e)) from e
    return {"id":g.id,"approved":False,"chunks":len(g.chunks),"message":"Indexed but inactive until qualified expert approval."}

@app.post("/api/guidelines/{guideline_id}/approve",dependencies=[Depends(require_admin)])
def approve(guideline_id:str,db:Session=Depends(get_db)):
    g=db.get(Guideline,guideline_id)
    if not g: raise HTTPException(404,"Guideline not found")
    if g.document_type == "ADMINISTRATIVE_DOCUMENT" or g.source_sha256 == REFERENCE_HASH:
        raise HTTPException(422, "Cover letters cannot be activated as guidelines.")
    g.approved=True;db.commit()
    return {"id":g.id,"approved":True,"warning":"Prototype activation only; document regulatory-expert signoff externally."}

@app.post("/api/reviews")
def review(document_type:DocumentType=Form(...),jurisdiction:str=Form("GLOBAL"),label_format:Literal["PLR","LEGACY","UNKNOWN"]=Form("UNKNOWN"),selected_section:str=Form(""),letter_subtype:Literal["COMPANY_COVER_LETTER","FDA_APPROVAL_LETTER"]=Form("COMPANY_COVER_LETTER"),file:UploadFile=File(...),supporting_file:UploadFile|None=File(None),db:Session=Depends(get_db)):
    raw,pages=upload_pdf(file)
    support = None
    if supporting_file:
        source, source_pages = upload_pdf(supporting_file)
        digest = hashlib.sha256(source).hexdigest()
        if source == raw or digest == REFERENCE_HASH:
            raise HTTPException(422, "Use an independent clinical source, not the review PDF or letter template.")
        if not any(p.strip() for p in source_pages):
            raise HTTPException(422, "The supporting PDF needs selectable text.")
        support = {"pages":source_pages, "filename":supporting_file.filename[:255], "sha256":digest}
    used_ocr = False
    if document_type == "ADMINISTRATIVE_DOCUMENT" and not any(p.strip() for p in pages):
        scanned = read_scanned_letter(raw)
        if any(p.strip() for p in scanned):
            pages = scanned
            used_ocr = True
    if not any(p.strip() for p in pages):
        result={"status":"NOT_VERIFIABLE","guideline_ids":[],"findings":[],"warning":"No selectable text. OCR required."}
    else:
        try:
            if document_type == "ADMINISTRATIVE_DOCUMENT":
                result=evaluate_template(pages,subtype=letter_subtype)
                layout = compare_layout(raw)
                if layout:
                    result["findings"].append(layout)
                else:
                    result["warning"] += " First-page text geometry unavailable."
            else:
                result=review_document(db,document_type,jurisdiction.strip().upper(),pages,label_format=label_format,selected_section=selected_section.strip())
            if document_type != "LABEL_SECTION" or (selected_section.strip() and label_format != "UNKNOWN" and jurisdiction.strip().upper() == "US"):
                issues, warnings = assess(pages, document_type, section=selected_section.strip(),
                                          label_format=label_format, support=support, raw=raw)
                result["findings"].extend(issues)
                result["warning"] += " " + " ".join(warnings)
                if issues:
                    result["status"] = "NEEDS_HUMAN_REVIEW"
        except EmbeddingError as e: raise HTTPException(503, str(e)) from e
        except Exception: raise HTTPException(503,"Review engine unavailable. No compliance conclusion produced.") from None
    if used_ocr:
        result["warning"] += " OCR transcription. Verify each excerpt against the image."
        for finding in result["findings"]:
            for evidence in finding["document_evidence"]:
                evidence["extraction"] = "OCR"
    unreadable = [str(i) for i, page in enumerate(pages, 1) if not page.strip()]
    if unreadable and len(unreadable) < len(pages):
        result["warning"] += " No selectable text on pages " + ", ".join(unreadable) + ". Verify visually or use OCR."
    saved=Review(document_type=document_type,filename=file.filename[:255],file_sha256=hashlib.sha256(raw).hexdigest(),page_count=len(pages),guideline_ids=result["guideline_ids"],status=result["status"],findings=result["findings"])
    db.add(saved)
    db.flush()
    token = secrets.token_urlsafe(32)
    scope = jurisdiction.strip().upper()
    if document_type == "LABEL_SECTION":
        scope = f"{scope} / {label_format} / {selected_section.strip()[:100]}"
    elif document_type == "ADMINISTRATIVE_DOCUMENT":
        scope = letter_subtype.replace("_", " ").title()
    db.add(ReviewExport(review_id=saved.id, token_digest=hashlib.sha256(token.encode()).hexdigest(),
                        scope=scope, warning=result["warning"]))
    db.commit()
    return {"id":saved.id,"report_token":token,"document_type":document_type,"page_count":len(pages),"review_status":result["status"],"guideline_status":"REFERENCE_TEMPLATE_ONLY" if document_type == "ADMINISTRATIVE_DOCUMENT" else ("SCOPED_APPROVED_SOURCES" if result["guideline_ids"] else "MISSING_OR_NOT_RETRIEVED"),"findings":result["findings"],"warning":result["warning"],"review_method":result.get("review_method","REGULATORY_RAG"),"template_name":result.get("template_name")}

@app.get("/api/reviews/{review_id}", dependencies=[Depends(require_admin)])
def get_review(review_id:str,db:Session=Depends(get_db)):
    r=db.get(Review,review_id)
    if not r: raise HTTPException(404,"Review not found")
    decisions = db.scalars(select(FindingDecision).where(
        FindingDecision.review_id == review_id).order_by(FindingDecision.id))
    history = {}
    for row in decisions:
        history.setdefault(row.rule_id, []).append(decision_data(row))
    findings = [{**f, "history": history.get(f["rule_id"], [])} for f in r.findings]
    return {"id":r.id,"document_type":r.document_type,"filename":r.filename,"page_count":r.page_count,"review_status":r.status,"guideline_ids":r.guideline_ids,"findings":findings,"guideline_status":"REFERENCE_TEMPLATE_ONLY" if r.document_type == "ADMINISTRATIVE_DOCUMENT" else ("SCOPED_APPROVED_SOURCES" if r.guideline_ids else "MISSING_OR_NOT_RETRIEVED"),"warning":"Preliminary assessment requires human verification."}


class DecisionInput(BaseModel):
    decision: Literal["FOLLOW_UP", "ACKNOWLEDGED", "DISMISSED"]
    note: str = Field(min_length=1, max_length=2000)


def decision_data(row):
    return {"decision": row.decision, "note": row.note, "created_at": row.created_at}


@app.post("/api/reviews/{review_id}/findings/{rule_id}/decisions", dependencies=[Depends(require_admin)])
def record_decision(review_id: str, rule_id: str, data: DecisionInput, db: Session = Depends(get_db)):
    review = db.get(Review, review_id)
    if not review or not any(f["rule_id"] == rule_id for f in review.findings):
        raise HTTPException(404, "Finding not found")
    if not data.note.strip():
        raise HTTPException(422, "Explain the decision")
    row = FindingDecision(review_id=review_id, rule_id=rule_id,
                          decision=data.decision, note=data.note.strip())
    db.add(row)
    db.commit()
    return decision_data(row)

@app.get("/api/reviews/{review_id}/report.pdf")
def download_report(review_id: str, x_report_token: str | None = Header(None),
                    x_admin_token: str | None = Header(None), db: Session = Depends(get_db)):
    if x_admin_token:
        require_admin(x_admin_token)
    metadata = db.get(ReviewExport, review_id)
    if not x_admin_token:
        digest = hashlib.sha256((x_report_token or "").encode()).hexdigest()
        if not metadata or not hmac.compare_digest(metadata.token_digest, digest):
            raise HTTPException(403, "Reopen this review as an administrator to export it.")
    review = db.get(Review, review_id)
    if not review:
        raise HTTPException(404, "Review not found")
    findings = get_review(review_id, db)["findings"] if x_admin_token else review.findings
    pdf = issue_report(review, metadata, findings, bool(x_admin_token))
    return Response(pdf, media_type="application/pdf", headers={
        "Content-Disposition": f'attachment; filename="issues-{review.id}.pdf"',
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
    })
