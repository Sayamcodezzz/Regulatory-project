"""Opt-in import from the former local SQLite schema into an empty PostgreSQL DB."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import sqlite3

from sqlalchemy import select, text

from .db import Guideline, GuidelineChunk, Review, FindingDecision, engine, init_db
from .layout import REFERENCE_HASH

TABLES = (Guideline, GuidelineChunk, Review, FindingDecision)


def decode(model, row):
    data = dict(row)
    stamp = datetime.fromisoformat(data["created_at"]) if "created_at" in data else None
    if stamp is not None:
        data["created_at"] = stamp if stamp.tzinfo else stamp.replace(tzinfo=timezone.utc)
    if model is Guideline:
        if data["approved"] not in (0, 1):
            raise ValueError("Invalid approval flag")
        data["approved"] = bool(data["approved"])
        if data["source_sha256"] == REFERENCE_HASH or data["document_type"] == "ADMINISTRATIVE_DOCUMENT":
            data["approved"] = False
    if model is GuidelineChunk:
        vector = json.loads(data["embedding"])
        if (not isinstance(vector, list) or len(vector) != 384 or
                not all(type(n) in (float, int) and math.isfinite(n) for n in vector)
                or not any(vector)):
            raise ValueError("Expected a finite nonzero 384-dimensional embedding")
        data["embedding"] = vector
    if model is Review:
        for field in ("guideline_ids", "findings"):
            data[field] = json.loads(data[field])
            if not isinstance(data[field], list):
                raise ValueError("Invalid review data")
    if model is FindingDecision:
        # Use the target identity sequence while preserving decision order.
        data.pop("id")
    return data


def import_rows(path, conn):
    counts = {}
    conn.execute(text("LOCK TABLE guidelines, guideline_chunks, reviews, finding_decisions IN SHARE ROW EXCLUSIVE MODE"))
    for model in TABLES:
        if conn.scalar(select(model.id).limit(1)) is not None:
            raise ValueError("Import requires an empty target database")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as source:
        source.row_factory = sqlite3.Row
        source.execute("BEGIN")
        names = {r[0] for r in source.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for model in TABLES:
            table = model.__table__
            if model is FindingDecision and table.name not in names:
                continue
            if table.name not in names:
                raise ValueError("Missing legacy table " + table.name)
            cursor = source.execute(f'SELECT * FROM "{table.name}" ORDER BY id')
            if {d[0] for d in cursor.description} != set(table.columns.keys()):
                raise ValueError("Unexpected legacy schema for " + table.name)
            counts[table.name] = 0
            while batch := cursor.fetchmany(100):
                conn.execute(table.insert(), [decode(model, r) for r in batch])
                counts[table.name] += len(batch)
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    init_db()
    with engine.begin() as conn:
        counts = import_rows(args.source, conn)
        if not args.apply:
            conn.rollback()
    print("Imported" if args.apply else "Validated only, rows rolled back", counts)


if __name__ == "__main__":
    main()
