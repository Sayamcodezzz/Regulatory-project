import fitz
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app import rag
from app.db import Base
from app.grounding import applicable, check_text, patterns_for
from app.layout import compare_layout
from app.letter_template import evaluate_template
from app.main import app
from app.reviewer import review_document


def pdf(x=40, text="Dear Dr. Smith:"):
    with fitz.open() as doc:
        doc.new_page(width=500, height=700).insert_text((x, 80), text)
        return doc.tobytes()


def test_recipient_without_to_prefix():
    result = evaluate_template(["Dear Dr. Smith:"])
    assert result["findings"][1]["document_evidence"][0]["page"] == 1


def test_grounded_csr_excludes_other_sources_and_unrelated_hits(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(rag, "encode", lambda texts: [[1.] + [0.]*383 for _ in texts])
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        for title, authority in [("ICH E3", "ICH"), ("ICH E6", "ICH"), ("Other E3", "FDA")]:
            source = rag.ingest(db, title=title, authority=authority, jurisdiction="GLOBAL",
                                document_type="CSR_SYNOPSIS", version="1", raw=title.encode(),
                                pages=["", "Study title and objectives"])
            source.approved = True
            db.commit()
        result = review_document(db, "CSR_SYNOPSIS", "GLOBAL", ["Sponsor: ABC", "Study title: Example"])
        sponsor, title, objective = result["findings"][:3]
        assert sponsor["validation"] == "NO_SOURCE_MATCH"
        assert title["validation"] == "TEXT_LOCATED"
        assert title["document_evidence"][0]["page"] == 2
        assert [h["title"] for h in title["guideline_evidence"]] == ["ICH E3"]
        assert title["guideline_evidence"][0]["page"] == 2
        assert objective["validation"] == "NO_TEXT_MATCH"
        assert objective["status"] == "NOT_VERIFIABLE"


def test_placeholder_needs_review():
    assert check_text(["Study title: TBD"], patterns_for("CSR-002", ""))[0] == "CHECK_VALUE"


def test_label_section_is_literal_and_scoped():
    patterns = patterns_for("LBL-002", "Warnings (special)")
    hit = {"content": "201.57 Warnings (special)"}
    assert applicable(hit, "LBL-002", patterns, "PLR")
    assert not applicable(hit, "LBL-002", patterns, "LEGACY")
    assert check_text(["Warnings special: text"], patterns)[0] == "NO_TEXT_MATCH"


def test_layout_shift_and_empty_page():
    before = compare_layout(pdf())["layout"]
    after = compare_layout(pdf(90))["layout"]
    assert round(after["margin_delta"]["left"]-before["margin_delta"]["left"], 2) == 10
    assert compare_layout(pdf(text="")) is None


def test_decisions_preserve_evidence_and_require_token(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "test")
    with TestClient(app) as client:
        result = client.post("/api/reviews", data={"document_type": "ADMINISTRATIVE_DOCUMENT"},
                             files={"file": ("letter.pdf", pdf())}).json()
        path = "/api/reviews/" + result["id"]
        finding = result["findings"][-1]
        assert finding["rule_id"] == "LAYOUT-001"
        assert finding["guideline_evidence"] == []
        url = path + "/findings/LAYOUT-001/decisions"
        body = {"decision": "FOLLOW_UP", "note": "Check margins"}
        headers = {"x-admin-token": "test"}
        assert client.post(url, json=body).status_code == 403
        assert client.post(url, headers=headers, json=dict(body, note=" ")).status_code == 422
        assert client.post(url, headers=headers, json=dict(body, decision="APPROVED")).status_code == 422
        assert client.post(url.replace("LAYOUT-001", "bad"), headers=headers, json=body).status_code == 404
        for decision in ["FOLLOW_UP", "DISMISSED"]:
            assert client.post(url, headers=headers, json=dict(body, decision=decision)).status_code == 200
        saved = client.get(path).json()["findings"][-1]
        assert [d["decision"] for d in saved.pop("history")] == ["FOLLOW_UP", "DISMISSED"]
        assert saved == finding
