# RegulaCheck AI — Regulatory Affairs Document Reviewer

A human-reviewed regulatory document validation platform with **three isolated guideline pipelines**.

> Status: Initial foundation. The software is not a substitute for a qualified regulatory review, and does not grant or certify regulatory approval.

## Document types

| Type | Rule source | Current state |
| --- | --- | --- |
| `CSR_SYNOPSIS` | ICH E3 (1995), especially Section 2 and Annex I | Initial *review prompts/checklist* available; subject to regulatory verification |
| `LABEL_SECTION` | Product/jurisdiction-specific labeling guidelines | Guidelines not supplied; no compliance decision |
| `ADMINISTRATIVE_DOCUMENT` | Submission-type/jurisdiction-specific administrative guidance | Guidelines not supplied; no compliance decision |

Examples such as clinical study synopses, prescribing information and an FDA-issued approval letter are **test fixtures, not universal regulatory rules**. An FDA approval letter is different from an applicant cover letter.

## Initial implementation

- FastAPI backend for PDF upload, text extraction, classification, evidence collection and rule-based preliminary findings.
- PostgreSQL persistence for documents, rules, chunks and reviews. Development can use SQLite.
- React/Vite interface for selecting a document type, uploading PDF, and reviewing findings.
- Human review requirements, auditable provenance, and strong refusal to treat missing guidelines as compliance.
- Planned next: pgvector embeddings, hybrid RAG, scoped authoritative guideline ingestion and version approval, LLM-assisted evaluation, PDF evidence highlighting.

See [Development plan](docs/PROJECT_PLAN.md) and [Architecture](docs/ARCHITECTURE.md).

## Quick start

```sh
docker compose up --build
```

Frontend: http://localhost:5173 · Backend API: http://localhost:8000/docs

The starter deliberately **does not** activate external LLM services or accept an AI compliance verdict.

## Important boundaries

- Original ICH E3 guideline was supplied for project analysis; do not confuse the initial checklist with a formally approved regulatory ruleset.
- Users must supply the distinct labeling and administrative guidelines before those categories can be evaluated.
- Uploaded documents should be handled as confidential; this prototype needs a security review before use with confidential clinical or patient data.
