"""Explicit integration run with CPU model weights and synthetic data only."""
from app import rag
from app.reviewer import review_document


def test_real_bge_pgvector_review(db):
    for kind, jurisdiction, title, authority, content, section, rule in [
        ("CSR_SYNOPSIS", "GLOBAL", "ICH E3", "ICH", "Study title: randomized clinical trial", "", "CSR-002"),
        ("LABEL_SECTION", "US", "21 CFR 201.57", "FDA", "Warnings and Precautions: special monitoring", "Warnings and Precautions", "LBL-002"),
    ]:
        source = rag.ingest(db, title=title, authority=authority, jurisdiction=jurisdiction,
                            document_type=kind, version="synthetic", raw=content.encode(),
                            pages=["Unrelated information about office furniture.", content])
        assert not rag.retrieve_guidelines(db, kind, jurisdiction, content)
        source.approved = True
        db.commit()
        db.expire_all()
        hits = rag.retrieve_guidelines(db, kind, jurisdiction, content, review_scope=True)
        assert hits[0]["page"] == 2 and hits[0]["score"] > .99
        result = review_document(db, kind, jurisdiction, [content], "PLR", section)
        finding = next(f for f in result["findings"] if f["rule_id"] == rule)
        assert finding["validation"] == "TEXT_LOCATED"
        assert finding["guideline_evidence"][0]["guideline_id"] == source.id
        assert finding["document_evidence"][0]["page"] == 1


def test_bge_offline_cache_reload(monkeypatch):
    from app.embeddings import encode, get_embedder
    first = encode(["Study objectives"])[0]
    get_embedder.cache_clear()
    import socket
    def offline(*args, **kwargs):
        raise OSError("offline")
    monkeypatch.setattr(socket.socket, "connect", offline)
    assert encode(["Study objectives"])[0] == first


def test_live_semantic_paraphrase():
    from app.clinical import assess
    flags, warnings = assess(["Treatment reduced the risk of hospitalization.",
                              "Treatment did not lower hospitalization risk."], "CSR_SYNOPSIS")
    assert [f["validation"] for f in flags] == ["POSSIBLE_CONTRADICTION"], warnings
    assert len(flags[0]["document_evidence"]) == 2
