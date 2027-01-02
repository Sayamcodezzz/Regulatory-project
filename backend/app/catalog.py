"""Pin the supplied references and load their private BGE-small vectors once."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy import select, text, update
from .db import Guideline, GuidelineChunk, SessionLocal

ARCHIVE = Path(__file__).resolve().parents[1] / "catalog" / "RegulaCheck-pgvector.zip"
ARCHIVE_SHA = "e0ad0ad22ead52e73a9bcc21acb341f3a17eec040ef81c655a6299063f6a4c46"
SOURCES = [
    ("047a975b-f18c-5704-8411-6adc6a43f76f", "CSR_SYNOPSIS", "ICH E3", "ICH", "GLOBAL", "1995",
     "032d53bb6d693151b64bdc87aa4cf42b90e096db6e52dad73c2093cd62ffa24d",
     "a9914697bf13827dab832ba4e4271ad86ebd270927e9f9846b6511212ea6b8e5"),
    ("59d2171e-ed3c-56cb-a3c4-113a05297d23", "LABEL_SECTION", "21 CFR 201.56", "FDA", "US", "Supplied excerpts",
     "6267db650e6d912ba70ae6e48eea347871806afdb22fcf90c08abb7684a9e6d6",
     "fedbf74a371d6213648dc846ba4498dfa14ea88afd745dba04f9747844454d21"),
]
FIXED_IDS = {s[1]: s[0] for s in SOURCES}


def digest(rows):
    return sha256(json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()).hexdigest()


def stored_rows(source):
    return sorted((c.page, c.section, c.content, list(map(float, c.embedding))) for c in source.chunks)


def packaged_rows(kind, checksum):
    if not ARCHIVE.exists():
        return None
    with ARCHIVE.open("rb") as stream:
        if sha256(stream.read()).hexdigest() != ARCHIVE_SHA:
            raise ValueError("Unexpected project guideline archive")
        stream.seek(0)
        with ZipFile(stream) as archive:
            rows = json.loads(archive.read(kind + ".json"))
    if digest(rows) != checksum:
        raise ValueError(f"Invalid index for {kind}")
    return rows


def install(db):
    # Serialize first boot across workers. Keep older rows for past citations.
    db.execute(text("SELECT pg_advisory_xact_lock(742830131)"))
    db.execute(update(Guideline).where(Guideline.id.not_in(list(FIXED_IDS.values())),
                                       Guideline.approved.is_(True)).values(approved=False))
    for uid, kind, title, authority, region, version, original, checksum in SOURCES:
        source = db.get(Guideline, uid)
        if not source or digest(stored_rows(source)) != checksum:
            rows = packaged_rows(kind, checksum)
            if not rows:
                # Reuse an identical earlier index only after verifying every chunk and vector.
                prior = db.scalars(select(Guideline).where(Guideline.source_sha256 == original))
                rows = next((v for v in map(stored_rows, prior) if digest(v) == checksum), None)
            if not rows:
                if source:
                    source.approved = False
                db.flush()
                continue
            if not source:
                source = Guideline(id=uid)
                db.add(source)
            source.chunks = [GuidelineChunk(page=p, section=s, content=t, embedding=v)
                             for p, s, t, v in rows]
        source.document_type, source.title, source.authority = kind, title, authority
        source.jurisdiction, source.version = region, version
        source.source_sha256, source.approved = original, True
        db.flush()


def initialize_catalog():
    with SessionLocal.begin() as db:
        install(db)
