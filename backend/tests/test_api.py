from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_health_and_types():
    assert client.get("/health").json() == {"status": "ok"}
    types = client.get("/api/document-types").json()
    assert len(types) == 3
    assert types[1]["guideline_status"] == "MISSING"

def test_reject_nonpdf():
    res = client.post("/api/reviews", data={"document_type": "CSR_SYNOPSIS"},
                      files={"file": ("example.txt", b"hello", "text/plain")})
    assert res.status_code == 415

def test_invalid_pdf():
    res = client.post("/api/reviews", data={"document_type": "CSR_SYNOPSIS"},
                      files={"file": ("example.pdf", b"%PDF-not-a-pdf", "application/pdf")})
    assert res.status_code == 422

def test_label_requires_guidelines():
    import fitz
    doc = fitz.open()
    page = doc.new_page()
    page.insert_text((40, 40), "Indications and usage")
    raw = doc.tobytes()
    doc.close()
    res = client.post("/api/reviews", data={"document_type": "LABEL_SECTION"},
                      files={"file": ("label.pdf", raw, "application/pdf")})
    assert res.status_code == 200
    assert res.json()["review_status"] == "NOT_VERIFIABLE"
