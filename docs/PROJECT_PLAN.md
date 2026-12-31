# RegulaCheck Development Plan

## Implemented in this branch — phase 1/2 prototype
- PostgreSQL + pgvector tables via SQLAlchemy, guideline-source metadata and persistence.
- PDF source ingestion, SHA-256 and page-aware chunking.
- Sentence-transformers embeddings and hybrid similarity + lexical-overlap ranking.
- Scoped retrieval by document type, jurisdiction and active guideline source.
- Evidence-linked CSR and selected US label RAG questions; optional Gemini semantic commentary.
- React guideline ingestion / preliminary review interface and offline retrieval unit tests.

## Next — safe clinical production trajectory
1. Replace create_all with Alembic migrations; add per-organization scope, user authentication, roles, reviewer approval log and protected object storage.
2. Curate and expert-approve a versioned ICH E3 synopsis rule set, with applicability gates.
3. Ingest official *full* 21 CFR 201.56, 201.57 and 201.80 sources; verify applicable PLR/legacy format and selected-section rules. The supplied screenshots are evidence of requirements but are not the entire legal text.
4. Develop company-configurable cover-letter templates based on the supplied FDA correspondence sample as a *nonbinding layout reference*; add PDF visual comparison and human template approval, while preserving separate FDA-issued and applicant-authored subtypes. No universal cover-letter guideline is assumed.
5. Implement OCR, structural heading/table parsing, deterministic numerical consistency checks, citation validation, reranking, token-budget and prompt-injection protections.
6. Implement approval workflows and audit records, model evaluation datasets, measuring recall/precision and critical finding miss rates.
7. Map the ten AI governance principles to monitored controls, independent reviewer signoff, privacy policy and model lifecycle management.
8. Integrate asynchronous worker, load tests, deployment hardening and continuous regression tests.

## Non-goals
No unsupervised regulatory approval, diagnosis, formal compliance certification or unverified legal claim.
