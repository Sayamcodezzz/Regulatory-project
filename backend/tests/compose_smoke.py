"""Generated smoke inputs when a public host is unavailable in CI."""
import fitz

from original_cases import SECTIONS


def smoke_pdf(name):
    with fitz.open() as doc:
        if name == "label.pdf":
            for number, section in enumerate(SECTIONS, 1):
                if number in (9, 15):
                    continue
                page = doc.new_page()
                title = "FULL PRESCRIBING INFORMATION\n" if number == 1 else ""
                page.insert_text((50, 100), title + f"{number} {section.upper()}\nSample section text.")
        elif name == "letter.pdf":
            doc.new_page().insert_text((50, 100),
                "Subject: NDA 123456\nTo: Sample Department\nDear Reviewer:\n"
                "Application submission summary\nSincerely,\nExample Director\n"
                "Enclosures: Attachment\nReference ID: 0000")
        else:
            raise ValueError(name)
        return doc.tobytes()
