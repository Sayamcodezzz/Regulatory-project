"""Opt-in, private fixture benchmark. Run only against a disposable *_test database."""
import os
from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app, extract_pages
from app.rag import ingest


SECTIONS = [
    "Indications and Usage", "Dosage and Administration", "Dosage Forms and Strengths",
    "Contraindications", "Warnings and Precautions", "Adverse Reactions", "Drug Interactions",
    "Use in Specific Populations", "Drug Abuse and Dependence", "Overdosage", "Description",
    "Clinical Pharmacology", "Nonclinical Toxicology", "Clinical Studies", "References",
    "How Supplied/Storage and Handling", "Patient Counseling Information",
]


def first(finding, key="document"):
    return next((e["page"] for e in finding[key + "_evidence"]), None)


def seed_sources(db):
    root = Path(os.environ["EVAL_DIR"])
    csr, label = "CSR_SYNOPSIS", "LABEL_SECTION"
    e3 = (root / "e3.pdf").read_bytes()
    excerpts = [(root / f"ocr{i}.txt").read_text(encoding="utf-8") for i in range(1, 8)]
    for kind, authority, title, jurisdiction, raw, pages in [
        (csr, "ICH", "ICH E3", "GLOBAL", e3, extract_pages(e3)),
        (label, "FDA", "21 CFR 201.56 screenshots", "US", "\n".join(excerpts).encode(), excerpts),
    ]:
        source = ingest(db, title=title, authority=authority, jurisdiction=jurisdiction,
                        document_type=kind, version="local-eval", raw=raw, pages=pages)
        # Temporary evaluation scope only. The fixture rolls back all rows.
        source.approved = True
        db.commit()



def test_private_pdf_citations(db):
    seed_sources(db)
    root = Path(os.environ["EVAL_DIR"])
    csr, label = "CSR_SYNOPSIS", "LABEL_SECTION"
    with TestClient(app) as client:
        def review(filename, kind, **options):
            result = client.post("/api/reviews", data={"document_type": kind, **options},
                                 files={"file": (filename, (root / filename).read_bytes())})
            assert result.status_code == 200
            return result.json()["findings"]

        for filename, expected in [
            ("csr-a.pdf", [1, 1, 3, 9, 9, 16, 18, 20, 3]),
            ("csr-b.pdf", [1, 1, 1, 2, 2, 5, 7, 8, 4]),
        ]:
            result = review(filename, csr)
            findings = [f for f in result if f["rule_id"].startswith("CSR-")]
            if filename == "csr-b.pdf":
                checks = {f["validation"]: [e["page"] for e in f["document_evidence"]]
                          for f in result if f["rule_id"].startswith("SCI-")}
                assert checks["EVENT_INTENSITY_CONFLICT"] == [8]
                assert sorted(checks["TERMINATION_DATE_CONFLICT"]) in ([2,5], [2,8])
            assert [first(f) for f in findings] == expected
            assert [first(f, "guideline") for f in findings] == [38]*5 + [39]*4

        targets = [3, 3, 6, 6, 6, 7, 10, 10, None, 13, 13, 14, 18, 19, None, 19, 19]
        for i, (section, target) in enumerate(zip(SECTIONS, targets, strict=True)):
            findings = review("label.pdf", label, jurisdiction="US", label_format="PLR",
                              selected_section=section)
            content = next(f for f in findings if f["rule_id"] == "LBL-002")
            assert first(content) == target
            assert first(content, "guideline") == (3 if i < 7 else 7)
            if target is None:
                assert content["validation"] == "NO_TEXT_MATCH"

        letter = review("letter.pdf", "ADMINISTRATIVE_DOCUMENT", letter_subtype="FDA_APPROVAL_LETTER")
        assert [first(f) for f in letter[:9]] == [1, 1, 1, 1, 1, 8, 9, 8, 9]
        assert not any(f["guideline_evidence"] for f in letter)
        assert all(abs(v) < .1 for v in letter[-1]["layout"]["margin_delta"].values())
