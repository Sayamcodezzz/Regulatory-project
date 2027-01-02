"""Run explicitly with pytest -s against local, checksum-verified public PDFs."""
import hashlib
import json
import os
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from app.main import app
from original_cases import SECTIONS, first
from local_pdf_eval import seed_sources


def load_case(row):
    raw = (Path(os.environ["PUBLIC_PDF_DIR"]) / (row["id"] + ".pdf")).read_bytes()
    if hashlib.sha256(raw).hexdigest() != row["sha256"]:
        raise ValueError("Unexpected PDF version for " + row["id"])
    if "extract_page" in row:
        i = row["extract_page"] - 1
        with fitz.open(stream=raw, filetype="pdf") as source, fitz.open() as letter:
            letter.insert_pdf(source, from_page=i, to_page=i)
            raw = letter.tobytes(garbage=4, deflate=True)
    return raw


def test_public_page_selection(db):
    seed_sources(db)
    rows = json.loads(Path(__file__).with_name("public_cases.json").read_text())
    with TestClient(app) as client:
        for split in ("dev", "holdout", "final"):
            correct = total = present = located = absent = abstained = 0
            for row in rows:
                if row["split"] != split:
                    continue
                raw = load_case(row)

                def review(kind, **kwargs):
                    response = client.post("/api/reviews", files={"file": ("case.pdf", raw)},
                                           data={"document_type": kind, **kwargs})
                    response.raise_for_status()
                    return response.json()["findings"]

                if row["type"] == "label":
                    findings = [next(f for f in review("LABEL_SECTION", jurisdiction="US", label_format="PLR",
                                       selected_section=s) if f["rule_id"] == "LBL-002") for s in SECTIONS]
                elif row["type"] == "csr":
                    findings = review("CSR_SYNOPSIS")
                else:
                    subtype = "COMPANY_COVER_LETTER" if row["type"] == "company" else "FDA_APPROVAL_LETTER"
                    findings = review("ADMINISTRATIVE_DOCUMENT", letter_subtype=subtype)
                    assert not any(f["guideline_evidence"] for f in findings)
                actual = [first(f) for f in findings if f["rule_id"] != "LAYOUT-001"]
                targets = row["pages"]
                errors = []
                for i, target in enumerate(targets):
                    total += 1
                    present += target is not None
                    absent += target is None
                    if i < len(actual) and actual[i] == target:
                        correct += 1
                        located += target is not None
                        abstained += target is None
                    else:
                        errors.append(i + 1)
                print(row["id"], "mismatched fields", errors)
            print(split, f"correct {correct}/{total}, located {located}/{present}, absent {abstained}/{absent}")
            assert total == (35 if split == "final" else 78)
