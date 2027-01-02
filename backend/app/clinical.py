"""Local clinical evidence retrieval. No report or supporting text leaves this module for generation."""
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
import re

from . import rag, inference
from .embeddings import EmbeddingError
from .grounding import PLR_HEADING, check_text, patterns_for
from .numerical import COUNT, VALUE, numerical_checks, statistical_checks, intensity_checks
from .tables import table_cells
from .concepts import implications


@dataclass(frozen=True)
class Claim:
    kind: str
    scope: str
    value: str | tuple[str, bool]
    text: str
    page: int
    supporting: bool = False

    def evidence(self):
        return {"page": self.page, "content": self.text}


# Normalize only explicit opposing predicates. Remaining qualifiers (arm, population,
# time point, comparator and endpoint) must agree before a conflict is reported.
POLARITY = [
    ("benefit", r"\b(?P<neg>did not |failed to |does not )?(?:reduce[ds]?|lower(?:ed|s)?|improve[ds]?|decrease[ds]?)\b"),
    ("endpoint", r"\b(?:was|were|is|has been)\s+(?P<neg>not )?(?:met|achieved|reached)\b"),
    ("endpoint", r"\b(?P<neg>failed to |did not )(?:reach|achieve|meet)\b"),
    ("significance", r"\b(?P<neg>not |no |non[- ]?)?statistically significant\b"),
    ("indication", r"\b(?:is|are) (?P<neg>not )?indicated\b"),
    ("recommendation", r"\b(?:is|are) (?P<neg>not )?recommended\b"),
    ("contraindication", r"\b(?:is|are) (?P<neg>not )?contraindicated\b"),
    ("approval", r"\b(?:is|was|has been) (?P<neg>not )?approved\b"),
    ("established", r"\b(?:has|have) (?P<neg>not )?been established\b"),
    ("direction", r"\b(?:increased|rose|(?P<neg>decreased|fell|declined))\b"),
    ("safety", r"\b(?:(?P<neg>no |zero |0 )|(?:[1-9]\d*|one|two|three) )?(?:serious adverse events?|deaths?|fatalit(?:y|ies)) (?:were reported|was reported|occurred|were observed|was observed)\b"),
]
PREDICATES = [(kind, re.compile(expr, re.I)) for kind, expr in POLARITY]
DOSE = re.compile(rf"\b(?:recommended |starting |daily |initial |maximum )?dos(?:e|age)\b"
                  rf"[^.;:]{{0,65}}?(?: is | was | of |: )(?P<num>{VALUE})\s*(?P<unit>mcg|µg|mg|g)\b", re.I)
TOTAL = re.compile(rf"\b(?P<num>{COUNT}) (?P<group>patients|participants|subjects) were "
                   r"(?P<stage>randomi[sz]ed|randomly assigned|enrolled|screened|treated)\b", re.I)
EVENT = re.compile(r"\b(?:serious adverse events?|deaths?|fatalit(?:y|ies))\b", re.I)
DIVISOR = {"µg": 1, "mcg": 1, "mg": 1000, "g": 1000000}
STOP_DATE = re.compile(
    r"\b(?:study|trial) was (?:prematurely )?(?:stopped|terminated|discontinued)"
    r"(?: prematurely)?(?: as a whole)?(?: by the sponsor)? in "
    r"(January|February|March|April|May|June|July|August|September|October|November|December) "
    r"((?:19|20)\d{2})\b", re.I)
LIMIT = 40


def canonical(text):
    text = re.sub(r"^(?:\d+[.]? )?(?:indications and usage|dosage and administration|results|conclusions?)[: ]+", "", text, flags=re.I)
    text = re.sub(r"\b(?:a total of|the)\b", " ", text, flags=re.I)
    text = re.sub(r"\b(?:primary outcome|primary end point)\b", "primary endpoint", text, flags=re.I)
    text = re.sub(r"\bat (week|day|month) (\d+)\b", r"\1 \2", text, flags=re.I)
    text = re.sub(r"\b(?:subjects|patients)\b", "participants", text.lower())
    text = re.sub(r"\b(?:randomly assigned|randomised)\b", "randomized", text)
    text = re.sub(r"\b(?:fatalities)\b", "deaths", text)
    return " ".join(re.findall(r"[\w]+|[<>=/%+-]", text))


def claims(text, page, supporting):
    def make(kind, start, end, value):
        key = canonical(text[:start] + " predicate " + text[end:])
        return Claim(kind, key, value, text, page, supporting)

    for match in STOP_DATE.finditer(text):
        yield Claim("termination", "study termination month", f"{match[1].title()} {match[2]}", text, page, supporting)
    for kind, regex in PREDICATES:
        for m in regex.finditer(text):
            if kind == "endpoint" and not re.search(r"\b(?:end ?points?|outcomes?|objectives?)\b", text, re.I):
                continue
            if kind == "benefit" and not re.search(r"\b(?:risk|mortality|incidence|response|survival|symptoms|pain|hospitalization)\b", text, re.I):
                continue
            if kind == "direction" and not re.search(r"\b(?:risk|mortality|incidence|rate|survival)\b", text, re.I):
                continue
            if kind == "safety":
                term = "serious adverse events" if EVENT.search(m[0])[0].lower().startswith("serious") else "deaths"
                yield make(kind, m.start(), m.end(), (term, not m["neg"]))
            else:
                yield make(kind, m.start(), m.end(), "negative" if m["neg"] else "positive")
    for m in TOTAL.finditer(text):
        yield make("count", *m.span("num"), m["num"].replace(",", ""))
    for m in DOSE.finditer(text):
        mcg = Decimal(m["num"]) * DIVISOR[m["unit"].lower()]
        yield make("dose", m.start("num"), m.end("unit"), f"{mcg.normalize():f} mcg")


def selected_pages(pages, section, plr):
    """Isolate the selected label section; never treat a cross-reference as its heading."""
    _, found, _ = check_text(pages, patterns_for("LBL-002", section), label=True, plr=plr)
    if not found:
        return []
    i = found[0]["page"] - 1
    start = pages[i].find(found[0]["content"])
    if start < 0:
        return []
    result = []
    boundary = PLR_HEADING if plr else re.compile(r"(?m)^[A-Z][A-Z /,&-]{4,}$")
    for n in range(i, len(pages)):
        page = pages[n][start:] if n == i else pages[n]
        # Packaging artwork may follow the last prescribing section.
        if plr and n > i and re.match(r"\s*LOT\b", page, re.I) and re.search(
                r"\bEXP\b.{0,120}\bGTIN\b", page[:240], re.I | re.S):
            break
        # Skip both lines of the opening heading when its number stands alone.
        opening = boundary.match(page) if n == i else None
        offset = opening.end() if opening else (1 if n == i else 0)
        stop = boundary.search(page, offset)
        result.append((n+1, page[:stop.start()] if stop else page))
        if stop:
            break
    return result


def sentences(numbered):
    for page, raw in numbered:
        # Preserve page attribution. Avoid parsing a decimal as a sentence break.
        for block in re.split(r"\n[ \t]*\n|(?<![vV][sS]\.)(?<=[.!?;])\s+", raw):
            clean = " ".join(block.split())
            for offset in range(0, len(clean), 650):
                sentence = clean[offset:offset+650]
                if sentence:
                    yield page, sentence


def compatible(a, b):
    if a.scope != b.scope or a.value == b.value:
        return False
    return a.kind != "safety" or a.value[0] == b.value[0]


QUALIFIERS = re.compile(
    r"\b(?:adults?|children|pediatric|elderly|female|male|women|men|placebo|"
    r"baseline|adjusted|unadjusted|primary|secondary|overall|subgroup|"
    r"(?:arm|cohort|group|trial|study|week|month|day|year) [a-z0-9]+)\b|\d+(?:\.\d+)?", re.I)


def comparable(a, b):
    if a.kind in ("count", "dose", "safety", "event", "definition") or len(a.text) > 400 or len(b.text) > 400:
        return False
    def qualifiers(c):
        return set(QUALIFIERS.findall(c.scope))
    if qualifiers(a) != qualifiers(b):
        return False
    left, right = set(a.scope.split()), set(b.scope.split())
    common = left & right - {"predicate", "of", "was", "is", "in", "for", "at", "to", "and"}
    return len(common) >= 2 and len(left & right) / len(left | right) >= .42


def compare(primary, support, warnings):
    """Retrieve same-predicate passages with BGE, then verify polarity and measurement scope."""
    groups = defaultdict(list)
    for c in primary + support:
        groups[c.kind].append(c)
    pairs = []
    for c in primary:
        candidates = [x for x in groups[c.kind] if x != c and x.value != c.value
                      and (compatible(c, x) or comparable(c, x))]
        if candidates:
            pairs.append((c, candidates))
    if not pairs:
        return
    texts = list(dict.fromkeys(x.text for c, pool in pairs for x in [c, *pool]))
    vectors = dict(zip(texts, rag.encode(texts), strict=True))
    seen = set()
    remaining = 20
    compared = set()
    for c, candidates in pairs:
        def score(x):
            cosine = sum(a*b for a, b in zip(vectors[c.text], vectors[x.text]))
            return .8 * cosine + .2 * rag.token_overlap(c.text, x.text)
        ranked = sorted(((score(x), x) for x in candidates), key=lambda pair: pair[0], reverse=True)
        for rank, (similarity, other) in enumerate(ranked):
            if (similarity < .45 and c.kind not in {"event", "definition", "termination"}) or c.text == other.text:
                continue
            direct = compatible(c, other)
            if not direct:
                pair = frozenset((c.text, other.text))
                if (rank >= 3 or similarity < .65 or pair in compared or not comparable(c, other)):
                    continue
                if remaining <= 0:
                    if remaining == 0:
                        warnings.append("Semantic comparison limit reached. Check remaining claims manually.")
                        remaining -= 1
                    continue
                remaining -= 1
                compared.add(pair)
                try:
                    if not inference.contradiction(other.text, c.text):
                        continue
                except Exception:
                    remaining = -1
                    warnings.append("Local inference unavailable. Only explicit conflicts were checked.")
                    continue
            key = (c.kind, c.scope, frozenset((c.value, other.value)))
            if key in seen:
                continue
            seen.add(key)
            numeric = c.kind in ("dose", "count")
            code = "VALUE_CONFLICT" if numeric else "CLAIM_CONFLICT" if other.supporting else "SEMANTIC_CONFLICT"
            if c.kind == "termination":
                code = "TERMINATION_DATE_CONFLICT"
            elif c.kind == "event":
                code = "IMPLICIT_EVENT_CONFLICT"
            elif c.kind == "definition":
                code = "TERM_CONFLICT"
            if not direct:
                code = "POSSIBLE_CONTRADICTION"
            values = f" ({c.value} vs {other.value})" if numeric else ""
            message = (f"The retrieved passages may disagree on {c.kind}{values}. "
                       "Check the population, timing, product and source version before acting.")
            if c.kind == "termination":
                message = (f"Study termination dates differ ({c.value} and {other.value}). "
                           "Check whether the dates refer to the same study and milestone.")
            elif c.kind == "definition":
                message = f"{c.scope} has competing expansions ({c.value} and {other.value}). Verify local definitions."
            elif c.kind == "event":
                message = f"Possible zero versus nonzero event conflict for {c.scope}. Verify time windows and denominators."
            yield code, message, c, other, round(similarity, 4)
            break


def assess(pages, document_type, *, section="", label_format="UNKNOWN", support=None, raw=None):
    numbered = list(enumerate(pages, 1))
    if document_type == "LABEL_SECTION":
        numbered = selected_pages(pages, section, label_format == "PLR") if section else []
    issues, primary, refs = [], [], []
    seen = set()
    warnings, cells = [], []
    if raw:
        try:
            from itertools import islice
            cells = list(islice(table_cells(raw, numbered), 5001))
            if len(cells) > 5000:
                warnings.append("Table cell limit reached.")
                cells = cells[:5000]
            warnings.append(f"Checked {len(cells)} aligned n (%) cells. Verify other tables and denominator assumptions manually.")
        except (RuntimeError, ValueError, IndexError):
            warnings.append("Table extraction unavailable. Verify tables manually.")
        for cell in cells:
            message = cell.conflict()
            if message and len(issues) < LIMIT:
                issues.append(("TABLE_PERCENT_CONFLICT", message, [cell.evidence()], [], None))
    passages, sources = list(sentences(numbered)), []
    for page, text in passages:
        for code, message in (*numerical_checks(text), *statistical_checks(text), *intensity_checks(text)):
            if (code, page, text, message) not in seen and len(issues) < LIMIT:
                seen.add((code, page, text, message))
                issues.append((code, message, [{"page":page, "content":text}], [], None))
        primary.extend(claims(text, page, False))
    if support:
        other_pages = list(enumerate(support["pages"], 1))
        if document_type == "LABEL_SECTION" and section:
            other_pages = selected_pages(support["pages"], section, label_format == "PLR") or other_pages
        sources = list(sentences(other_pages))
        for page, text in sources:
            refs.extend(claims(text, page, True))
    for item in implications(passages, sources, cells, Claim):
        (refs if item.supporting else primary).append(item)
    if not numbered:
        warnings.append("No selected section located for scientific checks.")
    if len(primary) > 200 or len(refs) > 200:
        warnings.append("Only the first 200 recognized claims in each document were compared.")
    try:
        conflicts = list(compare(primary[:200], refs[:200], warnings))
    except EmbeddingError:
        conflicts = []
        warnings.append("BGE unavailable. Clinical passage comparison was skipped.")
    for code, message, c, other, score in conflicts:
        evidence = [c.evidence()]
        supporting = []
        if other.supporting:
            supporting.append({**other.evidence(), "filename":support["filename"], "sha256":support["sha256"]})
        else:
            evidence.append(other.evidence())
        issues.append((code, message, evidence, supporting, score))
    if len(issues) >= LIMIT:
        warnings.append("Finding limit reached. Review the complete documents manually.")
    if support:
        keys = {(c.kind, c.scope) for c in refs[:200]}
        matched = sum((c.kind, c.scope) in keys for c in primary[:200])
        warnings.append(f"Supporting PDF scope matches for {matched} of {min(len(primary),200)} recognized claims. "
                        "Unmatched statements remain unverified.")
    if not support and primary:
        warnings.append("Clinical statements were checked internally only. Attach a matching source to check external claims.")
    out = []
    for index, (code, msg, evidence, supporting, score) in enumerate(issues[:LIMIT], 1):
        uncertain = code in {"ABSOLUTE_CLAIM", "CAUSAL_CLAIM"}
        out.append(dict(rule_id=f"SCI-{index:03}", validation=code, section=code.replace("_", " ").title(),
                        status="NOT_VERIFIABLE" if uncertain else "NEEDS_HUMAN_REVIEW",
                        message=msg, document_evidence=evidence, supporting_evidence=supporting,
                        retrieval_score=score, guideline_evidence=[], human_review_required=True))
    return out, warnings
