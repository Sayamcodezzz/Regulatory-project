# Cover-letter reference template (development specification)

## Source and critical distinction
User-provided `COVER WATER (1).pdf` is a nine-page **FDA-issued NDA 217906 approval letter** for Emblaveo addressed to AbbVie. It is **not** an applicant cover letter and is **not** an applicable regulatory guideline. It is an exemplar of formal regulatory correspondence.

## Observed format in the example
- Page 1: NDA number, "NDA APPROVAL" heading, organization/addressee/attention lines, salutation, application identification, drug and indication summary, approval/labeling section.
- Pages 2–7: Continuation page labels, section headers, structured regulatory/approval-related discussion. Examples include carton labeling, postmarketing obligations, and reporting requirements. These are **context-specific**, not universal.
- Page 8: contact details, formal closing, named official and title, enclosures.
- Page 9: electronic signature manifestation.
- Throughout: restrained typography, consistent left alignment, section separation, agency footer and reference ID.

## Product design decision
Company-authored cover letters may take inspiration from this format:
1. Submission identifier, subject and descriptive heading.
2. Sender/company/recipient information.
3. Formal salutation and clear explanation of purpose.
4. Application/product identifiers where appropriate.
5. Structured body with readable section headings.
6. Named signer, position and contact information.
7. Enclosures/attachments when applicable.
8. Consistent page numbering, margins and formal presentation.

**Never** imitate an FDA-issued decision: do not force "NDA APPROVAL", FDA logos, signatures, agency footers, postmarketing requirements, false regulatory determinations or the example's specific application number onto company letters.

## Current validator
- `ADMINISTRATIVE_DOCUMENT` uses reference-template checks in `backend/app/letter_template.py`, rather than the regulatory guideline RAG.
- `COMPANY_COVER_LETTER` and `FDA_APPROVAL_LETTER` are separate subtypes.
- Checks return possible element evidence or `NOT_VERIFIABLE`; no legal compliance, final style score or template approval is inferred.
- The `COVER WATER` example is summarized above in the source specification; we do **not** re-upload the original PDF to GitHub. The sample itself should be retained in the designated reference library with permission controls before production.

## Not implemented
- Pixel-level margin, typography and visual section layout comparison.
- Actual stored PDF-template ingestion and document object access.
- Heading/attachment semantic validation by qualified reviewers.
- Company-specific editable template profiles.
- Authentication, per-organization permission boundaries and audit history.

Use the uploaded original for future visual QA; the above source summary is not a substitute for the PDF for exact formatting.
