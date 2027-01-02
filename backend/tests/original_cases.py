SECTIONS = [
    "Indications and Usage", "Dosage and Administration", "Dosage Forms and Strengths",
    "Contraindications", "Warnings and Precautions", "Adverse Reactions", "Drug Interactions",
    "Use in Specific Populations", "Drug Abuse and Dependence", "Overdosage", "Description",
    "Clinical Pharmacology", "Nonclinical Toxicology", "Clinical Studies", "References",
    "How Supplied/Storage and Handling", "Patient Counseling Information",
]


def first(finding, key="document"):
    return next((e["page"] for e in finding[key + "_evidence"]), None)


def verify_originals(review):
    csr, label = "CSR_SYNOPSIS", "LABEL_SECTION"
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
            assert findings == [content]

    letter = review("letter.pdf", "ADMINISTRATIVE_DOCUMENT", letter_subtype="FDA_APPROVAL_LETTER")
    assert [first(f) for f in letter[:9]] == [1, 1, 1, 1, 1, 8, 9, 8, 9]
    assert not any(f["guideline_evidence"] for f in letter)
    assert all(abs(v) < .1 for v in letter[-1]["layout"]["margin_delta"].values())
