import fitz
import pytest

from app import clinical, rag
from app.tables import extract_rows


@pytest.fixture(autouse=True)
def vectors(monkeypatch):
    monkeypatch.setattr(rag, "encode", lambda texts: [[1.0] for _ in texts])


@pytest.mark.parametrize("text,code", [
    ("n=100, SD=5.0, SE=0.9.", "MEAN_SE_CONFLICT"),
    ("Two-sided z=-2.58, p=0.5.", "Z_P_CONFLICT"),
    ("Thrombotic microangiopathy (TMA). Transient metabolic acidosis (TMA).", "TERM_CONFLICT"),
    ("In arm A, all participants remained free of rash. In arm A, one patient had rash.", "IMPLICIT_EVENT_CONFLICT"),
])
def test_flags(text, code):
    issues, _ = clinical.assess([text], "CSR_SYNOPSIS")
    assert [f["validation"] for f in issues] == [code]
    assert issues[0]["human_review_required"] and not issues[0]["guideline_evidence"]


@pytest.mark.parametrize("text", [
    "n=100, SD=5.0, SEM=0.5.",
    "n=4, SD=1.2, SE=0.62.",
    "Adjusted estimate with n=100, SD=5, SE=3.",
    "n=10, n=20, SD=5, SE=3.",
    "Two-sided z=-1.96, p=0.05.",
    "One-sided z=1.96, p=0.2.",
    "Two-sided z=1.96, p<0.06.",
    "In arm A, no subjects had rash. In arm B, two cases of rash occurred.",
    "In arm A at week 1, no patients had rash. In arm A at week 2, two patients had rash.",
    "In arm A, no patients had rash. In arm A, two patients had severe rash.",
    "Thrombotic microangiopathy (TMA). In arm A, no patients had TMA. In arm A, zero cases of thrombotic microangiopathy occurred.",
])
def test_abstentions(text):
    assert not clinical.assess([text], "CSR_SYNOPSIS")[0]


def test_document_local_alias_and_support():
    support = {"pages":["In cohort X, two patients experienced thrombotic microangiopathy."],
               "filename":"study.pdf", "sha256":"x"*64}
    pages = ["Thrombotic microangiopathy (TMA).", "In cohort X, all subjects remained free of TMA."]
    issues, _ = clinical.assess(pages, "CSR_SYNOPSIS", support=support)
    assert issues[0]["validation"] == "IMPLICIT_EVENT_CONFLICT"
    assert issues[0]["document_evidence"][0]["page"] == 2
    assert issues[0]["supporting_evidence"][0]["filename"] == "study.pdf"
    assert not clinical.assess(pages[1:], "CSR_SYNOPSIS", support=support)[0]


def test_table_and_narrative():
    with fitz.open() as doc:
        page = doc.new_page()
        page.insert_text((50,40), "In arm A, all subjects remained free of rash.")
        for x, y, text in [(200,80,"Arm A"), (200,95,"N=50"), (200,110,"n (%)"),
                           (40,125,"Rash"), (200,125,"2 (4.0)"), (40,140,"Pain"), (200,140,"5 (40.0)")]:
            page.insert_text((x,y), text)
        issues, warnings = clinical.assess([page.get_text()], "CSR_SYNOPSIS", raw=doc.tobytes())
    assert [i["validation"] for i in issues] == ["TABLE_PERCENT_CONFLICT","IMPLICIT_EVENT_CONFLICT"]
    assert "Arm A" in issues[0]["document_evidence"][0]["content"]
    assert "2 aligned" in warnings[0]


def test_ambiguous_and_stale_columns():
    rows = [(10, [(200,"N=20"),(225,"N=21")]), (20, [(200,"n (%)")]),
            (30, [(10,"Pain"), (213,"3 (10)")]), (100, [(10,"Rash"),(200,"3 (10)")])]
    assert not list(extract_rows(rows, 1))


def test_compound_definition_ignores_leading_connectors():
    pages = ["Events and diabetic ketoacidosis (DKA).", "Risk of diabetic ketoacidosis (DKA)."]
    assert not clinical.assess(pages, "CSR_SYNOPSIS")[0]


def test_table_excludes_adjacent_label_section():
    with fitz.open() as doc:
        p = doc.new_page()
        p.insert_text((40,50), "6 ADVERSE REACTIONS\nNarrative.\n7 DRUG INTERACTIONS")
        for x,y,t in [(200,110,"N=20"),(200,125,"n (%)"),(40,140,"Pain"),(200,140,"5 (60.0)")]:
            p.insert_text((x,y), t)
        pages, raw = [p.get_text()], doc.tobytes()
    assert clinical.assess(pages, "CSR_SYNOPSIS", raw=raw)[0]
    assert not clinical.assess(pages, "LABEL_SECTION", section="Adverse Reactions", label_format="PLR", raw=raw)[0]


def test_distinguish_stop_from_submission_and_approval():
    pages = ["The trial was stopped in March 2019.", "The study was terminated in March 2019.",
             "The study was stopped based on approval in May 2020."]
    assert not clinical.assess(pages, "CSR_SYNOPSIS")[0]
    issues, _ = clinical.assess(pages + ["The trial was discontinued in July 2019."], "CSR_SYNOPSIS")
    assert [i["validation"] for i in issues] == ["TERMINATION_DATE_CONFLICT"]


def test_intensity_total_and_partial_breakdown():
    text = "For all 12 events, with mild intensity in 3 vs. 2 events and moderate intensity in 4 vs. 1 events."
    assert not clinical.assess([text], "CSR_SYNOPSIS")[0]
    issues, _ = clinical.assess([text.replace("12","9")], "CSR_SYNOPSIS")
    assert issues[0]["validation"] == "EVENT_INTENSITY_CONFLICT"
