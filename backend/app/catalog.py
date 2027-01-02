"""Load the fixed references from pgvector, an optional offline bundle, or pinned sources."""
from hashlib import sha256
import json
from pathlib import Path
from zipfile import ZipFile

from sqlalchemy import select, text, update
from .db import CatalogBuild, Guideline, GuidelineChunk, SessionLocal
from . import bootstrap, rag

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


def rebuild(kind):
    pieces = bootstrap.fixed_chunks(kind)
    text = [(p["page"], p["section"], p["content"]) for p in pieces]
    if digest(sorted(text)) != bootstrap.PUBLIC[kind][2]:
        raise ValueError(f"Extracted {kind} pages differ from the pinned project scope")
    vectors = rag.encode([p["content"] for p in pieces])
    return [(*entry, vector) for entry, vector in zip(text, vectors, strict=True)]


def install(db, *, online=True):
    # Both sources become visible together. Never activate an arbitrary legacy source.
    db.execute(text("SELECT pg_advisory_xact_lock(742830131)"))
    db.execute(update(Guideline).where(Guideline.id.not_in(list(FIXED_IDS.values())),
                                       Guideline.approved.is_(True)).values(approved=False))
    for uid, kind, title, authority, region, version, original, checksum in SOURCES:
        source = db.get(Guideline, uid)
        build = db.get(CatalogBuild, uid)
        current = stored_rows(source) if source else []
        indexed = digest(current)
        local = bool(build and build.checksum == indexed and
                     digest([r[:3] for r in current]) == bootstrap.PUBLIC[kind][2])
        rebuilt = False
        if indexed != checksum and not local:
            rows = packaged_rows(kind, checksum)
            if not rows:
                prior = db.scalars(select(Guideline).where(Guideline.source_sha256 == original))
                rows = next((v for v in map(stored_rows, prior) if digest(v) == checksum), None)
            if not rows and online:
                rows = rebuild(kind)
                local = rebuilt = True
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
        source.source_sha256 = bootstrap.PUBLIC[kind][1] if local else original
        source.approved = True
        db.flush()
        if rebuilt:
            # Hash the persisted float32 values, not the model's Python floats.
            db.expire(source, ["chunks"])
            db.merge(CatalogBuild(guideline_id=uid, checksum=digest(stored_rows(source))))
            db.flush()


def initialize_catalog():
    with SessionLocal.begin() as db:
        install(db)
