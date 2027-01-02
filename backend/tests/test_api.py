import fitz
from fastapi.testclient import TestClient
from app.main import app

def pdf(text="Study title"):
    d=fitz.open();p=d.new_page();p.insert_text((40,40),text)
    raw=d.tobytes();d.close();return raw

def test_health_and_types():
    with TestClient(app) as c:
        assert c.get("/health").json()=={"status":"ok"}
        assert len(c.get("/api/document-types").json())==3

def test_invalid_files():
    with TestClient(app) as c:
        assert c.post("/api/reviews",data={"document_type":"CSR_SYNOPSIS"},files={"file":("test.txt",b"text")}).status_code==415
        assert c.post("/api/reviews",data={"document_type":"CSR_SYNOPSIS"},files={"file":("test.pdf",b"%PDF-invalid")}).status_code==422

def test_missing_guidelines():
    with TestClient(app) as c:
        r=c.post("/api/reviews",data={"document_type":"LABEL_SECTION","jurisdiction":"US","label_format":"PLR","selected_section":"Warnings and Precautions"},files={"file":("label.pdf",pdf(),"application/pdf")})
        assert r.status_code==200
        assert r.json()["review_status"]=="NOT_VERIFIABLE"

def test_guidelines_are_read_only(monkeypatch):
    monkeypatch.delenv("ADMIN_API_TOKEN",raising=False)
    with TestClient(app) as c:
        assert c.post("/api/guidelines",data={"document_type":"CSR_SYNOPSIS"},files={"file":("e3.pdf",pdf(),"application/pdf")}).status_code==405
        assert c.post("/api/guidelines/example/approve").status_code==404
