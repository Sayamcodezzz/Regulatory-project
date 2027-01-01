"""Review-local terminology and implied event polarity. No external glossary."""
import re
from collections import defaultdict

LONG = r"[A-Za-z][A-Za-z-]*(?: [A-Za-z][A-Za-z-]*){1,7}"
DEFINITION = re.compile(rf"\b({LONG}) \(([A-Z]{{2,8}})\)")
SCOPE = r"(?:arm|cohort|group) [\w-]+(?: at (?:day|week|month) \d+)?"
EVENT = re.compile(
    rf"\bIn ({SCOPE}), (?:"
    r"(no|zero|0|[1-9]\d*|one|two|three) (?:participants?|patients?|subjects?) "
    r"(?:developed|experienced|had) ([\w -]{2,90})|"
    r"(all) (?:participants|patients|subjects) remained free of ([\w -]{2,90})|"
    r"(no|zero|0|[1-9]\d*|one|two|three) cases? of ([\w -]{2,90}) (?:occurred|were reported|was reported)"
    r")[.!?]?$", re.I)


def definitions(text):
    for m in DEFINITION.finditer(text):
        words, short = m[1].split(), m[2]
        # Prefer a complete initialism, allowing additional letters within
        # compound words only if no exact initialism was found.
        fallback = None
        for i in range(len(words)-1, -1, -1):
            phrase = words[i:]
            significant = [w.lower() for w in phrase if w.lower() not in {"of", "the", "and", "in"}]
            initials = "".join(w[0] for w in significant)
            if initials.upper() == short:
                yield short, " ".join(phrase).lower()
                break
            if not fallback and len(significant) >= 2 and len(short) == len(initials)+1:
                for j, word in enumerate(significant):
                    if short[j+1].lower() in word[1:] and short[:j+1]+short[j+2:] == initials.upper():
                        fallback = " ".join(phrase).lower()
        else:
            if fallback:
                yield short, fallback


def expand(term, glossary):
    meanings = glossary.get(term.upper(), set())
    if len(meanings) > 1:
        return None
    return next(iter(meanings), term.lower())


def implications(primary, sources, cells, claim):
    glossary = defaultdict(set)
    for supporting, passages in [(False, primary), (True, sources)]:
        for page, text in passages:
            for short, meaning in definitions(text):
                glossary[short].add(meaning)
                yield claim("definition", short, meaning, text, page, supporting)
    scopes = set()
    for supporting, passages in [(False, primary), (True, sources)]:
        for page, text in passages:
            m = EVENT.search(text)
            if not m:
                continue
            quantity = (m[2] or m[4] or m[6]).lower()
            term = expand(m[3] or m[5] or m[7], glossary)
            if not term:
                continue
            scope = m[1].lower() + " / " + term
            scopes.add(scope)
            value = "absent" if quantity in {"0", "no", "zero", "all"} else "present"
            yield claim("event", scope, value, text, page, supporting)
    for cell in cells:
        term = expand(cell.row, glossary)
        scope = cell.column.lower() + " / " + str(term)
        if term and scope in scopes and not cell.conflict():
            yield claim("event", scope, "present" if cell.n else "absent",
                        cell.evidence()["content"], cell.page)
