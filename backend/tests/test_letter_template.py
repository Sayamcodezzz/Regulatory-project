from app.letter_template import evaluate_template

def test_company_letter_reference_checks():
    pages = [
        "NDA 123456\nTo: Regulatory Affairs\nDear Reviewer:\n"
        "We submit the application for the drug product and request your review.\n"
        "Purpose of submission: Product filing.",
        "Sincerely,\nJane Smith\nDirector, Regulatory Affairs\n"
        "Enclosures: supporting documents"
    ]
    result = evaluate_template(pages, "COMPANY_COVER_LETTER")
    assert result["status"] == "NEEDS_HUMAN_REVIEW"
    assert result["review_method"] == "REFERENCE_TEMPLATE"
    assert result["guideline_ids"] == []
    assert all(f["human_review_required"] for f in result["findings"])
    assert all(f["reference_template"]["type"] == "LAYOUT_EXAMPLE" for f in result["findings"])
    assert not any(f["rule_id"] == "TPL-009" for f in result["findings"])
    assert any(f["document_evidence"] for f in result["findings"])

def test_missing_elements_are_not_automatically_violations():
    result = evaluate_template(["Hello"], "COMPANY_COVER_LETTER")
    assert all(f["status"] == "NOT_VERIFIABLE" for f in result["findings"])
    assert not any(f["status"] == "FAIL" for f in result["findings"])

def test_fda_approval_is_separate_subtype():
    result = evaluate_template(["NDA 123456\nNDA APPROVAL"], "FDA_APPROVAL_LETTER")
    assert any(f["rule_id"] == "TPL-009" for f in result["findings"])

def test_unknown_subtype_abstains():
    result = evaluate_template(["NDA 123456"], "UNKNOWN")
    assert result["status"] == "NOT_VERIFIABLE"
    assert result["findings"] == []
