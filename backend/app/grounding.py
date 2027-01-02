"""Conservative text checks. Similarity alone never establishes coverage."""
import re

from .rules import CSR_RULES


def patterns_for(code, section):
    if code.startswith("CSR-"):
        return next(rule.patterns for rule in CSR_RULES if rule.code == code)
    name = re.sub(r"^\d+(?:\.\d+)*[.)]?\s+(?=\S)", "", section.strip())
    words = name[:100].split()
    return (r"(?<!\w)" + r"\s+".join(map(re.escape, words)) + r"(?!\w)",)


def matches(text, patterns):
    return any(re.search(p, text, re.I) for p in patterns)


def numbered_heading(text, patterns):
    return any(re.search(r"(?<![\d.])\d{1,2}\s+" + pattern, text, re.I) for pattern in patterns)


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


_PLACEHOLDER = re.compile(r"(?:TBD|TODO|N/?A|pending|not provided|to be determined)[. ]*", re.I)
_FRONT = re.compile(r"(?im)^[ \t]*(?:highlights of prescribing information|full prescribing information\s*:\s*contents)")
_BODY = re.compile(r"(?im)^[ \t]*full prescribing information[ \t]*$")
# Some PDFs extract the section number at the top of the page, far
# from its title. Accept detached capitals only at the body opening
# or directly before a first numbered subsection.
PLR_HEADING = re.compile(
    r"(?m)^[ \t]*(?:\d{1,2}[.)]?(?:[ \t]+|[ \t]*\n[ \t]*)[A-Z][A-Z /,&-]{3,}[ \t]*$"
    r"|[A-Z][A-Z /,&-]{3,}[ \t]*$(?=\s*\d{1,2}\.1\b))"
)


def without_outline(page):
    """Drop dense runs of consecutive numbered titles, preserving adjacent body text."""
    items = list(re.finditer(r"(?m)^[ \t]*(\d{1,2})[.)][ \t]*(?:\n[ \t]*)?[A-Za-z][^\n]{1,125}$", page))
    if len(items) < 4:
        return page
    start = 0
    end = 0
    keep = []
    for i in range(1, len(items) + 1):
        prev = items[i-1]
        if (i < len(items) and int(items[i][1]) == int(prev[1]) + 1
                and not page[prev.end():items[i].start()].strip()):
            continue
        if i - start >= 4:
            keep.append(page[end:items[start].start()])
            end = prev.end()
        start = i
    return "\n".join(keep + [page[end:]])


def check_text(pages, patterns, *, label=False, plr=False):
    """Prefer explicit fields over prose, cross-references and table-of-contents entries."""
    if not label:
        pages = [without_outline(page) for page in pages]
    phrase = "(?:" + "|".join(patterns) + ")"
    if label:
        # A table column can repeat a heading verbatim. Full numbered labels
        # need a section number; standalone excerpts may have no numbering.
        require_number = plr and any(_BODY.search(p) for p in pages) and any(PLR_HEADING.search(p) for p in pages)
        prefix = r"(?:\d+(?:\.\d+)*[.)]?[ \t]*(?:\n[ \t]*)?)"
        prefix += "?"
        heading = re.compile(r"(?im)^[ \t]*" + prefix + phrase +
                             r"[ \t]*(?::[ \t]*|(?=$))")
    else:
        heading = re.compile(
            r"(?im)^[ \t]*(?:\d+(?:\.\d+)*[.)]?[ \t]+)?(?:name of |(?:primary and secondary )?study |primary |secondary |overall |objectives?, endpoints?, and )?"
            + phrase + r"(?:/company)?(?:[ \t]*\([^)\n]{1,65}\))?"
            r"(?: and endpoints)?(?:,[ \t]*endpoints?,?[ \t]+and[ \t]+statistical methods)?[ \t]*(?::[ \t]*|(?=$))")
    # Contents can span multiple pages. Begin at the body marker when present.
    start = next((i for i, p in enumerate(pages, 1) if _BODY.search(p)), 1) if label else 1
    candidates = []
    for number, page in enumerate(pages, 1):
        if number < start:
            continue
        if label and _FRONT.search(page):
            body = _BODY.search(page)
            if not body:
                continue
            page = page[body.end():]
        for m in heading.finditer(page):
            if label and require_number and not m.group().lstrip()[0].isdigit():
                before = page[:m.start()].rstrip()
                opens_body = _BODY.fullmatch(before.split("\n")[-1])
                if not m.group().isupper() or not (opens_body or PLR_HEADING.match(page, m.start())):
                    continue
            tail = page[m.end():m.end()+450]
            if label:
                tail = PLR_HEADING.split(tail, maxsplit=1)[0]
            lines = [line.strip(" \t•\uf0b7-") for line in tail.splitlines()]
            value = next((line for line in lines if line), "")
            if value.lower() in ("planned:", "analysed:", "analyzed:", "enrolled:"):
                value = next((line for line in lines[lines.index(value)+1:] if line), "")
            another_field = any(re.match(p + r"\s*:", value, re.I)
                                for rule in CSR_RULES for p in rule.patterns)
            populated = bool(re.search(r"\w", value) and not _PLACEHOLDER.fullmatch(value)
                             and not another_field and not value.endswith(":"))
            candidates.append((populated, number, (m.group() + tail).strip()))
    if candidates:
        populated, number, content = max(candidates, key=lambda c: c[0])
        evidence = [{"page": number, "content": content}]
        if populated:
            return "TEXT_LOCATED", evidence, "Heading and nearby text located. Verify the content against the source."
        return "CHECK_VALUE", evidence, "Check the heading for an empty field, placeholder or page break."
    if not label:
        for number, page in enumerate(pages, 1):
            match = re.search(phrase, page, re.I)
            if match:
                excerpt = page[max(0, match.start()-65):match.end()+250]
                return "CHECK_VALUE", [{"page": number, "content": excerpt}], "Mention only. Verify the actual field."
    return "NO_TEXT_MATCH", [], "No matching heading located. Check alternate wording and image-only pages."
