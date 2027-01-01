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


def precision(value):
    return Decimal("0.5").scaleb(Decimal(value).as_tuple().exponent)


def statistical_checks(text):
    """Reconcile single unadjusted summaries, allowing rounding on both sides."""
    from math import erfc, sqrt

    if re.search(r"\b(?:adjusted|weighted|clustered|paired|bootstrap|robust|multiplicity|model.based|one.sided)\b", text, re.I):
        return
    fields = re.findall(rf"\b(n|SD|SEM?|z)\s*=\s*([-+]?{VALUE})(?![\deE%]|,\d|\.\d)", text, re.I)
    data = {key.upper(): value for key, value in fields}
    if len(data) != len(fields):
        return
    if {"N", "SD"} <= data.keys() and len({"SE", "SEM"} & data.keys()) == 1:
        n, sd, se = (Decimal(data["N"]), Decimal(data["SD"]), Decimal(data.get("SEM", data.get("SE"))))
        if n > 1 and n == int(n) and min(sd, se) >= 0:
            expected = sd / n.sqrt()
            if abs(expected-se) > precision(se) + precision(sd)/n.sqrt():
                yield "MEAN_SE_CONFLICT", (
                    f"SD / sqrt(n) gives {expected:.5g} versus SE {se}. "
                    "Confirm this is the ordinary standard error of the same sample mean.")
    ps = list(P.finditer(text))
    if "Z" in data and re.search(r"\btwo[- ]sided\b", text, re.I) and len(ps) == 1 and ps[0][1] == "=":
        z, p = Decimal(data["Z"]), Decimal(ps[0][2])
        if 0 <= p <= 1:
            lower = erfc(float(abs(z)+precision(z))/sqrt(2))
            upper = erfc(float(max(0, abs(z)-precision(z)))/sqrt(2))
            if lower > float(p+precision(p)) or upper < float(p-precision(p)):
                yield "Z_P_CONFLICT", (
                    f"Two-sided normal approximation for z = {z} gives p near "
                    f"{erfc(float(abs(z))/sqrt(2)):.5g}, outside rounding for {p}. "
                    "Verify the test and any correction.")


EVENT_TOTAL = re.compile(r"\b(?:all|total of) (\d{1,7}) (?:adverse )?events?\b", re.I)
INTENSITY = re.compile(
    r"\b(mild|moderate|severe|life-threatening|fatal) intensity in "
    r"(\d{1,7}) vs\.? (\d{1,7}) events?\b", re.I)


def intensity_checks(text):
    totals = EVENT_TOTAL.findall(text)
    groups = INTENSITY.findall(text)
    if len(totals) != 1 or len({g[0].lower() for g in groups}) != len(groups) or len(groups) < 2:
        return
    count = sum(int(left)+int(right) for _, left, right in groups)
    if count > int(totals[0]):
        breakdown = " + ".join(f"({a} + {b})" for _, a, b in groups)
        yield "EVENT_INTENSITY_CONFLICT", (
            f"Intensity counts {breakdown} = {count} exceed the stated {totals[0]} events. "
            "Verify whether each event was counted once and whether the groups overlap.")
