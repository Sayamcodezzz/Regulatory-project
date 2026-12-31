# RegulaCheck AI — Regulatory Affairs RAG Prototype

This project is a **preliminary, human-reviewed regulatory evidence-search system**, not a regulatory compliance certification or medical decision engine.

## Three isolated document types
- CSR synopsis: ICH E3 (Step 4, 30 November 1995), Section 2 and Annex I, after source ingestion and activation.
- Selected label section: US FDA 21 CFR 201.56/201.57 or 201.80, as applicable; the user supplied excerpts, not a complete source. Choose PLR or legacy and a specific section.
- Cover letter or administrative summary: **reference-template review**, not regulation-driven RAG. The supplied FDA-issued NDA approval letter is a *style example*, distinct from an applicant's cover letter; choose the correct subtype. [Template specification](docs/COVER_LETTER_TEMPLATE.md).

## Built RAG components
- PostgreSQL/pgvector persistence for guidelines, text chunks, embeddings and preliminary reviews.
- PDF extraction with PyMuPDF; page-linked chunking and SHA-256 provenance.
- Sentence-transformers BGE-small-en-v1.5 embeddings, cosine similarity + keyword overlap retrieval.
- Hard retrieval filters: category, jurisdiction and approved source.
- Preliminary retrieval questions for CSR and scoped FDA labeling sections.
- Separate reference-layout heuristics for company cover letters and FDA-issued approval letters, using the supplied nine-page example as a nonbinding visual reference.
- Optional Gemini interpretation, restricted to human-review and unverifiable statuses.
- React interface for uploading reports, indexing guideline PDFs and viewing paired page evidence.
- Automated API/retrieval tests and GitHub Actions CI.

## Local development
1. `cp .env.example .env`; set strong local `POSTGRES_PASSWORD` and `ADMIN_API_TOKEN`.
2. `docker compose up --build`.
3. Open http://localhost:5173; Swagger at http://localhost:8000/docs.
4. Upload the provided `E3_Guideline(1).pdf` under Guideline sources (CSR_SYNOPSIS, GLOBAL). An approved human reviewer must verify the correct source version and applicability before activating it.
5. For label reviews, obtain and index a full, verified PDF of the applicable 21 CFR source. Select US, relevant PLR/legacy category and selected section. **Do not activate from screenshots alone.**
6. Under Document review upload a sample. Results cite guideline and document page excerpts; they never assert regulatory approval.

The embedding model is downloaded on first use; network connectivity and model storage are required. Set optional `GEMINI_API_KEY` only for authorized, nonconfidential data. External provider calls can transfer user text to the provider.

## Reviewing findings
Use authority ICH and title ICH E3 for CSR, or FDA for US labels. Only approved sources in the chosen jurisdiction are searched. A text match indicates a candidate field, never adequate scientific content. Check the paired excerpts, especially for missing values, scanned pages, and sections that span lines. Format exclusions rely on explicit conflicting CFR references and do not establish applicability.

Cover letters use normalized first-page text rectangles from COVER WATER. The preview excludes blocks starting in the bottom 5% and ignores imagery and typography. No exemplar PDF is distributed.

Save the full review ID to reopen the review. Use the administrator token to append a decision and reason without editing the evidence. Reopening a review also requires the token. Decisions are advisory and do not identify individual reviewers.

## Not implemented yet
Authentication, organization isolation, full migrations, general OCR for clinical reports and labels, robust table extraction, automated correct regulatory applicability determination, reviewed regulatory rule catalogue, validation against human-labeled benchmark datasets, background worker queue, audit approval workflows, ten-principle governance enforcement, and production security.

**Do not deploy publicly or upload confidential patient/clinical documents yet.** The developer administrator token is not a production authentication system.

See [Development plan](docs/PROJECT_PLAN.md), [Architecture](docs/ARCHITECTURE.md), and [FDA label excerpt mapping](docs/LABEL_GUIDELINE_MAPPING.md).

## PostgreSQL and pgvector

Docker Compose runs PostgreSQL 16 with pgvector. After starting the stack, open psql with
`docker compose exec db psql -U regulacheck -d regulacheck`.
Check the installed extension and stored embedding dimensions with these queries.

```sql
SELECT extversion FROM pg_extension WHERE extname = 'vector';
SELECT vector_dims(embedding), count(*) FROM guideline_chunks GROUP BY 1;
```

The API stores 384-dimensional guideline embeddings and uses exact pgvector cosine distance within the approved source scope before keyword reranking. Uploaded report passages remain transient during ranking. The database retains review findings and evidence excerpts.

Outside Compose, set DATABASE_URL to a PostgreSQL connection URI, or export POSTGRES_HOST, POSTGRES_PORT, POSTGRES_DB, POSTGRES_USER and POSTGRES_PASSWORD. The database must have pgvector installed. A database administrator can run `CREATE EXTENSION IF NOT EXISTS vector;` in advance. Existing SQLite data is not migrated automatically.

For backend tests, create a dedicated empty database ending in _test with pgvector available. Export TEST_DATABASE_URL pointing to that database. From backend, install requirements-ci.txt and run `PYTHONPATH=. pytest -v`. Tests use deterministic vectors and roll back test writes. CI provisions a separate PostgreSQL service.

### Embedding troubleshooting

Run `docker compose exec backend python -m app.embeddings` to download or check the BGE-small model. The first run needs access to Hugging Face. Later launches check the persistent model cache first. The administrator-only `GET /health/embeddings` endpoint accepts the X-Admin-Token header and runs a probe through the same encoder. A successful probe returns 384 dimensions. Incomplete, nonfinite or zero vectors stop indexing before any guideline rows are saved. A 503 means the encoder could not run successfully.

### Optional legacy SQLite import

Back up the old database and stop writes first. From the backend directory with dependencies installed, point DATABASE_URL at a dedicated empty PostgreSQL target. Run `python -m app.import_sqlite /path/to/regulacheck-dev.db` for a read-only source check. This initializes the target schema and rolls back inserted rows. Repeat with `--apply` to commit the import. The importer accepts the previous schema with or without the decision table. It preserves review IDs, regenerates decision IDs in order, and rejects occupied targets or invalid vectors. Only import trusted legacy databases built with the same BGE model.

## Private PDF evaluation

Run `PYTHONPATH=. pytest -q tests/local_pdf_eval.py` from backend with the full dependencies, a disposable empty TEST_DATABASE_URL ending in _test and EVAL_DIR pointing outside the repository. Use e3.pdf (49 pages), csr-a.pdf (20 pages), csr-b.pdf (9 pages), label.pdf (22 pages), letter.pdf (9 pages), and ocr1.txt through ocr7.txt for the seven label reference screenshots in filename order. Use UTF-8 OCR text. This opt-in test uses temporary source activation inside the rollback fixture. It does not call Gemini. Keep original reports and logs private.

The metric counts the first cited PDF page for each of nine CSR fields per report, 17 selected label headings (including two absent headings), and nine advisory letter elements. A separate check scores the first ICH Annex I or FDA screenshot citation. Duplicate uploads count once. The letter is the layout reference itself, so this is a consistency check only. This small development set was used to tune the rules. Scores measure citation location, not clinical accuracy, regulatory compliance or performance on unseen documents.

## Public PDF benchmark

The optional benchmark in `backend/tests/public_pdf_eval.py` exercises document uploads with real BGE embeddings and PostgreSQL. It uses 17 new public documents. The source URLs, SHA-256 checksums, split assignments and expected first citation pages are in [public_cases.json](backend/tests/public_cases.json). No report PDFs are bundled.

Use the same test database setup and ICH E3 and labeling reference files as the private evaluation. Download each public PDF from its manifest URL to a separate directory as `<id>.pdf` and set PUBLIC_PDF_DIR to that directory. For correspondence archives the test extracts the specified single company letter page before review. Install English Tesseract for the two image-only letters. From backend, run `PYTHONPATH=. pytest -q -s tests/public_pdf_eval.py` and inspect the printed scores and mismatched fields. A completed run alone does not establish accuracy.

Each case checks one-based PDF pages in CSR rule order, PLR section order (1 through 17, using LBL-002), or advisory letter checklist order. A null target denotes an absent field or standalone heading. An empty review earns no credit. Layout similarity and wording accuracy are outside this metric. A correct page can contain an incorrect excerpt. The FDA screenshots are partial test references. Clinical and legal conclusions require separate expert validation.

The first seven development documents guided the initial changes. The next seven were evaluated once before the second round of fixes. Use those original scores to assess generalization at that stage. The three final documents were reserved until after both rounds. Reusing any group to adjust rules makes subsequent scores regression results.

The backend Docker image includes Tesseract. Automatic OCR is limited to image-only English letters of up to five pages, with a ten-second timeout per page. OCR excerpts are tagged for human verification. First-page geometry comparison requires selectable text.
