"""Rebuild only the fixed project references from hash-pinned public originals."""
from hashlib import sha256
from time import sleep
from urllib.request import urlopen
from xml.etree import ElementTree

import fitz

from . import rag

# The ICH PDF is byte-identical to the supplied file. The XML spans below
# correspond to the seven supplied screenshots in their original page order.
PUBLIC = {
    "CSR_SYNOPSIS": (
        "https://database.ich.org/sites/default/files/E3_Guideline.pdf",
        "032d53bb6d693151b64bdc87aa4cf42b90e096db6e52dad73c2093cd62ffa24d",
        "4e3857f60de5350e9a3c9bf689ddb7f8f8f613b4b8999ac4fb7259c1f06ecda0",
    ),
    "LABEL_SECTION": (
        "https://www.govinfo.gov/content/pkg/CFR-2025-title21-vol4/xml/CFR-2025-title21-vol4-sec201-56.xml",
        "37666240859730694816ab4d4f9b9d42a8e21b25f488adc5d7a220258572d554",
        "366a357d5c297111b300073a8b8e4d9190ed9732274faf7a1511f943a422361d",
    ),
}


def download(url, expected):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=45) as response:
                raw = response.read(2_000_000)
            if sha256(raw).hexdigest() != expected:
                raise ValueError(f"Guideline checksum mismatch for {url}. Refusing to index changed content.")
            return raw
        except OSError as exc:
            if attempt == 2:
                raise RuntimeError(f"Cannot fetch {url}. Check connectivity and restart the backend.") from exc
            sleep(2 ** attempt)


def label_pages(raw):
    section = ElementTree.fromstring(raw).find("SECTION")
    text = " ".join("".join(section.itertext()).split())
    # Preserve the screenshot overlap, omit the unseen paragraph marker
    # on page five, and use official punctuation instead of OCR artifacts.
    return [text[1119:2870], text[:1118], text[3823:4865], text[2100:3822],
            text[5947:7042] + text[7046:7597], text[7598:8734], text[4866:5946]]


def fixed_chunks(kind):
    url, expected, _ = PUBLIC[kind]
    raw = download(url, expected)
    if kind == "CSR_SYNOPSIS":
        with fitz.open(stream=raw, filetype="pdf") as pdf:
            pages = [page.get_text().rstrip() for page in pdf]
    else:
        pages = label_pages(raw)
    return rag.chunk_pages(pages)
