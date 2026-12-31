"""Nonbinding ICH E3 Annex I evidence prompts, pending expert approval.

These are not an exhaustive or formally approved compliance checklist.
A 'PRESENT' result means only that relevant text was detected.
"""
from dataclasses import dataclass
import re

@dataclass(frozen=True)
class Rule:
    code: str
    label: str
    section: str
    patterns: tuple[str, ...]

CSR_RULES = (
    Rule("CSR-001", "Sponsor/company", "ICH E3 Annex I", (r"\bsponsor\b", r"\bcompany\b")),
    Rule("CSR-002", "Study title", "ICH E3 Annex I", (r"\b(?:study|protocol) title\b", r"\btitle of (?:the )?study\b")),
    Rule("CSR-003", "Study objective(s)", "ICH E3 Annex I", (r"\bobjectives?\b",)),
    Rule("CSR-004", "Study methodology", "ICH E3 Annex I", (r"\bmethodology\b", r"\bstudy design\b")),
    Rule("CSR-005", "Patient/participant numbers", "ICH E3 Annex I", (r"\bnumber of (patients|subjects|participants)\b", r"\b(?:participant|subject|patient)s? disposition(?: and demography)?\b", r"\bparticipants? (were )?(randomi[sz]ed|enrolled)\b")),
    Rule("CSR-006", "Efficacy results", "ICH E3 Annex I", (r"\befficacy results\b", r"\bprimary efficacy\b")),
    Rule("CSR-007", "Safety results", "ICH E3 Annex I", (r"\bsafety results\b", r"\bsafety evaluation\b")),
    Rule("CSR-008", "Conclusions", "ICH E3 Annex I", (r"\bconclusions?\b",)),
    Rule("CSR-009", "Statistical methods", "ICH E3 Annex I", (r"\bstatistical methods\b", r"\bstatistical analysis\b")),
)

def find_evidence(pages: list[str], rule: Rule) -> dict:
    for page_num, page in enumerate(pages, 1):
        for pattern in rule.patterns:
            match = re.search(pattern, page, flags=re.IGNORECASE)
            if match:
                start = max(0, match.start()-90)
                end = min(len(page), match.end()+180)
                return {"page": page_num, "excerpt": page[start:end].replace("\n", " ").strip()}
    return {}

def evaluate(document_type: str, pages: list[str]) -> list[dict]:
    if document_type != "CSR_SYNOPSIS":
        return []
    findings = []
    for rule in CSR_RULES:
        evidence = find_evidence(pages, rule)
        findings.append({
            "rule_id": rule.code, "section": rule.label, "guideline": "ICH E3",
            "source_section": rule.section,
            "status": "PRESENT" if evidence else "NOT_FOUND",
            "evidence": evidence or None,
            "message": ("Possible section evidence found; quality has not been assessed."
                        if evidence else "No matching text found; manual verification required."),
            "human_review_required": True,
        })
    return findings
