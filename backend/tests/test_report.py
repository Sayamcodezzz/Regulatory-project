import fitz
import pytest
from fastapi.testclient import TestClient

from app.db import Review
from app.main import app


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "reviewer")
    with TestClient(app) as c:
        yield c


def submit(client, kind="ADMINISTRATIVE_DOCUMENT", text="Response was 5 of 20 (80%)."):
    with fitz.open() as doc:
        page = doc.new_page()
        if text:
            page.insert_text((50, 50), text)
        response = client.post("/api/reviews", files={"file": ("input.pdf",doc.tobytes())},
                               data={"document_type":kind})
    assert response.status_code == 200
    return response.json()


def fetch(client, review, **headers):
    response = client.get(f'/api/reviews/{review["id"]}/report.pdf',
                          headers=headers or {"x-report-token":review["report_token"]})
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert "no-store" in response.headers["cache-control"]
    assert "attachment" in response.headers["content-disposition"]
    with fitz.open(stream=response.content,filetype="pdf") as pdf:
        return " ".join(" ".join(p.get_text() for p in pdf).split())


def test_report_access_is_scoped(client):
    review = submit(client)
    url = f'/api/reviews/{review["id"]}/report.pdf'
    assert client.get(url).status_code == 403
    assert client.get(url,headers={"x-report-token":submit(client)["report_token"]}).status_code == 403
    assert client.get(url,headers={"x-admin-token":"wrong"}).status_code == 403
    text = fetch(client,review)
    assert "COVER WATER is a nonbinding" in text
    assert "SCI-001" in text and "5/20" in text and "page 1" in text


def test_export_saved_notes_only_to_admin(client):
    review = submit(client,"CSR_SYNOPSIS")
    admin = {"x-admin-token":"reviewer"}
    note = "<private> A & B " + "review "*260 + "end-note"
    response = client.post(f'/api/reviews/{review["id"]}/findings/SCI-001/decisions',
                           headers=admin, json={"note":note,"decision":"FOLLOW_UP"})
    assert response.status_code == 200
    assert "<private>" not in fetch(client,review)
    text = fetch(client,review,**admin)
    assert "FOLLOW UP" in text and "<private> A & B" in text and "end-note" in text
    assert "CSR-009" in text and "No source match" in text


def test_report_no_readable_text(client):
    result = submit(client,"CSR_SYNOPSIS","")
    text = fetch(client,result)
    assert "OCR required" in text and "No findings available" in text


def test_legacy_review_export(client,db):
    r = Review(document_type="LABEL_SECTION", filename="old.pdf", file_sha256="a"*64,
               status="NOT_VERIFIABLE", page_count=1, findings=[])
    db.add(r)
    db.commit()
    assert "older review" in fetch(client,{"id":r.id},**{"x-admin-token":"reviewer"})
