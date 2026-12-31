# RegulaCheck Architecture — RAG Prototype

Document types are strictly scoped: CSR_SYNOPSIS, LABEL_SECTION and ADMINISTRATIVE_DOCUMENT. Shared PDF extraction and embeddings do not imply shared guideline requirements.

## Main flow
1. Upload an official guideline PDF with document type, jurisdiction, authority and version. Compute SHA-256.
2. Extract pages and chunk them without crossing page boundaries. Compute BGE-small-en-v1.5 384-dimensional embeddings, normalize for cosine similarity, persist in pgvector.
3. Administrator may activate a previously verified guideline; source activation must be separately documented by a qualified regulatory reviewer.
4. User uploads a document and declares jurisdiction and applicable context.
5. RAG questions are scoped by document type. For US label sections, require PLR vs legacy applicability plus selected section.
6. Retrieve approved sources by hard filter (document type, jurisdiction, approval), rank vector similarity and token overlap.
7. Retrieve best matching uploaded-document passages; optionally call Gemini for *preliminary* commentary.
8. Store excerpts and page references in a review record. Status is NEEDS_HUMAN_REVIEW or NOT_VERIFIABLE, never PASS.

## Limitations and risks
- Source excerpts are untrusted data; prompt injection is not eliminated by written instructions.
- Keyword overlap is not a true BM25 implementation.
- Text chunks do not preserve PDF tables or image information. No OCR.
- No rules guarantee adequate or correct clinical interpretation.
- A user selecting an applicability branch is not verified by the service.
- Guideline chunks returned by top-k relevance may omit relevant conditions; a human must inspect the full regulation.
- The current workflow uses SQLAlchemy create_all, not Alembic migrations.
- Indexing/model inference runs synchronously and will not scale to concurrent high-volume requests.
- No document, reviewer, organization or user identity protection. This is **development only**.
- Approval API controls activation with a shared dev token; cannot demonstrate accountable approval.
- External Gemini interpretation is optional, may incur costs and is prohibited for confidential patient/clinical text absent authorization.
- The ten governance principles require verifiable controls, not static UI labels.
