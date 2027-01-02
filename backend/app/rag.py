"""Section-aware PDF extraction, locally generated embeddings and scoped hybrid retrieval."""
import hashlib
import re
from .embeddings import encode

from sqlalchemy import select
from sqlalchemy.orm import Session

from .db import Guideline, GuidelineChunk
from .layout import REFERENCE_HASH


WORD_PATTERN = re.compile(r"[a-z0-9]{3,}", flags=re.I)

def chunk_pages(pages: list[str], max_words: int = 210, overlap: int = 35) -> list[dict]:
    """Bounded, overlapping per-page chunks; page provenance always preserved."""
    chunks = []
    for page_no, page in enumerate(pages, 1):
        words = page.split()
        if not words:
            continue
        step = max_words - overlap
        for start in range(0, len(words), step):
            subset = words[start:start + max_words]
            if not subset:
                continue
            text = " ".join(subset)
            headings = re.findall(r"(?m)^(?:\d+(?:\.\d+)*\s+)?[A-Z][A-Z\s-]{5,}$", page)
            chunks.append({"page": page_no, "section": headings[0][:200] if headings else "", "content": text})
            if start + max_words >= len(words):
                break
    return chunks

def ingest(session: Session, *, title: str, authority: str, jurisdiction: str,
           document_type: str, version: str, raw: bytes, pages: list[str]) -> Guideline:
    source_hash = hashlib.sha256(raw).hexdigest()
    same = session.scalar(select(Guideline).where(
        Guideline.document_type == document_type,
        Guideline.jurisdiction == jurisdiction,
        Guideline.title == title,
        Guideline.version == version,
    ))
    if same:
        raise ValueError("Guideline title/version already exists for this type and jurisdiction.")
    pieces = chunk_pages(pages)
    if not pieces:
        raise ValueError("PDF does not contain extractable guideline text.")
    vectors = encode([item["content"] for item in pieces])
    guideline = Guideline(title=title, authority=authority, jurisdiction=jurisdiction,
                          document_type=document_type, version=version, source_sha256=source_hash)
    guideline.chunks = [GuidelineChunk(**piece, embedding=vector) for piece, vector in zip(pieces, vectors, strict=True)]
    session.add(guideline)
    session.commit()
    session.refresh(guideline)
    return guideline

def token_overlap(query: str, passage: str) -> float:
    q = set(WORD_PATTERN.findall(query.lower()))
    p = set(WORD_PATTERN.findall(passage.lower()))
    return len(q & p) / len(q) if q else 0.0

def rank_document_evidence(query: str, pieces: list[dict], limit: int = 3) -> list[dict]:
    if not pieces:
        return []
    vectors = encode([query] + [p["content"] for p in pieces])
    q = vectors[0]
    scored = []
    for piece, embedding in zip(pieces, vectors[1:]):
        cosine = sum(a*b for a, b in zip(q, embedding))
        score = (0.8 * cosine) + (0.2 * token_overlap(query, piece["content"]))
        scored.append((score, piece))
    scored.sort(key=lambda x: x[0], reverse=True)
    return [{**item, "score": round(float(score), 4)} for score, item in scored[:limit] if score >= 0.20]

def retrieve_guidelines(session: Session, document_type: str, jurisdiction: str,
                        query: str, limit: int = 4, *, review_scope=False) -> list[dict]:
    """Strict document type, jurisdiction and approved-source filtering before vector search."""
    scope = (Guideline.document_type == document_type, Guideline.jurisdiction == jurisdiction, Guideline.approved.is_(True))
    if session.info.get("fixed_catalog"):
        from .catalog import FIXED_IDS
        scope += (Guideline.id == FIXED_IDS.get(document_type),)
    if review_scope:
        from sqlalchemy import func
        scope += (Guideline.source_sha256 != REFERENCE_HASH,)
        authority = func.upper(func.trim(Guideline.authority))
        if document_type == "CSR_SYNOPSIS":
            scope += (authority == "ICH", Guideline.title.op("~*")(r"(^|[^a-z0-9]|ich)E[ -]*3([^0-9]|$)"))
        elif document_type == "LABEL_SECTION":
            scope += (authority.in_(["FDA", "US FDA", "U.S. FDA"]),)
        else:
            return []
    # Avoid loading/downloading the embedding model when no applicable source exists.
    if session.scalar(select(Guideline.id).where(*scope).limit(1)) is None:
        return []
    vector = encode([query])[0]
    distance = GuidelineChunk.embedding.cosine_distance(vector)
    # Keep synopsis forms in the candidate set even when narrative paragraphs
    # have higher semantic similarity to the question.
    synopsis = review_scope and document_type == "CSR_SYNOPSIS"
    annex_pattern = r"annex (i|1)( cont[.]?)? name of sponsor"
    priority = GuidelineChunk.content.op("~*")(annex_pattern).desc()
    ordering = [priority, distance] if synopsis else [distance]
    rows = session.execute(
        select(GuidelineChunk, Guideline, distance.label("distance"))
        .join(Guideline)
        .where(*scope)
        .order_by(*ordering, GuidelineChunk.id)
        .limit(max(limit * 5, 12))
    ).all()
    candidates = [(chunk, guideline, 1-float(dist)) for chunk, guideline, dist in rows
                  if dist is not None and 0 <= dist <= 2]
    scored = [
        (0.8 * sim + 0.2 * token_overlap(query, c.content), c, g)
        for c, g, sim in candidates
    ]
    scored.sort(key=lambda row: (
        synopsis and bool(re.search(annex_pattern, row[1].content, re.I)), row[0]
    ), reverse=True)
    return [{
        "chunk_id": c.id, "guideline_id": g.id, "title": g.title,
        "authority": g.authority, "source_sha256": g.source_sha256, "version": g.version, "page": c.page, "section": c.section,
        "content": c.content, "score": round(float(score), 4),
    } for score, c, g in scored[:limit] if score > 0.20]
