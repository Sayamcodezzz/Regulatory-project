# FDA prescription labeling — provisional scope map

## Provided source
Screenshots supplied on 2026-12-31 show selected passages of 21 CFR 201.56, including paragraphs (a), (b), (c), (d) and (e), and references to 21 CFR 201.57 and 201.80. These **are excerpts, not a full authoritative version of the regulation**.

Authoritative live source links:
- https://www.ecfr.gov/current/title-21/part-201/section-201.56
- https://www.ecfr.gov/current/title-21/part-201/section-201.57
- https://www.ecfr.gov/current/title-21/part-201/section-201.80
- https://www.fda.gov/drugs/fdas-labeling-resources-human-prescription-drugs/prescribing-information-resources

## Applicability router

Before an FDA Label Section review, obtain:
1. Jurisdiction (US).
2. Product NDA/BLA submission or approval timing and other information needed to determine whether 201.56(d)/201.57 (PLR) or 201.56(e)/201.80 (older, non-PLR) applies.
3. The **selected** section being reviewed (e.g. Warnings and Precautions).
4. Whether the uploaded file is a full prescribing-information document or only the selected excerpt.

Do not assume PLR or non-PLR based on a title. `UNKNOWN` must return NOT_VERIFIABLE until determined.

## Regulatory mapping (for expert review, not auto-approved)

| ID | Applicability | Source | Check |
| --- | --- | --- | --- |
| LBL-001 | all applicable products | 201.56(a) | Essential, accurate scientific information; avoid misleading claims (semantic/human review) |
| LBL-002 | PLR full labeling | 201.56(d)(1) | Required PLR headings and order, subject to permitted omissions |
| LBL-003 | PLR contents only | 201.56(d), 201.57(b) | Section numbering and Contents correspondence |
| LBL-004 | PLR full labeling | 201.56(d)(2) | Decimal numbering of additional subsections |
| LBL-005 | PLR Highlights | 201.57(a) | Relevant Highlights and reference number linking to FPI |
| LBL-006 | older non-PLR full labeling | 201.56(e), 201.80 | Applicable older heading structure |
| LBL-007 | older non-PLR full labeling | 201.56(e)(5) | Prominent date of most recent labeling revision after last section |
| LBL-008 | full document or selected section | 201.56(d)(4) or (e)(3) | Clearly inapplicable content may be omitted |

**Crucial**: For a selected section upload, do not flag unrelated full-labeling sections as missing. Conditional headings such as Boxed Warning or Pregnancy must not be demanded without determining applicability. The screenshot notes implementation dates under 201.56(c); treat them as a historical applicability decision, not new deadlines.

## Product behavior
Use **approved, versioned, US-specific regulation chunks** to ground labeling findings. The prototype can retrieve selected-section-specific passages, but applicability, scientific adequacy, section numbering, and contents consistency require additional reviewed structured rules and evidence.
