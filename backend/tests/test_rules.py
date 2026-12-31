from app.rules import evaluate

def test_csr_matches_sections():
    findings = evaluate("CSR_SYNOPSIS", ["Study Title: Example\nObjectives: Explore efficacy.\nStatistical methods were applied."])
    statuses = {f["rule_id"]: f["status"] for f in findings}
    assert statuses["CSR-002"] == "PRESENT"
    assert statuses["CSR-003"] == "PRESENT"
    assert statuses["CSR-007"] == "NOT_FOUND"
    assert all(f["human_review_required"] for f in findings)

def test_guideline_isolation():
    assert evaluate("LABEL_SECTION", ["Study Title: Example"]) == []
    assert evaluate("ADMINISTRATIVE_DOCUMENT", ["Study Title: Example"]) == []
