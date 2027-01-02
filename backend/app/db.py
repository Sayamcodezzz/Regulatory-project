"""Postgres/pgvector persistence. PostgreSQL with psycopg 3 is required."""
import os
from pathlib import Path
from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, create_engine, text
from sqlalchemy.engine import URL, make_url
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker
from pgvector.sqlalchemy import Vector
from .embeddings import DIMENSIONS

def database_url():
    if os.getenv("DATABASE_URL"):
        url = make_url(os.environ["DATABASE_URL"])
        if url.get_backend_name() != "postgresql":
            raise ValueError("DATABASE_URL must point to PostgreSQL with pgvector")
        return url.set(drivername="postgresql+psycopg")
    password = os.getenv("POSTGRES_PASSWORD")
    if not password and os.getenv("POSTGRES_PASSWORD_FILE"):
        password = Path(os.environ["POSTGRES_PASSWORD_FILE"]).read_text().strip()
    return URL.create(
        "postgresql+psycopg", username=os.getenv("POSTGRES_USER", "regulacheck"),
        password=password, host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")), database=os.getenv("POSTGRES_DB", "regulacheck"),
    )


engine = create_engine(database_url(), pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase):
    pass

def uid():
    return str(uuid4())

def utcnow():
    return datetime.now(timezone.utc)

class Guideline(Base):
    __tablename__ = "guidelines"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    title: Mapped[str] = mapped_column(String(300))
    authority: Mapped[str] = mapped_column(String(100))
    jurisdiction: Mapped[str] = mapped_column(String(50))
    document_type: Mapped[str] = mapped_column(String(50), index=True)
    version: Mapped[str] = mapped_column(String(80))
    source_sha256: Mapped[str] = mapped_column(String(64))
    approved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    chunks: Mapped[list["GuidelineChunk"]] = relationship(back_populates="guideline", cascade="all, delete-orphan")

class GuidelineChunk(Base):
    __tablename__ = "guideline_chunks"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    guideline_id: Mapped[str] = mapped_column(ForeignKey("guidelines.id"), index=True)
    page: Mapped[int] = mapped_column(Integer)
    section: Mapped[str] = mapped_column(String(200), default="")
    content: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float]] = mapped_column(Vector(DIMENSIONS))
    guideline: Mapped[Guideline] = relationship(back_populates="chunks")

class Review(Base):
    __tablename__ = "reviews"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=uid)
    document_type: Mapped[str] = mapped_column(String(50))
    filename: Mapped[str] = mapped_column(String(255))
    file_sha256: Mapped[str] = mapped_column(String(64))
    page_count: Mapped[int] = mapped_column(Integer)
    guideline_ids: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(50), default="NEEDS_HUMAN_REVIEW")
    findings: Mapped[list] = mapped_column(JSON, default=list)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

def init_db():
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        Base.metadata.create_all(conn)

def get_db():
    with SessionLocal(info={"fixed_catalog": True}) as session:
        yield session


class FindingDecision(Base):
    __tablename__ = "finding_decisions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id"), index=True)
    rule_id: Mapped[str] = mapped_column(String(50))
    decision: Mapped[str] = mapped_column(String(30))
    note: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ReviewExport(Base):
    """Optional for reviews created before PDF exports were available."""
    __tablename__ = "review_exports"
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), primary_key=True)
    token_digest: Mapped[str] = mapped_column(String(64))
    warning: Mapped[str] = mapped_column(Text)
    scope: Mapped[str] = mapped_column(Text)


class CatalogBuild(Base):
    """Checksum of a locally built index, including the stored pgvector values."""
    __tablename__ = "catalog_builds"
    guideline_id: Mapped[str] = mapped_column(ForeignKey("guidelines.id", ondelete="CASCADE"), primary_key=True)
    checksum: Mapped[str] = mapped_column(String(64))
