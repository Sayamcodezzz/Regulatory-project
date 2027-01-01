"""Recover native count/percent cells using oriented PDF line coordinates."""
import re
from dataclasses import dataclass
from decimal import Decimal

import fitz

COUNT = r"(?:\d{1,3}(?:,\d{3}){1,3}|\d{1,12})"
HEADER = re.compile(r"\(?N\s*=\s*(" + COUNT + r")\)?")
PERCENT = re.compile(r"\bn\s*\(\s*%\s*\)", re.I)
CELL = re.compile(r"(" + COUNT + r")\s*\(\s*(\d{1,5}(?:\.\d{1,8})?)\s*%?\s*\)")


@dataclass(frozen=True)
class Cell:
    page: int
    row: str
    column: str
    n: int
    total: int
    pct: str

    def conflict(self):
        actual = Decimal(self.pct)
        expected = Decimal(self.n * 100) / self.total
        tolerance = Decimal("0.5").scaleb(actual.as_tuple().exponent)
        if self.n > self.total or actual > 100 or abs(actual - expected) > tolerance:
            return (f"{self.n}/{self.total} gives {expected:.4f}% versus {self.pct}%. "
                    "Verify the column denominator, rounding and analysis population.")

    def evidence(self):
        return {"page": self.page, "content": (
            f"{self.row} | {self.column} (N={self.total}) | {self.n} ({self.pct}%)")}


def oriented_rows(page, section):
    # Map the selected text back to line offsets. Matching by text membership
    # would leak identical cells from adjacent label sections.
    full = page.get_text()
    start = full.find(section)
    if start < 0 or not section.strip():
        return
    groups = {}
    cursor = 0
    for block in page.get_text("dict", flags=fitz.TEXTFLAGS_TEXT)["blocks"]:
        for line in block.get("lines", []):
            text = "".join(s["text"] for s in line["spans"])
            index = full.find(text, cursor)
            if index < 0:
                continue
            cursor = index + len(text)
            if index < start or cursor > start + len(section) or not text.strip():
                continue
            dx, dy = line["dir"]
            x, y, right, bottom = line["bbox"]
            center = ((x + right)*dx + (y + bottom)*dy)/2
            baseline = ((y + bottom)*dx - (x + right)*dy)/2
            groups.setdefault((dx, dy), []).append((baseline, center, text.strip()))
    for lines in groups.values():
        rows = []
        for y, x, text in sorted(lines):
            if not rows or y - rows[-1][0] > 4:
                rows.append((y, []))
            rows[-1][1].append((x, text))
        yield [(y, sorted(items)) for y, items in rows]


def extract_rows(rows, page):
    headers, history = {}, []
    titles = {}
    percent = False
    last, header_y = -100, -100
    for y, items in rows:
        values = [(x, m) for x, t in items if (m := CELL.fullmatch(t))]
        new = [(x, m[1].replace(",", "")) for x, t in items if (m := HEADER.fullmatch(t))]
        line = " ".join(t for _, t in items)
        if y-last > 45 or re.match(r"Table\s+\w+", line, re.I):
            headers, history, percent, titles = {}, [], False, {}
        last = y
        if new:
            if y-header_y > 18 or any(abs(x-a) < 14 for x, _ in new for a in headers):
                headers, percent = {}, False
            if not titles or y-header_y <= 18:
                for h, a, t in history:
                    if y-h <= 32 and len(t) < 40 and re.search("[a-zA-Z]", t) and not HEADER.fullmatch(t):
                        parts = titles.setdefault(a, [])
                        if t not in parts:
                            parts.append(t)
            header_y = y
            for x, count in new:
                if count and int(count):
                    label = " ".join(t for a, parts in titles.items() if abs(a-x) < 15 for t in parts)
                    headers[x] = (int(count), label)
        if PERCENT.search(line):
            percent = True
        if re.search(r"\b(?:adjusted|weighted|Kaplan.Meier|median|mean|SD|SE)\b", line, re.I):
            percent = False
        if values and percent and headers:
            label = " ".join(t for a, t in items if a < min(headers)-18 and not CELL.fullmatch(t))
            for x, match in values:
                aligned = [a for a in headers if abs(a-x) <= 16]
                if len(aligned) != 1 or not label or len(label) > 150:
                    continue
                a = aligned[0]
                total, arm = headers[a]
                n = match[1].replace(",", "")
                if n and sum(abs(c-a) <= 16 for c, _ in values) == 1:
                    column = arm or f"Column at {a:.0f} pt"
                    yield Cell(page, label, column, int(n), total, match[2])
        history = [(h, a, t) for h, a, t in history if y-h <= 32]
        history.extend((y, x, t) for x, t in items)


def table_cells(raw, numbered):
    with fitz.open(stream=raw, filetype="pdf") as doc:
        for page, section in numbered:
            if not PERCENT.search(section):
                continue
            for rows in oriented_rows(doc[page-1], section):
                yield from extract_rows(rows, page)
