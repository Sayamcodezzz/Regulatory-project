"""Advisory geometry only. No exemplar text or images are stored."""
import fitz
from .letter_template import REFERENCE

REFERENCE_HASH = "beffa262a7af9fda6b707a5a8d0652f5e7e943f089486b91d5aed9712e1ad49f"


def rectangles(page):
    """Visible text blocks, normalized to percent of the displayed page."""
    bounds = page.rect
    boxes = []
    for block in page.get_text("blocks", flags=0):
        if not block[4].strip():
            continue
        rect = (fitz.Rect(block[:4]) * page.rotation_matrix) & bounds
        if rect.is_empty or rect.y0 >= bounds.height * .95:
            continue
        boxes.append([round(100 * v / dimension, 2) for v, dimension in
                      zip(rect, (bounds.width, bounds.height) * 2)])
    return boxes


def margins(boxes):
    return dict(left=min(b[0] for b in boxes), top=min(b[1] for b in boxes),
                right=100-max(b[2] for b in boxes), bottom=100-max(b[3] for b in boxes))


def compare_layout(raw):
    with fitz.open(stream=raw, filetype="pdf") as doc:
        boxes = rectangles(doc[0])
    if not boxes:
        return None
    sample = margins(FIRST_PAGE)
    actual = margins(boxes)
    return {
        "rule_id": "LAYOUT-001", "section": "First-page text placement",
        "status": "NEEDS_HUMAN_REVIEW", "human_review_required": True,
        "reference_template": {"type": "LAYOUT_EXAMPLE", "name": REFERENCE, "page": 1},
        "layout": {"reference": FIRST_PAGE, "document": boxes[:150],
                   "truncated": len(boxes) > 150,
                   "margin_delta": {k: round(actual[k]-v, 2) for k, v in sample.items()}},
        "message": "Advisory only. Compare text blocks and margins. Letter length can change the bottom margin.",
        "document_evidence": [], "guideline_evidence": [],
    }


# Measured from page 1 of COVER WATER using rectangles().
FIRST_PAGE = [
   [11.76, 13.35, 23.56, 15.42],
   [72.55, 15.07, 88.78, 17.24],
   [11.76, 18.58, 36.08, 27.61],
   [11.76, 30.77, 28.56, 32.84],
   [11.76, 34.26, 87.86, 39.81],
   [11.76, 41.23, 59.62, 43.3],
   [11.76, 44.71, 87.64, 57.23],
   [11.76, 58.63, 35.73, 60.8],
   [11.76, 62.14, 88.08, 67.69],
   [11.76, 69.08, 72.67, 71.25],
   [11.76, 72.58, 83.51, 78.13],
   [11.76, 79.52, 35.62, 81.69],
   [11.76, 83.03, 87.53, 88.58],
]
