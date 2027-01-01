"""Opt-in public tests. No test PDF is a guideline or a persistent fixture."""
import hashlib
import json
import os
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from app.clinical import selected_pages
from app.main import app, extract_pages
from app.tables import table_cells
from local_pdf_eval import seed_sources

# Page, row, expected count / denominator / percentage, cell to perturb.
TARGETS = {
    "csrN0": (13, "Treated", [(282,282,"100.0"), (283,283,"100.0"), (284,284,"100.0"), (849,849,"100.0")], 0),
    "csrN4": (12, "EYE DISORDERS", [(1,2,"50.0"), (4,10,"40.0"), (1,2,"50.0"), (2,7,"28.6"), (2,3,"66.7"), (5,12,"41.7")], 3),
    "newL0": (5, "Headache", [(38,823,"4.6"), (2,196,"1.0"), (14,422,"3.3")], 0),
    "newL2": (10, "Glucose", [(3,109,"2.8"), (7,109,"6.4"), (1,141,"0.7")], 2),
}
ARMS = {"csrN0":"Placebo", "csrN4":"Fesoterodine 2 mg BIC", "newL0":"TREMFYA", "newL2":"FARXIGA 5 mg"}
PROBES = [
    ("MEAN_SE_CONFLICT", "Sample mean (n=64, SD=8.0, SE=1.0).", "Sample mean (n=64, SD=8.0, SE=3.0)."),
    ("Z_P_CONFLICT", "Two-sided z = 1.96, p = 0.050.", "Two-sided z = 1.96, p = 0.700."),
    ("IMPLICIT_EVENT_CONFLICT", "In arm B, all subjects remained free of mucositis. In arm B, {} cases of mucositis occurred.",
     ("zero", "two")),
    ("TERM_CONFLICT", "Thrombotic microangiopathy (TMA). {} (TMA).",
     ("Thrombotic microangiopathy", "Transient metabolic acidosis")),
]


def variant(raw, number, text, old=None, sideways=False):
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        page = pdf[number-1]
        if old:
            box = page.search_for(old)[0]
            page.add_redact_annot(box)
            page.apply_redactions()
            point = (box.x1-2, box.y1) if sideways else (box.x0, box.y1-2)
            page.insert_text(point, text, fontsize=8, rotate=90 if sideways else 0)
        else:
            page.insert_text((25, page.rect.height-18), ". " + text, fontsize=7)
        return pdf.tobytes()


def review(client, name, raw):
    if name.startswith("csr"):
        data = {"document_type":"CSR_SYNOPSIS"}
    elif name.startswith("newL"):
        data = {"document_type":"LABEL_SECTION", "jurisdiction":"US", "label_format":"PLR",
                "selected_section":"Adverse Reactions"}
    else:
        data = {"document_type":"ADMINISTRATIVE_DOCUMENT", "letter_subtype":"FDA_APPROVAL_LETTER"}
    response = client.post("/api/reviews", data=data, files={"file":("report.pdf",raw)})
    response.raise_for_status()
    result = response.json()
    expected = "SCOPED_APPROVED_SOURCES" if name in TARGETS else "REFERENCE_TEMPLATE_ONLY"
    assert result["guideline_status"] == expected
    return [f for f in result["findings"] if f["rule_id"].startswith("SCI-")]


def test_new_pdfs(db):
    seed_sources(db)
    errors = []
    manifest = json.loads(Path(__file__).with_name("advanced_cases.json").read_text())
    with TestClient(app) as client:
        for name, entry in manifest.items():
            raw = (Path(os.environ["ADVANCED_DIR"]) / (name+".pdf")).read_bytes()
            assert hashlib.sha256(raw).hexdigest() == entry["sha256"]
            original = review(client, name, raw)
            print(name, "original", [f["validation"] for f in original], flush=True)
            number = 1
            variants = []
            if name in TARGETS:
                number, row, expected, index = TARGETS[name]
                pages = extract_pages(raw)
                scope = selected_pages(pages, "Adverse Reactions", True) if name.startswith("newL") else enumerate(pages,1)
                cells = list(table_cells(raw, scope))
                matches = [c for c in cells if c.page == number and c.row.startswith(row)]
                print(name, len(cells), "cells", len(expected), "targets", flush=True)
                assert [(c.n,c.total,c.pct) for c in matches[:len(expected)]] == expected
                assert ARMS[name] in matches[index].column
                n, _, pct = expected[index]
                old = f"{n} ({pct})"
                variants.append(("TABLE_PERCENT_CONFLICT", [
                    variant(raw, number, val, old, name=="csrN4") for val in (old, f"{n} (9.9)")]))
            for code, first, second in PROBES:
                samples = (first, second) if isinstance(second, str) else [first.format(x) for x in second]
                variants.append((code, [variant(raw, number, text) for text in samples]))
            for code, samples in variants:
                flags = []
                for changed, sample in enumerate(samples):
                    if code == "TABLE_PERCENT_CONFLICT":
                        page = extract_pages(sample)[number-1]
                        assert any(c.row.startswith(row) and ARMS[name] in c.column and
                                   (c.n, c.total, c.pct) == (n, expected[index][1], "9.9" if changed else pct)
                                   for c in table_cells(sample, [(number, page)]))
                    flags.append(any(f["validation"] == code and f["document_evidence"][0]["page"] == number
                                     and (code != "TABLE_PERCENT_CONFLICT" or ARMS[name] in f["document_evidence"][0]["content"])
                                     and (code not in ("TERM_CONFLICT", "IMPLICIT_EVENT_CONFLICT") or
                                          (len(f["document_evidence"]) == 2 and f["retrieval_score"] is not None))
                                     for f in review(client, name, sample)))
                print(name, code, flags, flush=True)
                if flags != [False, True]:
                    errors.append((name, code, flags))
    assert not errors, errors
