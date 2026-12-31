from app.db import Guideline, GuidelineChunk
from app import rag
from app.reviewer import review_document

def fake_encode(texts):
    vectors=[]
    for t in texts:
        v=[0.0]*384
        for i,w in enumerate(("study","sponsor","safety","labeling","description","methodology")): v[i]=float(w in t.lower())
        v[6]=.1
        size=sum(x*x for x in v)**.5
        vectors.append([x/size for x in v])
    return vectors

def test_scoped_guideline_retrieval(monkeypatch, db):
    monkeypatch.setattr(rag,"encode",fake_encode)
    items=[]
    for kind,approved,jurisdiction in (("CSR_SYNOPSIS",True,"GLOBAL"),("LABEL_SECTION",True,"US"),("CSR_SYNOPSIS",False,"GLOBAL")):
        g=Guideline(title=kind+str(approved),version="1",authority="test",document_type=kind,jurisdiction=jurisdiction,source_sha256="f"*64,approved=approved)
        g.chunks=[GuidelineChunk(page=1,section="Study",content="Study sponsor and methodology",embedding=fake_encode(["Study sponsor and methodology"])[0])]
        db.add(g);items.append(g)
    db.commit()
    hits=rag.retrieve_guidelines(db,"CSR_SYNOPSIS","GLOBAL","study sponsor")
    assert len(hits)==1
    assert hits[0]["guideline_id"]==items[0].id
    assert not rag.retrieve_guidelines(db,"CSR_SYNOPSIS","US","study sponsor")
    assert review_document(db,"LABEL_SECTION","US",["A label"],label_format="UNKNOWN",selected_section="Warnings")["status"]=="NOT_VERIFIABLE"

def test_chunks_track_pages():
    x=rag.chunk_pages(["one two three four","five six seven"],max_words=3,overlap=1)
    assert [p["page"] for p in x]==[1,1,2]


def test_pgvector_cosine_ranking_and_persistence(db, monkeypatch):
    from sqlalchemy import text

    assert db.scalar(text("SELECT extversion FROM pg_extension WHERE extname = 'vector'"))
    # Identical lexical overlap, different vector directions.
    vectors = {"query": [1., 0.], "near": [.8, .6], "far": [.6, .8], "opposite": [-1., 0.]}
    monkeypatch.setattr(rag, "encode", lambda texts: [vectors[t] + [0.]*382 for t in texts])
    source = rag.ingest(db, title="ICH E3", authority="ICH", jurisdiction="GLOBAL",
                        document_type="CSR_SYNOPSIS", version="1", raw=b"sample",
                        pages=["far", "opposite", "near"])
    source.approved = True
    db.commit()
    db.expire_all()
    assert db.scalar(text("SELECT min(vector_dims(embedding)) FROM guideline_chunks WHERE guideline_id=:id"),
                     {"id": source.id}) == 384
    hits = rag.retrieve_guidelines(db, "CSR_SYNOPSIS", "GLOBAL", "query", review_scope=True)
    assert [(hit["page"], hit["score"]) for hit in hits] == [(3, .64), (1, .48)]
