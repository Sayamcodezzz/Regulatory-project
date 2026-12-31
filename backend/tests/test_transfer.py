import fitz
from fastapi.testclient import TestClient
from app.grounding import check_text, patterns_for
from app.main import app
from app.letter_template import evaluate_template


def test_alternate_title_and_disposition():
    for heading in ("Title of the study", "Protocol Title"):
        assert check_text([heading + ": Example"], patterns_for("CSR-002", ""))[0] == "TEXT_LOCATED"
    pages = ["Participants were randomized at enrollment.", "Participant Disposition and Demography:\n123 enrolled"]
    assert check_text(pages, patterns_for("CSR-005", ""))[1][0]["page"] == 2


def test_contents_continuation_and_split_number():
    pages = ["FULL PRESCRIBING INFORMATION: CONTENTS*", "14 CLINICAL STUDIES\n15 REFERENCES",
             "FULL PRESCRIBING INFORMATION\n1 INDICATIONS AND USAGE", "14\nCLINICAL STUDIES\nDetails"]
    result = check_text(pages, patterns_for("LBL-002", "Clinical Studies"), label=True, plr=True)
    assert result[1][0]["page"] == 4


def test_letter_signatory_follows_closing():
    findings = evaluate_template(["Director, Regulatory Affairs\nNDA 12-345\nThe firm is submitting an amendment.",
                                  "Sincerely,\nA. Smith\nManager\nEnclosure"])["findings"]
    assert [findings[i]["document_evidence"][0]["page"] for i in (0, 4, 6, 7)] == [1, 1, 2, 2]


def test_scanned_letter_is_marked_and_does_not_use_guidelines(monkeypatch):
    monkeypatch.setattr("app.main.read_scanned_letter", lambda raw: ["Dear Reviewer:\nWe submit this application."])
    with fitz.open() as doc, TestClient(app) as client:
        doc.new_page()
        response = client.post("/api/reviews", data={"document_type": "ADMINISTRATIVE_DOCUMENT"},
                               files={"file": ("scan.pdf", doc.tobytes())}).json()
        assert "OCR" in response["warning"]
        assert response["findings"][2]["document_evidence"][0]["extraction"] == "OCR"
        assert all(not f["guideline_evidence"] for f in response["findings"])


def test_numbered_synopsis_outline_is_not_a_field_value():
    pages = ["1. \nTitle of Study\n2. \nObjectives\n3. \nMethodology\n4. \nStatistical methods\n\nObjectives:\nMeasure outcomes.",
             "Title of Study\nExample trial"]
    assert check_text(pages, patterns_for("CSR-002", ""))[1][0]["page"] == 2
    assert check_text(pages, patterns_for("CSR-003", ""))[1][0]["content"].startswith("Objectives:")
    assert check_text(pages, patterns_for("CSR-004", ""))[0] == "NO_TEXT_MATCH"


def test_optional_plural_enclosure():
    result = evaluate_template(["Sincerely,\nManager\nENCLOSURE(S):\nDocumentation"])
    assert result["findings"][7]["document_evidence"]
