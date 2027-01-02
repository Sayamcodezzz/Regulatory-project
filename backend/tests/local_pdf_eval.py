"""Opt-in, private fixture benchmark. Run only against a disposable *_test database."""
import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app, extract_pages
from app.rag import ingest


from original_cases import verify_originals


def seed_sources(db):
    root = Path(os.environ["EVAL_DIR"])
    csr, label = "CSR_SYNOPSIS", "LABEL_SECTION"
    e3 = (root / "e3.pdf").read_bytes()
    excerpts = [(root / f"ocr{i}.txt").read_text(encoding="utf-8") for i in range(1, 8)]
    for kind, authority, title, jurisdiction, raw, pages in [
        (csr, "ICH", "ICH E3", "GLOBAL", e3, extract_pages(e3)),
        (label, "FDA", "21 CFR 201.56 screenshots", "US", "\n".join(excerpts).encode(), excerpts),
    ]:
        source = ingest(db, title=title, authority=authority, jurisdiction=jurisdiction,
                        document_type=kind, version="local-eval", raw=raw, pages=pages)
        # Temporary evaluation scope only. The fixture rolls back all rows.
        source.approved = True
        db.commit()



def test_private_pdf_citations(db):
    seed_sources(db)
    root = Path(os.environ["EVAL_DIR"])
    with TestClient(app) as client:
        def review(filename, kind, **options):
            result = client.post("/api/reviews", data={"document_type": kind, **options},
                                 files={"file": (filename, (root / filename).read_bytes())})
            assert result.status_code == 200
            return result.json()["findings"]

        verify_originals(review)
