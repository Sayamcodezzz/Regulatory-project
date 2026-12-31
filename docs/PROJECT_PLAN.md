# Development plan

## Scope
One RegulaCheck platform, three independent guideline collections: CSR_SYNOPSIS, LABEL_SECTION, ADMINISTRATIVE_DOCUMENT. ICH E3 is the first source; no labeling or administrative regulatory source is supplied yet. The ten AI governance principles govern the software, not document compliance.

## Milestones and acceptance criteria

### Phase 0 — foundation (this commit)
- FastAPI upload and analysis endpoints with bounded PDF input.
- PDF page extraction, classification, seeded *nonbinding* ICH E3 section 2/Annex I checklist, provenance and rule-driven findings.
- Browser UI for selecting a type, uploading and viewing review findings.
- Automated tests for rule matching, category separation, missing-guideline handling.
- No unverified PASS or regulatory approval claims.

### Phase 1 — persistence and knowledge management
- PostgreSQL models/migrations: guideline sources/versions, rules, documents, chunks, jobs, findings, reviewer actions, audit events.
- pgvector, scoped source ingestion with section/page metadata and hash.
- Regulatory expert approval/activation of rules and guideline versions.
- Accept when cross-category and cross-organization retrieval are impossible by tests.

### Phase 2 — evidence-oriented RAG
- Hybrid keyword/vector retrieval per rule; OCR for scans; table-aware extraction.
- Evidence mapping to page/section, semantic aliases, abstentions on insufficient evidence.
- Test recall and precision with reviewed examples; never fabricate citations.

### Phase 3 — human workflow
- SSO/auth/RBAC, confidential file storage, reviewer comments and status transition audit.
- PDF source navigation, pending/accepted/rejected/escalated statuses and exports.
- Secure upload handling, retention and privacy controls.

### Phase 4 — additional guideline packs
- Label section guidance: official source and chosen jurisdiction/version required.
- Applicant cover letter / administrative summary guidance: official source and submission type required.
- Regulator-issued approval letter is a different administrative subtype.
- Add dedicated tests/fixtures and independently approved checklists.

### Phase 5 — model evaluation and governance
- Ten-principle governance control register, risks, benchmarks, model/prompt versions and change management.
- Clinical/regulatory expert signoff and CI regression suites.

## Out of scope for MVP
Regulatory submission approvals, unsupervised clinical decisions, legal compliance certifications and reliance on PDF samples as authoritative rules.

## Next action
Provide the authoritative guideline files for label and administrative documents, and have a regulatory expert verify ICH E3-derived synopsis checks.
