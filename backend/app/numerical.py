"""Explicit arithmetic and inference checks. Never infer a study's alpha or denominator."""
import re
from decimal import Decimal

VALUE = r"(?:\d{1,9}(?:\.\d{1,10})?|\.\d{1,10})"
COUNT = r"(?:\d{1,3}(?:,\d{3})+|\d{1,9})"
FRACTION = re.compile(
    rf"(?<![\d./-])({COUNT})\s*(?:/|of(?: the)?)\s*({COUNT})"
    rf"(?:\s+(?:patients|participants|subjects|cases))?\s*\(\s*({VALUE})\s*%\s*\)", re.I)
REVERSE = re.compile(rf"(?<![\d.-])({VALUE})\s*%\s*\(\s*({COUNT})\s*/\s*({COUNT})\s*\)")
P = re.compile(rf"\bp(?:[ -]?value)?\s*(=|≤|≥|<|>)\s*(-?{VALUE})(?![\deE]|[ ×]*×)", re.I)
ALPHA = re.compile(rf"(?:\balpha|α)\s*(?:=|of)\s*({VALUE})", re.I)
SIG = re.compile(r"\b(?:(not|non)[ -]?)?statistically significant\b", re.I)
INTERVAL = re.compile(rf"\b(?:CI|confidence interval)\s*[:=,]?\s*[\[(]?\s*(-?{VALUE})\s*(?:to|,|–)\s*(-?{VALUE})(?![\d.]\d)", re.I)
STRONG = re.compile(r"\b(?:guarantees? (?:a )?(?:cure|recovery|survival)|completely safe|"
                    r"100\s*% (?:safe|effective)|cures? (?:all|every) patients?|"
                    r"no risk (?:of|whatsoever)|risk[- ]free)\b", re.I)


def numerical_checks(text):
    ratios = [m.groups() for m in FRACTION.finditer(text)]
    ratios += [(m[2], m[3], m[1]) for m in REVERSE.finditer(text)]
    for num, den, pct in ratios:
        n, d = (int(v.replace(",", "")) for v in (num, den))
        if not d or n > d or Decimal(pct) > 100:
            yield "INVALID_PROPORTION", f"Check the reported proportion {num}/{den} ({pct}%)."
        else:
            expected = Decimal(n) * 100 / d
            tolerance = Decimal("0.5").scaleb(Decimal(pct).as_tuple().exponent)
            if abs(expected - Decimal(pct)) > tolerance:
                yield "PERCENT_MISMATCH", (
                    f"{num}/{den} gives {expected:.4f}%, outside the rounding range for {pct}%. "
                    "Check the denominator and whether this is an adjusted estimate.")
    for m in INTERVAL.finditer(text):
        if Decimal(m[1]) > Decimal(m[2]):
            yield "REVERSED_INTERVAL", f"The lower bound {m[1]} exceeds the upper bound {m[2]}."
        else:
            estimate = re.search(rf"(?:hazard ratio|odds ratio|risk ratio|HR|OR|RR)\s*[=:]\s*({VALUE})\s*[,;(\[]*\s*(?:\d+%\s*)?$",
                                 text[:m.start()], re.I)
            if estimate and not Decimal(m[1]) <= Decimal(estimate[1]) <= Decimal(m[2]):
                yield "ESTIMATE_OUTSIDE_INTERVAL", "Check whether the reported ratio and confidence interval describe the same estimate."
    ps = list(P.finditer(text))
    for m in ps:
        if not 0 <= Decimal(m[2]) <= 1:
            yield "INVALID_P", f"Reported p-value or bound {m[2]} is outside [0, 1]."
    signs, levels = list(SIG.finditer(text)), list(ALPHA.finditer(text))
    if len(ps) == len(signs) == len(levels) == 1 and ps[0][1] == "=":
        p, alpha = Decimal(ps[0][2]), Decimal(levels[0][1])
        if 0 < alpha < 1 and 0 <= p <= 1 and p != alpha and (p < alpha) == bool(signs[0][1]):
            yield "SIGNIFICANCE_CONFLICT", (
                f"The significance wording conflicts with p = {p} and the stated alpha = {alpha}. "
                "Confirm the endpoint, analysis plan and multiplicity adjustment.")
    if STRONG.search(text) and not re.search(r"\b(?:not|never|cannot|isn't|is not)\b", text, re.I):
        yield "ABSOLUTE_CLAIM", "Unqualified benefit or safety claim. Verify the population, endpoint and supporting evidence."
    if re.search(r"\b(?:observational|non[- ]?randomi[sz]ed)\b", text, re.I) and re.search(
            r"\b(?:proves?|proved|establishes?)\b.{0,80}\b(?:causation|causes?|caused|causal)\b", text, re.I
    ) and not re.search(r"\b(?:not|cannot|never)\b", text, re.I):
        yield "CAUSAL_CLAIM", "Check the causal interpretation against the study design and confounding controls."
