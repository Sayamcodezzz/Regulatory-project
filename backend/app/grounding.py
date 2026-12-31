"""Conservative text checks. Similarity alone never establishes coverage."""
import re

from .rules import CSR_RULES


def patterns_for(code, section):
    if code.startswith("CSR-"):
        return next(rule.patterns for rule in CSR_RULES if rule.code == code)
    words = section[:100].split()
    return (r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)",)


def matches(text, patterns):
    return any(re.search(p, text, re.I) for p in patterns)


def applicable(hit, code, patterns, label_format):
    text = hit["content"]
    if code.startswith("CSR-"):
        return matches(text, patterns)
    # Avoid grounding a format-specific check in the opposite regulation.
    other = r"201\.(?:80\b|56\s*\(e\))" if label_format == "PLR" else r"201\.(?:57\b|56\s*\(d\))"
    if re.search(other, text, re.I):
        return False
    if code == "LBL-001":
        return bool(re.search(r"accurate|scientific information|201\.56\s*\(a\)", text, re.I))
    if code == "LBL-003":
        return bool(re.search(r"headings?|subsections?|format", text, re.I))
    return matches(text, patterns)


def check_text(pages, patterns):
    """Check all pages for a populated field, keeping a literal page excerpt."""
    partial = []
    for number, page in enumerate(pages, 1):
        for match in re.finditer("|".join(patterns), page, re.I):
            tail = page[match.end():match.end()+220].lstrip(" \t:.-")
            value = tail.split("\n", 1)[0].strip()
            excerpt = page[max(0, match.start()-55):match.end()+220]
            evidence = [{"page": number, "content": excerpt}]
            if value and re.search(r"\w", value) and not re.fullmatch(
                    r"(?:TBD|TODO|N/?A|pending|not provided|to be determined)[. ]*", value, re.I):
                return "TEXT_LOCATED", evidence, "Matching text has same-line content. Verify its meaning and completeness."
            if not partial:
                partial = evidence
    if partial:
        return "CHECK_VALUE", partial, "Check for an empty field, placeholder or content on the next line."
    return "NO_TEXT_MATCH", [], "No matching wording in selectable text. Check alternative wording and scanned pages."
