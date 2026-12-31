"""RegulaCheck MVP - preliminary, human-reviewed extraction and checklist API."""
from io import BytesIO
from typing import Literal

import fitz
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .rules import evaluate

MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_PAGES = 150
DocumentType = Literal["CSR_SYNOPSIS", "LABEL_SECTION", "ADMINISTRATIVE_DOCUMENT"]

app = FastAPI(title="RegulaCheck API", version="0.1.0", description="Preliminary document evidence checker; not regulatory approval.")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173"], allow_methods=["GET","POST"], allow_headers=["*"])

class Health(BaseModel):
    status: str

@app.get("/health", response_model=Health)
def health():
    return {"status": "ok"}

@app.get("/api/document-types")
def document_types():
    return [
        {"id": "CSR_SYNOPSIS", "name": "CSR Synopsis", "guideline": "ICH E3", "guideline_status": "UNAPPROVED_SEED"},
        {"id": "LABEL_SECTION", "name": "Selected Label Section", "guideline": None, "guideline_status": "MISSING"},
        {"id": "ADMINISTRATIVE_DOCUMENT", "name": "Cover Letter / Administrative Summary", "guideline": None, "guideline_status": "MISSING"},
    ]

def extract_pages(raw: bytes) -> list[str]:
    try:
        document = fitz.open(stream=raw, filetype="pdf")
        try:
            if document.needs_pass:
                raise HTTPException(status_code=422, detail="Password-protected PDFs are not supported.")
            if len(document) > MAX_PAGES:
                raise HTTPException(status_code=413, detail="PDF has too many pages.")
            pages = [page.get_text("text") for page in document]
        finally:
            document.close()
        return pages
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(status_code=422, detail="Cannot parse PDF.") from None

@app.post("/api/reviews")
async def create_review(document_type: DocumentType = Form(...), file: UploadFile = File(...)):
    if not file.filename or not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=415, detail="PDF files only.")
    raw = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=413, detail="PDF exceeds the 15 MB limit.")
    if not raw.startswith(b"%PDF-"):
        raise HTTPException(status_code=415, detail="Invalid PDF signature.")
    pages = extract_pages(raw)
    if not any(p.strip() for p in pages):
        return {"document_type": document_type, "page_count": len(pages), "review_status": "NEEDS_HUMAN_REVIEW",
                "guideline_status": "UNVERIFIED", "findings": [], "warning": "No extractable text. Scanned PDF OCR is not yet implemented."}
    if document_type != "CSR_SYNOPSIS":
        return {"document_type": document_type, "page_count": len(pages), "review_status": "NOT_VERIFIABLE",
                "guideline_status": "MISSING", "findings": [],
                "warning": "No approved document-specific regulatory guideline has been uploaded. No compliance result is possible."}
    return {"document_type": document_type, "page_count": len(pages), "review_status": "NEEDS_HUMAN_REVIEW",
            "guideline_status": "UNAPPROVED_SEED", "findings": evaluate(document_type, pages),
            "warning": "Text-presence evidence only. ICH E3-derived seed prompts are not an approved compliance checklist."}
