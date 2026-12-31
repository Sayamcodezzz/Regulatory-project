import sqlite3
import json

import pytest
from sqlalchemy import select

from app.db import Guideline, GuidelineChunk, Review, FindingDecision
from app.import_sqlite import import_rows


def test_legacy_import_is_atomic_and_refuses_overwrite(tmp_path, db):
    path = tmp_path / "old.db"
    source = sqlite3.connect(path)
    for model in (Guideline, GuidelineChunk, Review, FindingDecision):
        source.execute(f"CREATE TABLE {model.__tablename__} ({','.join(model.__table__.columns.keys())})")
    source.execute("INSERT INTO guidelines VALUES ('g','ICH E3','ICH','GLOBAL','CSR_SYNOPSIS','1','abc',1,'2025-01-01')")
    source.execute("INSERT INTO guideline_chunks VALUES ('c','g',1,'Title','Study title','[1]')")
    source.execute("INSERT INTO reviews VALUES ('r','CSR_SYNOPSIS','study.pdf','abc',1,'[]','NOT_VERIFIABLE','[]','2025-01-01')")
    source.execute("INSERT INTO finding_decisions VALUES (4,'r','CSR-002','FOLLOW_UP','test','2025-01-01')")
    source.commit()
    with pytest.raises(ValueError, match="384"):
        with db.begin_nested():
            import_rows(path, db.connection())
    assert db.scalar(select(Guideline.id)) is None
    source.execute("UPDATE guideline_chunks SET embedding=?", (json.dumps([1.]*384),))
    source.commit()
    source.close()
    assert sum(import_rows(path, db.connection()).values()) == 4
    assert len(db.get(GuidelineChunk, "c").embedding) == 384
    assert db.scalar(select(FindingDecision.note)) == "test"
    with pytest.raises(ValueError, match="empty"):
        import_rows(path, db.connection())
