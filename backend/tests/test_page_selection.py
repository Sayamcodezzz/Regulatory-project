import fitz
from fastapi.testclient import TestClient

from app.grounding import check_text, patterns_for
from app.main import app
from app import rag


def test_general_conclusions_before_prose_and_subgroup_mentions():
    pages = ["No firm conclusions can be drawn.", "Efficacy conclusions: Pending",
             "Conclusions\nThe trial stopped early."]
    status, evidence, _ = check_text(pages, patterns_for("CSR-008", ""))
    assert status == "TEXT_LOCATED"
    assert evidence[0]["page"] == 3


def test_explicit_participant_field_and_next_line():
    pages = ["Participants were enrolled.", "Number of patients (planned and analysed):\nPlanned: 150"]
    status, evidence, _ = check_text(pages, patterns_for("CSR-005", ""))
    assert status == "TEXT_LOCATED"
    assert evidence[0]["page"] == 2


def test_empty_field_does_not_use_next_field_as_value():
    assert check_text(["Objectives:\nMethodology: Example"], patterns_for("CSR-003", ""))[0] == "CHECK_VALUE"


def test_numbered_label_ignores_index_mentions_and_table_columns():
    pages = ["HIGHLIGHTS OF PRESCRIBING INFORMATION\nADVERSE REACTIONS\nCommon events",
             "FULL PRESCRIBING INFORMATION: CONTENTS*\n6 ADVERSE REACTIONS",
             "FULL PRESCRIBING INFORMATION\n4 CONTRAINDICATIONS\nSee Adverse Reactions (6).",
             "Adverse Reactions\nTreatment group"]
    patterns = patterns_for("LBL-002", "6 Adverse Reactions")
    assert check_text(pages, patterns, label=True, plr=True)[0] == "NO_TEXT_MATCH"
    pages.append("6 ADVERSE REACTIONS\n6.1 Clinical trial experience\n7 DRUG INTERACTIONS\nOther text")
    status, evidence, _ = check_text(pages, patterns, label=True, plr=True)
    assert status == "TEXT_LOCATED"
    assert evidence[0]["page"] == 5
    assert "Other text" not in evidence[0]["content"]


def test_standalone_label_excerpt_remains_supported():
    candidate = check_text(["Warnings and Precautions: Monitoring"],
                           patterns_for("LBL-002", "Warnings and Precautions"), label=True, plr=True)
    assert candidate[0] == "TEXT_LOCATED"


def test_annex_priority_over_table_of_contents(db, monkeypatch):
    monkeypatch.setattr(rag, "encode", lambda texts: [[1.] + [0.]*383 for _ in texts])
    source = rag.ingest(db, title="ICH E3", authority="ICH", jurisdiction="GLOBAL",
                        document_type="CSR_SYNOPSIS", version="test", raw=b"fixture",
                        pages=["Table of contents: study objectives",
                               "Annex I Name of Sponsor/Company: Objectives:"])
    source.approved = True
    db.commit()
    hits = rag.retrieve_guidelines(db, "CSR_SYNOPSIS", "GLOBAL", "study objectives", review_scope=True)
    assert hits[0]["page"] == 2


def test_partial_scan_warns_without_rejecting_whole_letter():
    with fitz.open() as doc, TestClient(app) as client:
        doc.new_page().insert_text((40,40), "Dear Reviewer:")
        doc.new_page()
        result = client.post("/api/reviews", data={"document_type":"ADMINISTRATIVE_DOCUMENT"},
                             files={"file":("example.pdf", doc.tobytes())}).json()
        assert "pages 2" in result["warning"]
        assert result["findings"]


def test_split_next_heading_and_packaging_are_outside_selected_section():
    from app.clinical import selected_pages
    pages = ["6 ADVERSE REACTIONS\nNausea.\n7\nDRUG INTERACTIONS\nOther text"]
    result = check_text(pages, patterns_for("LBL-002", "Adverse Reactions"), label=True, plr=True)
    assert "Other text" not in result[1][0]["content"]
    assert selected_pages(pages, "Adverse Reactions", True)[0][1].strip().endswith("Nausea.")
    pages = ["17 PATIENT COUNSELING INFORMATION\nInstructions", "Continued.",
             "LOT XXX\nEXP YYYY-MM-DD\nSN XXXXXX\nGTIN 1234", "Carton"]
    assert selected_pages(pages, "Patient Counseling Information", True) == list(enumerate(pages[:2], 1))


def test_detached_plr_numbers_require_structural_context():
    from app.clinical import selected_pages
    pages = ["1\nFULL PRESCRIBING INFORMATION\nINDICATIONS AND USAGE\nExample\n2 DOSAGE AND ADMINISTRATION\nDetails",
             "8\nContinuation of preceding section.\nUSE IN SPECIFIC POPULATIONS\n8.1\nPregnancy\nDetails",
             "ADVERSE REACTIONS\nTreatment group"]
    assert selected_pages(pages, "Indications and Usage", True)[0][0] == 1
    assert selected_pages(pages, "Use in Specific Populations", True)[0][0] == 2
    assert "Pregnancy" not in selected_pages(pages, "Dosage and Administration", True)[-1][1]
    assert selected_pages(pages, "Adverse Reactions", True) == []
    split = ["6 \nADVERSE REACTIONS\n6.1 Clinical trials\nExample"]
    assert selected_pages(split, "Adverse Reactions", True) == [(1, split[0])]
