import math

import pytest
from fastapi.testclient import TestClient
import fitz
from sqlalchemy import select

from app import embeddings, rag
from app.db import Guideline
from app.main import app


class Encoder:
    def __init__(self, rows):
        self.rows = rows

    def encode(self, texts, **kwargs):
        return self.rows


@pytest.mark.parametrize("row", [[0.]*384, [1.]*383, [float("nan")]*384, [math.inf]*384],
                         ids=["zero", "dimension", "nan", "infinity"])
def test_reject_bad_embeddings(monkeypatch, row):
    monkeypatch.setattr(embeddings, "get_embedder", lambda: Encoder([row]))
    with pytest.raises(embeddings.EmbeddingError):
        rag.encode(["example"])


def test_incomplete_batch_never_commits(monkeypatch, db):
    monkeypatch.setattr(embeddings, "get_embedder", lambda: Encoder([[1.]*384]))
    with pytest.raises(embeddings.EmbeddingError, match="Incomplete"):
        rag.ingest(db, title="ICH E3", authority="ICH", jurisdiction="GLOBAL",
                   document_type="CSR_SYNOPSIS", version="test", raw=b"abc", pages=["a", "b"])
    assert db.scalar(select(Guideline.id)) is None


def test_model_unavailable_then_recovers(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "test")
    headers = {"x-admin-token": "test"}
    def missing():
        raise OSError("private file details")
    monkeypatch.setattr(embeddings, "get_embedder", missing)
    with TestClient(app) as client:
        assert client.get("/health/embeddings").status_code == 403
        assert client.get("/health/embeddings", headers=headers).status_code == 503
        with fitz.open() as doc:
            doc.new_page().insert_text((50, 50), "Study title")
            response = client.post("/api/guidelines", headers=headers, files={"file": ("e3.pdf", doc.tobytes())},
                                   data={"title":"ICH E3","version":"1","authority":"ICH",
                                         "jurisdiction":"GLOBAL","document_type":"CSR_SYNOPSIS"})
        assert response.status_code == 405
        assert "private file" not in response.text
        monkeypatch.setattr(embeddings, "get_embedder", lambda: Encoder([[2.]*384]))
        assert client.get("/health/embeddings", headers=headers).json()["dimensions"] == 384
        assert math.hypot(*rag.encode(["text"])[0]) == pytest.approx(1.)
