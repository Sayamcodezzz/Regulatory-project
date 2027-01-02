from io import BytesIO
from hashlib import sha256

import pytest
from sqlalchemy import select

from app import bootstrap, catalog, rag
from app.db import Guideline, GuidelineChunk, database_url


def test_generated_password_fallback(tmp_path, monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    path = tmp_path / "password"
    path.write_text("generated")
    monkeypatch.setenv("POSTGRES_PASSWORD_FILE", str(path))
    assert database_url().password == "generated"
    monkeypatch.setenv("POSTGRES_PASSWORD", "existing")
    assert database_url().password == "existing"


def test_fetch_requires_pinned_bytes(monkeypatch):
    monkeypatch.setattr(bootstrap, "urlopen", lambda *a, **kw: BytesIO(b"source"))
    assert bootstrap.download("test", sha256(b"source").hexdigest()) == b"source"
    with pytest.raises(ValueError, match="checksum"):
        bootstrap.download("test", "changed")


def test_reject_changed_page_scope(monkeypatch):
    monkeypatch.setattr(bootstrap, "fixed_chunks", lambda kind: rag.chunk_pages(["unexpected"]))
    with pytest.raises(ValueError, match="scope"):
        catalog.rebuild("LABEL_SECTION")


def test_first_boot_then_offline_restart_and_repair(db, monkeypatch, tmp_path):
    monkeypatch.setattr(catalog, "ARCHIVE", tmp_path / "absent.zip")
    calls = []
    def chunks(kind):
        calls.append(kind)
        return rag.chunk_pages([kind])
    monkeypatch.setattr(bootstrap, "fixed_chunks", chunks)
    monkeypatch.setattr(rag, "encode", lambda items: [[1.] + [0.]*383 for _ in items])
    for kind, (url, original, _) in bootstrap.PUBLIC.items():
        monkeypatch.setitem(bootstrap.PUBLIC, kind, (url, original, catalog.digest([(1, "", kind)])))
    catalog.install(db)
    db.commit()
    db.expire_all()
    assert calls == ["CSR_SYNOPSIS", "LABEL_SECTION"]
    assert len(list(db.scalars(select(Guideline)))) == 2
    catalog.install(db)
    assert len(calls) == 2
    chunk = db.scalar(select(GuidelineChunk).where(
        GuidelineChunk.guideline_id == catalog.FIXED_IDS["LABEL_SECTION"]))
    chunk.embedding = [0., 1.] + [0.]*382
    db.flush()
    db.expire_all()
    catalog.install(db)
    assert calls == ["CSR_SYNOPSIS", "LABEL_SECTION", "LABEL_SECTION"]
    assert len(list(db.scalars(select(GuidelineChunk)))) == 2
