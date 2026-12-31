"""Company cover-letter template review based on supplied *layout example*.

The user's COVER WATER PDF is an FDA-issued NDA approval letter, NOT a company-
authored regulatory submission cover letter. This module suggests layout features;
it does not claim that the exemplar establishes any generally applicable rules.
"""
import re

REFERENCE = "COVER WATER (1).pdf"
REFERENCE_PAGES = {
    "header": 1, "recipient": 1, "salutation": 1,
    "body": 1, "section_headings": 1,
    "closing": 8, "signature": 8, "enclosures": 8,
    "footer": 2,
}

def _find(pages: list[str], patterns: tuple[str, ...], *, last: bool = False):
    indices = range(len(pages) - 1, -1, -1) if last else range(len(pages))
    for index in indices:
        for pattern in patterns:
            match = re.search(pattern, pages[index], re.I | re.M)
            if match:
                excerpt = pages[index][max(0,match.start()-70):min(len(pages[index]),match.end()+120)]
                return {"page": index+1, "end": match.end(), "excerpt": " ".join(excerpt.split())}
    return None

def evaluate_template(pages: list[str], subtype: str = "COMPANY_COVER_LETTER") -> dict:
    """A reviewable reference-layout checklist; no document compliance verdict.

    The company subtype borrows form, never FDA identity or approval language.
    """
    if subtype not in ("COMPANY_COVER_LETTER", "FDA_APPROVAL_LETTER"):
        return {"status": "NOT_VERIFIABLE", "findings": [], "guideline_ids": [],
                "warning": "Choose a supported letter subtype before comparing the reference layout."}
    is_fda = subtype == "FDA_APPROVAL_LETTER"
    checks = [
        ("TPL-001", "Document heading and application reference", "header",
         (r"\b(?:NDA|BLA|IND|ANDA)\s*(?:no\.?)?\s*[#: -]?\s*(?:\d{2,3}-\d{3}|\d{4,})", r"\b(?:subject|re|reference|application number)\s*:",)),
        ("TPL-002", "Recipient and organization", "recipient",
         (r"(?m)^\s*(?:attention|attn|to)\s*:", r"\bdear\s+(?:dr\.?|mr\.?|ms\.?|mrs\.?)\s+\w+", r"\b(?:food and drug administration|regulatory affairs|department)\b")),
        ("TPL-003", "Formal salutation", "salutation",
         (r"\bdear\s+[^\n:]{2,80}:", r"\bto whom it may concern\b")),
        ("TPL-004", "Application/product reference in letter body", "body",
         (r"\b(?:new drug application|biologics license application|submission|application)\b",
          r"\b(?:drug product|investigational product|product name)\b")),
        ("TPL-005", "Clear purpose and substantive content", "section_headings",
         (r"\b(?:purpose of (?:the )?(?:submission|letter)|submission summary|enclosed|request for|approval and labeling)\b",
          r"\b(?:approval\s*&\s*labeling|content of labeling|reporting requirements)\b") if is_fda else
         (r"\b(?:purpose of (?:the )?(?:submission|letter)|submission summary|is submitting|we (?:submit|are submitting|request)|please find enclosed|enclosed)\b",)),
        ("TPL-006", "Closing", "closing",
         (r"\b(?:sincerely|respectfully|kind regards|best regards|yours faithfully)\s*,?",)),
        ("TPL-007", "Signatory information", "signature",
         (r"\b(?:director|manager|officer|authorized signatory|regulatory affairs|signature)\b",)),
        ("TPL-008", "Attachments or enclosures, if applicable", "enclosures",
         (r"^[ \t]*(?:(?:enclosure|attachment)(?:s|\(s\))?|enc\.)(?:[ \t]*:|[ \t]*$)",)),
    ]
    if is_fda:
        checks.append(("TPL-009", "FDA-issued reference and page identification", "footer",
                       (r"\breference id\s*:", r"\bU\.S\. Food and Drug Administration\b")))
    findings=[]
    closing = None
    for rule_id, label, ref_part, patterns in checks:
        search_pages = pages
        if ref_part == "signature" and closing:
            # A recipient or point of contact may also have a regulatory title.
            i = closing["page"] - 1
            search_pages = [""] * i + [pages[i][closing["end"]:]] + pages[i+1:]
        evidence = _find(search_pages, patterns, last=ref_part in ("closing","signature","enclosures","footer"))
        if ref_part == "closing":
            closing = evidence
        findings.append({
            "rule_id":rule_id, "section":label,
            "status":"NEEDS_HUMAN_REVIEW" if evidence else "NOT_VERIFIABLE",
            "message":("Possible matching element detected. Check actual wording, formatting and placement."
                       if evidence else "Not detected by text matching. Human verification required; not automatically a defect."),
            "document_evidence":[{"page":evidence["page"],"content":evidence["excerpt"]}] if evidence else [],
            "guideline_evidence":[],
            "reference_template":{"name":REFERENCE,"page":REFERENCE_PAGES[ref_part],"type":"LAYOUT_EXAMPLE"},
            "human_review_required":True,
        })
    return {
        "status":"NEEDS_HUMAN_REVIEW","findings":findings,"guideline_ids":[],
        "template_name":REFERENCE,"review_method":"REFERENCE_TEMPLATE",
        "warning":("Company correspondence compared with the *layout* of the supplied FDA example. "
                   "Do not reproduce FDA identity, government signatures or approval claims. "
                   "This is not a legal guideline or certification."
                   if not is_fda else
                   "FDA-issued approval letter format comparison only. Approval content and "
                   "conditional sections must be checked by a qualified reviewer."),
    }
