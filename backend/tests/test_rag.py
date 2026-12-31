from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from app.db import Base, Guideline, GuidelineChunk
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

def test_scoped_guideline_retrieval(monkeypatch):
    monkeypatch.setattr(rag,"encode",fake_encode)
    engine=create_engine("sqlite://",connect_args={"check_same_thread":False},poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as db:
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
