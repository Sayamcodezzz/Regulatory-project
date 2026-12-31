"""Local English OCR for image-only correspondence. No external services."""
import shutil
import subprocess

import fitz


def read_scanned_letter(raw):
    binary = shutil.which("tesseract")
    if not binary:
        return []
    pages = []
    with fitz.open(stream=raw, filetype="pdf") as doc:
        if len(doc) > 5:
            return []
        for page in doc:
            scale = min(2.5, 2200 / max(page.rect.width, page.rect.height, 1))
            try:
                pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), colorspace=fitz.csGRAY)
                result = subprocess.run(
                    [binary, "stdin", "stdout", "-l", "eng"], input=pix.tobytes("png"),
                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, check=True, timeout=10,
                )
                pages.append(result.stdout.decode("utf-8", errors="replace"))
            except (OSError, RuntimeError, ValueError, subprocess.SubprocessError):
                pages.append("")
    return pages
