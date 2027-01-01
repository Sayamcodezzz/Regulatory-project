"""Opt-in public PDF test. Original files stay unchanged, variants are memory-only."""
import hashlib
import os
import re
from pathlib import Path

import fitz
from fastapi.testclient import TestClient

from app.main import app
from local_pdf_eval import seed_sources

CASES = [
    ("newcsr_0", 5, "123 patients", "124 patients", "69037e210a6f5ba1975b4b9ab675eff9e5cf412f8fa866e29b8955ab9b8dd694"),
    ("newcsr_1", 2, "1500 subjects were randomly", "1501 subjects were randomly", "8e612f362419112d09b86563fe09fac912df3a9d1baeadf23463fbe731f14028"),
    ("newlabel_0", 3, "is indicated", "is not indicated", "3b08abcec6f93b9eef14119abd3de40b32b4ee45e2e197ef837d7310e3950d4e"),
    ("newlabel_1", 2, "is indicated", "is not indicated", "2a6e875f4cfbf6a6a3338c8ed60c7c2ba15ece50496c70a48b1c00b320ed6eb4"),
    ("newletter2_0", 1, "is approved", "is not approved", "61a41433589dcb3aa0af7515533d26ef103c40361be0479606022ad6af299214"),
    ("newletter2_1", 4, "is approved", "is not approved", "435ff4ddf2f857454de2eedf952da3c9fc097e84ef1c07b4910fb4adca822e81"),
    ("newletter_0", 1, "is approved", "is not approved", "9f932e416d1c7f7723d5ced796b550420ade73b98e400ad71dcaee0043abf19d"),
]


# Paired artificial stress cases. Each introduces one new flag into the same
# page as the source statement, separately from the cross-document edit.
STRESS = [
    ("PERCENT_MISMATCH", "Response was 15 of 75 (20%).", "Response was 15 of 75 (40%)."),
    ("SIGNIFICANCE_CONFLICT", "Statistically significant, p = 0.003 at alpha = 0.01.",
     "Statistically significant, p = 0.03 at alpha = 0.01."),
    ("ABSOLUTE_CLAIM", "The product is not completely safe.", "The product is completely safe."),
    ("REVERSED_INTERVAL", "95% CI 0.42 to 1.34.", "95% CI 1.34 to 0.42."),
    ("CAUSAL_CLAIM", "This observational study does not prove causation.",
     "This observational study proves causation."),
    ("SEMANTIC_CONFLICT", "No deaths occurred. No fatalities were observed.",
     "No deaths occurred. Two fatalities were observed."),
    ("POSSIBLE_CONTRADICTION", "Therapy improved survival in study participants. Therapy improved survival among study participants.",
     "Therapy improved survival in study participants. Therapy did not improve survival among study participants."),
]


def variant(raw, page, old, new, extra=None):
    with fitz.open(stream=raw, filetype="pdf") as pdf:
        text = pdf[page-1].get_text()
        assert old in text
        if extra:
            end = re.compile(r"\.(?=\s|$)").search(text, text.index(old)).end()
            text = text[:end] + " " + extra + " " + text[end:]
        pdf.delete_page(page-1)
        target = pdf.new_page(pno=page-1, width=1500, height=4000)
        target.insert_text((15, 15), "SYNTHETIC TEST ONLY.", fontsize=8)
        target.insert_text((15, 32), text.replace(old, new, 1), fontsize=7)
        return pdf.tobytes()


def evaluate(client, name, raw, reference=None):
    if "csr" in name:
        data = {"document_type": "CSR_SYNOPSIS"}
    elif "label" in name:
        data = {"document_type": "LABEL_SECTION", "jurisdiction": "US", "label_format": "PLR",
                "selected_section": "Indications and Usage"}
    else:
        data = {"document_type": "ADMINISTRATIVE_DOCUMENT", "letter_subtype": "FDA_APPROVAL_LETTER"}
    files = {"file": ("case.pdf", raw)}
    if reference:
        files["supporting_file"] = ("original.pdf", reference)
    response = client.post("/api/reviews", data=data, files=files)
    response.raise_for_status()
    return [f for f in response.json()["findings"] if f["rule_id"].startswith("SCI-")]


def run(client):
    errors = []
    for (name, page, old, new, digest), (issue, clean, altered) in zip(CASES, STRESS, strict=True):
        raw = (Path(os.environ["CLINICAL_PDF_DIR"]) / (name+".pdf")).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == digest
        original = evaluate(client, name, raw)
        control = evaluate(client, name, variant(raw, page, old, old), raw)
        changed = evaluate(client, name, variant(raw, page, old, new), raw)
        code = "VALUE_CONFLICT" if "csr" in name else "CLAIM_CONFLICT"
        def detected(rows):
            return any(f["validation"] == code and f["document_evidence"][0]["page"] == page
                       and f["supporting_evidence"] and f["supporting_evidence"][0]["page"] == page
                       and f["supporting_evidence"][0]["sha256"] == digest for f in rows)
        print(name, "original flags", [f["validation"] for f in original],
              "control", detected(control), "changed", detected(changed), flush=True)
        if detected(control) or not detected(changed):
            errors.append(name)
        clean_flags = evaluate(client, name, variant(raw, page, old, old, clean))
        altered_flags = evaluate(client, name, variant(raw, page, old, old, altered))
        def found(flags):
            return any(f["validation"] == issue and f["document_evidence"][0]["page"] == page for f in flags)
        print(issue, "control", found(clean_flags), "changed", found(altered_flags), flush=True)
        if found(clean_flags) or not found(altered_flags):
            errors.append(issue)
    assert not errors, errors


def test_public_clinical_edits(db):
    seed_sources(db)
    with TestClient(app) as client:
        run(client)
