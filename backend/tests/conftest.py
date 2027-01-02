"""Use a dedicated PostgreSQL test database and roll back each test."""
import os

import pytest
from sqlalchemy.engine import make_url

url = os.environ.get("TEST_DATABASE_URL", "")
if not url or not (make_url(url).database or "").endswith("_test"):
    raise pytest.UsageError("Set TEST_DATABASE_URL to a dedicated PostgreSQL database ending in _test")
os.environ["DATABASE_URL"] = url
os.environ.pop("GEMINI_API_KEY", None)

from app.db import SessionLocal, engine, get_db, init_db
from app.main import app


@pytest.fixture(scope="session")
def schema():
    init_db()


@pytest.fixture
def db(schema):
    with engine.connect() as conn:
        transaction = conn.begin()
        try:
            with SessionLocal(bind=conn, join_transaction_mode="create_savepoint") as session:
                yield session
        finally:
            transaction.rollback()


@pytest.fixture(autouse=True)
def api_session(db, monkeypatch):
    # Synthetic unit fixtures and opt-in benchmarks install their own sources.
    monkeypatch.setattr("app.main.initialize_catalog", lambda: None)
    app.dependency_overrides[get_db] = lambda: db
    try:
        yield
    finally:
        app.dependency_overrides.pop(get_db, None)
