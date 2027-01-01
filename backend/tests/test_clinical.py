import fitz
import pytest
from fastapi.testclient import TestClient

from app import clinical, rag
from app.embeddings import EmbeddingError
from app.main import app


@pytest.fixture(autouse=True)
def vectors(monkeypatch):
    monkeypatch.setattr(rag, "encode", lambda texts: [[1.] + [0.]*383 for _ in texts])


@pytest.mark.parametrize("statement,code", [
    ("Response in 22 of 40 patients (40%).", "PERCENT_MISMATCH"),
    ("Response 30% (14/40).", "PERCENT_MISMATCH"),
    ("Response in 12/10 (120%).", "INVALID_PROPORTION"),
    ("A p-value = 1.2 was reported.", "INVALID_P"),
    ("HR = 0.8 (95% CI 1.2 to 0.4).", "REVERSED_INTERVAL"),
    ("HR = 1.5 (95% CI 0.4, 0.8).", "ESTIMATE_OUTSIDE_INTERVAL"),
    ("Statistically significant at alpha = 0.05 (p = 0.21).", "SIGNIFICANCE_CONFLICT"),
    ("Not statistically significant at alpha = 0.01 (p = 0.001).", "SIGNIFICANCE_CONFLICT"),
    ("The therapy guarantees a cure.", "ABSOLUTE_CLAIM"),
    ("This observational study proves that the treatment causes remission.", "CAUSAL_CLAIM"),
])
def test_scientific_flags(statement, code):
    issues, _ = clinical.assess(["Title", statement], "CSR_SYNOPSIS")
    assert [i["validation"] for i in issues] == [code]
    assert issues[0]["document_evidence"][0]["page"] == 2
    assert issues[0]["human_review_required"]


@pytest.mark.parametrize("pages", [
    ["1/3 (33.3%) of subjects.", "13 of 17 (76%)."],
    ["Statistically significant (p = 0.12)."],
    ["The treatment is not completely safe."],
    ["Dose: 1 mg daily.", "Dose: 1000 mcg daily."],
    ["Risk increased in arm A.", "Risk decreased in arm B."],
    ["The primary endpoint was met at week 4.", "The primary endpoint was not met at week 8."],
    ["50 subjects were screened.", "30 subjects were treated."],
    ["No serious adverse events occurred.", "Three deaths were reported."],
])
def test_compatible_or_insufficient(pages):
    assert not clinical.assess(pages, "CSR_SYNOPSIS")[0]


@pytest.mark.parametrize("a,b,code", [
    ("Dose: 1 mg daily.", "Dose: 1 g daily.", "VALUE_CONFLICT"),
    ("100 subjects were randomized.", "120 patients were randomly assigned.", "VALUE_CONFLICT"),
    ("No deaths occurred.", "Three deaths were reported.", "SEMANTIC_CONFLICT"),
    ("The primary endpoint was met.", "The primary outcome was not achieved.", "SEMANTIC_CONFLICT"),
])
def test_retrieved_pairs(a, b, code):
    issues, _ = clinical.assess([a,b], "CSR_SYNOPSIS")
    assert [f["validation"] for f in issues] == [code]
    assert {x["page"] for x in issues[0]["document_evidence"]} == {1,2}


def test_selected_label_isolation():
    text = "1 INDICATIONS AND USAGE\nStudy summary.\n2 DOSAGE AND ADMINISTRATION\n11/10 (110%)."
    assert not clinical.assess([text], "LABEL_SECTION", section="Indications and Usage", label_format="PLR")[0]


def test_retrieval_failure_preserves_arithmetic(monkeypatch):
    def missing(texts):
        raise EmbeddingError("unavailable")
    monkeypatch.setattr(rag, "encode", missing)
    issues, warnings = clinical.assess(["1/4 (50%).", "Dose: 1 mg.", "Dose: 2 mg."], "CSR_SYNOPSIS")
    assert [f["validation"] for f in issues] == ["PERCENT_MISMATCH"]
    assert any("skipped" in m for m in warnings)


def pdf(text):
    with fitz.open() as doc:
        doc.new_page().insert_text((50, 50), text)
        return doc.tobytes()


def test_reference_is_local_and_reviewable(monkeypatch):
    monkeypatch.setenv("ADMIN_API_TOKEN", "secret")
    with TestClient(app) as client:
        body = {"document_type":"ADMINISTRATIVE_DOCUMENT"}
        raw = pdf("Drug X is indicated for condition Y.")
        files = {"file":("letter.pdf", raw), "supporting_file":("ref.pdf",raw)}
        assert client.post("/api/reviews", data=body, files=files).status_code == 422
        files["supporting_file"] = ("ref.pdf", pdf("Drug X is not indicated for condition Y."))
        r = client.post("/api/reviews", data=body, files=files).json()
        f = r["findings"][-1]
        assert f["validation"] == "CLAIM_CONFLICT"
        assert not f["guideline_evidence"]
        assert f["supporting_evidence"][0]["filename"] == "ref.pdf"
        assert not client.get("/api/guidelines").json()
        saved = client.get("/api/reviews/"+r["id"], headers={"x-admin-token":"secret"}).json()
        assert saved["findings"][-1]["supporting_evidence"] == f["supporting_evidence"]
