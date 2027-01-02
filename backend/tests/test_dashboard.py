from datetime import timedelta

from fastapi.testclient import TestClient
from sqlalchemy import select

from app import catalog, rag
from app.db import Guideline, Review, FindingDecision, utcnow
from app.main import app


def test_fixed_catalog_idempotent(db, monkeypatch, tmp_path):
    import json
    from zipfile import ZipFile
    from hashlib import sha256
    path = tmp_path/"fixed.zip"
    sources = []
    with ZipFile(path, "w") as archive:
        for item in catalog.SOURCES:
            rows = [[1,"","Study title", [1.]+[0.]*383]]
            archive.writestr(item[1]+".json", json.dumps(rows))
            sources.append((*item[:-1], catalog.digest(rows)))
    monkeypatch.setattr(catalog, "SOURCES", sources)
    monkeypatch.setattr(catalog, "ARCHIVE", path)
    monkeypatch.setattr(catalog, "ARCHIVE_SHA", sha256(path.read_bytes()).hexdigest())
    calls = []
    def embed(texts):
        calls.append(len(texts))
        return [[1.] + [0.]*383 for _ in texts]
    monkeypatch.setattr(rag, "encode", embed)
    old = rag.ingest(db, title="ICH E3", authority="ICH", jurisdiction="GLOBAL",
                     document_type="CSR_SYNOPSIS", version="old", raw=b"old", pages=["Unrelated"])
    old.approved = True
    db.flush()
    catalog.install(db)
    path.unlink()
    db.expire_all()
    catalog.install(db)
    assert len(calls) == 1
    assert not old.approved
    assert set(db.scalars(select(Guideline.id).where(Guideline.approved))) == set(catalog.FIXED_IDS.values())
    db.info["fixed_catalog"] = True
    old.approved = True
    db.flush()
    with TestClient(app) as client:
        assert len(client.get("/api/guidelines").json()) == 2
        for kind, region in [("CSR_SYNOPSIS","GLOBAL"), ("LABEL_SECTION","US")]:
            hits = rag.retrieve_guidelines(db, kind, region, "study", review_scope=True)
            assert {h["guideline_id"] for h in hits} == {catalog.FIXED_IDS[kind]}
        assert not rag.retrieve_guidelines(db, "ADMINISTRATIVE_DOCUMENT","US","study")


def test_dashboard_counts_and_decision_history(db):
    def add(items, age):
        row = Review(document_type="CSR_SYNOPSIS", filename="private.pdf", file_sha256="0"*64,
                     page_count=2, findings=items, created_at=utcnow()-timedelta(days=age))
        db.add(row)
        db.flush()
        return row
    with TestClient(app) as c:
        def summary():
            return c.get("/api/dashboard").json()
        assert summary()["documents"] == 0
        assert c.get("/api/dashboard?days=0").status_code == 422
        r = add([{"rule_id":"SCI-001","status":"NOT_VERIFIABLE"},
                 {"rule_id":"CSR-003","validation":"TEXT_LOCATED"},
                 {"rule_id":"CSR-004","validation":"CHECK_VALUE"}], 0)
        add([], 32)
        data = summary()
        assert (data["documents"],data["total"],data["pending"]) == (2,2,2)
        assert data["trend"][-1]["total"] == 2
        assert len(c.get("/api/dashboard?days=30").json()["trend"]) == 30
        def decide(code, decision):
            db.add(FindingDecision(review_id=r.id,rule_id=code,decision=decision,note="private"))
            db.flush()
        decide("SCI-001","DISMISSED")
        decide("CSR-004","ACKNOWLEDGED")
        assert summary()["pending"] == 0
        assert not c.get("/api/activity?pending=true").json()["reviews"]
        decide("SCI-001","FOLLOW_UP")
        decide("CSR-003","FOLLOW_UP")
        decide("CSR-003","ACKNOWLEDGED")
        data = summary()
        assert (data["total"],data["pending"],data["follow_up"]) == (3,1,1)
        rows = c.get("/api/activity?pending=true")
        assert "private" not in rows.text
        assert [x["id"] for x in rows.json()["reviews"]] == [r.id]

def test_unavailable_catalog_never_activates_legacy_sources(db, monkeypatch, tmp_path):
    import pytest
    path = tmp_path / "catalog.zip"
    monkeypatch.setattr(catalog, "ARCHIVE", path)
    catalog.install(db, online=False)
    assert not db.scalar(select(Guideline.id))
    path.write_bytes(b"not the pinned index")
    with pytest.raises(ValueError, match="Unexpected"):
        catalog.install(db)
