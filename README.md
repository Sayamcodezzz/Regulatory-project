# RegulaCheck AI — Regulatory Affairs RAG Prototype

This project is a **preliminary, human-reviewed regulatory evidence-search system**, not a regulatory compliance certification or medical decision engine.

## Three isolated document types
- CSR synopsis: ICH E3 (Step 4, 30 November 1995), Section 2 and Annex I, fixed project source.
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
- React dashboard, document uploads, review queue, read-only guidelines and paired page evidence.
- Automated API/retrieval tests and GitHub Actions CI.

## Local development
From a fresh clone with Docker Compose v2 installed, run

```sh
docker compose up --build
```

Open http://localhost:5173 after the backend is healthy. The first launch requires network access and may take several minutes. No ZIP, administrator activation or .env file is required for a new local database.

- The backend checks the [ICH E3 PDF](https://database.ich.org/sites/default/files/E3_Guideline.pdf) against the exact SHA-256 of the supplied PDF. It extracts the seven supplied label passages from a pinned [GovInfo copy of 21 CFR 201.56](https://www.govinfo.gov/content/pkg/CFR-2025-title21-vol4/xml/CFR-2025-title21-vol4-sec201-56.xml). Page numbers follow screenshot order. The official text preserves paragraph numbering and punctuation where the original OCR was imperfect. No extra labeling sections are indexed.
- The source bytes and extracted text must match fixed checksums before BGE-small builds the 106 CSR and 10 label vectors in pgvector. A changed download stops startup. For a network failure, restore connectivity and rerun Compose. Inspect `docker compose logs backend` for details.
- The database and model cache persist across restarts. Existing verified databases and the earlier optional offline index in `backend/catalog/` remain supported. The cover-letter layout remains a nonbinding example.
- Compose generates a random database password in the dbpassword volume when POSTGRES_PASSWORD is unset. Preserve that volume alongside pgdata. For an existing deployment with an explicit password, keep its original .env. Set ADMIN_API_TOKEN for reviewer decisions and reopening saved reviews.

For US label reviews select PLR or legacy and a section. The supplied excerpts have limited coverage. Swagger is at http://localhost:8000/docs.

## Dashboard metrics

Each stored review counts as one uploaded document, including repeat submissions. Supporting PDFs are excluded. A risk is a scientific flag, an evidence gap or a check explicitly flagged for follow-up. Each rule counts once per review. The latest decision determines whether a risk remains open. Acknowledged and dismissed risks remain in the historical total. An unverified document with no findings is marked unverified without inventing risk counts.

The charts show all-time counts by document type or the last 7 or 30 days grouped by UTC upload date. The pending series reflects current decisions for that upload cohort. The dashboard and activity list show project-wide aggregate metrics and review identifiers. Filenames, full findings and reviewer notes are excluded. Reviewer access is required to reopen saved results outside the current browser session.

The embedding model is cached on first use. Set optional `GEMINI_API_KEY` only for authorized, nonconfidential data. External provider calls can transfer user text to the provider.

## Reviewing findings
CSR uses the fixed ICH E3 source. Label review uses only the supplied US FDA excerpts. A text match indicates a candidate field, never adequate scientific content. Check the paired excerpts, especially for missing values, scanned pages, and sections that span lines. Format exclusions rely on explicit conflicting CFR references and do not establish applicability.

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

## Scientific consistency review

Upload the report and, optionally, a verified supporting clinical PDF for the same study, population, version and indication. Use the study protocol, analysis report or a current product reference appropriate to the claim. The supporting PDF is scoped to one request. The review stores cited excerpts, source filename and SHA-256. This PDF does not enter the approved regulatory collection. Reviewers should confirm the source themselves. Never treat a matching sentence as proof of clinical accuracy.

- Explicit counts and percentages are checked using decimal arithmetic and the displayed precision. The checker also looks for invalid p-values, reversed confidence intervals, ratio estimates outside stated bounds, and significance wording inconsistent with a single explicit alpha and p-value.
- Claim extraction covers selected English sentence forms for treatment effects, endpoints, adverse events, approval, indications, contraindications, recommendations, doses and participant counts. Units are normalized for directly comparable masses. Absolute benefit or safety claims and explicit observational causal overstatements are marked for verification.
- BGE-small retrieves candidate statements by embedding similarity and word overlap within the current report and optional supporting PDF. Direct contradictions require matching normalized scope. Similar paraphrases with compatible qualifiers are screened with a pinned local MiniLM natural language inference model. Both directions must score at least 0.90 for contradiction. These are triage thresholds, not calibrated clinical probabilities. Evidence comes from actual passages. No free-form model verdict is used for the scientific flags.
- The first use of a qualifying paraphrase may download [MiniLM NLI](https://huggingface.co/cross-encoder/nli-MiniLM2-L6-H768). A missing inference model produces a warning when needed. Use the existing model cache volume. Only model files are fetched for these checks. The separate optional Gemini setting for guideline explanations can still send report excerpts externally.
- CSR checks operate on report text. Label checks target the selected section. Letter findings are advisory and never promote the layout example to clinical evidence. ICH E3 and FDA source filtering still governs the regulatory review. SCI findings use the same reviewer decision history.
- Limits include 200 recognized claims per document, three ranked candidates per paraphrase query, 20 NLI pairs and 40 scientific flags. Sentences spanning page boundaries, complex tables, implicit denominators, unrecognized paraphrases, adjusted statistics and OCR errors may be missed or produce false alarms. No flags is not a clearance decision.

### Reproduce the clinical benchmark

From backend with the full dependencies, configure TEST_DATABASE_URL for a disposable PostgreSQL database ending in _test and EVAL_DIR with the same e3.pdf and ocr1.txt through ocr7.txt used for the private benchmark. Save the seven public PDFs under CLINICAL_PDF_DIR with the names below. Run `PYTHONPATH=. pytest -s -q tests/clinical_pdf_eval.py`. Test source activation rolls back. No external generative API is used.

| Test file | Public PDF |
| --- | --- |
| newcsr_0.pdf | [Pfizer A6181202](https://cdn.pfizer.com/pfizercom/clinical%20trials/csr%20synopsis/A6181202_PDS_initial_redacted_plus-supplemental.pdf?VersionId=kgc5UmcaMY4_iykTtHUdGHfcbwQGTZx9) |
| newcsr_1.pdf | [Pfizer B0661025](https://cdn.pfizer.com/pfizercom/clinical%20trials/csr%20synopsis/B0661025%2520Public%2520Disclosure%2520Synopsis%2520.pdf?pl0.yKOBliSQbr.AfqER0ld1JEAxqfCK=) |
| newlabel_0.pdf | [FDA 208464](https://www.accessdata.fda.gov/drugsatfda_docs/label/2022/208464s014lbl.pdf) |
| newlabel_1.pdf | [FDA 022542](https://www.accessdata.fda.gov/drugsatfda_docs/label/2022/022542s007lbl.pdf) |
| newletter2_0.pdf | [FDA NDA 218197](https://www.accessdata.fda.gov/drugsatfda_docs/appletter/2023/218197Orig1s000ltr.pdf) |
| newletter2_1.pdf | [FDA NDA 216359 approval package](https://www.accessdata.fda.gov/drugsatfda_docs/nda/2023/216359Orig1s000Approv.pdf) |
| newletter_0.pdf | [FDA NDA 211321](https://www.accessdata.fda.gov/drugsatfda_docs/appletter/2019/211321Orig1s000ltr.pdf) |

Each checksum-verified original is processed once. The test creates four additional in-memory variants per file. One pair compares a re-rendered page with and without an altered claim against the original source. The other pair inserts a controlled example with and without a scientific inconsistency. The benchmark scores the targeted finding and page, including the supporting page for reference conflicts. It does not measure detection of unknown mistakes in the originals or overall clinical accuracy.

### Document-local consistency checks

Guideline retrieval remains scoped to approved ICH E3 material for CSR and FDA material for US label sections. COVER WATER remains a nonbinding layout reference. The checks below use report evidence and arithmetic. They never create or approve guideline records.

- The reader groups native PDF lines by orientation and position, links aligned count/percentage cells to explicit N headers, and checks rounding. It supports staggered headers, rotated text and repeated denominator groups. Review the cell count in the upload response. Zero cells means no table arithmetic was performed. Scans, split cells, footnote-specific denominators, means with SD, and tables continuing without headers need manual review. The limit is 5,000 eligible cells.
- Ordinary mean SE and two-sided normal z/p checks require explicit values in one sentence. Adjusted analyses, repeated fields and inequality bounds may be skipped. The reader also flags reported intensity subtotals that exceed the event total in a supported two-arm sentence.
- Local BGE retrieval pairs study termination months, competing abbreviation expansions, and statements implying presence or absence of events in the same stated arm. A matching table row can supply the opposing event count. Expansions are inferred only from the submitted text and optional supporting PDF. Ambiguous definitions, legitimate reuse of abbreviations, different studies and different time windows need human review. Retrieval scores rank passages and are not probabilities of error.

### Reproduce the additional six-PDF evaluation

Follow the private fixture setup above with a disposable PostgreSQL test database, pgvector and the full backend dependencies. Download the PDFs listed in [advanced_cases.json](backend/tests/advanced_cases.json) to ADVANCED_DIR as each key followed by .pdf. From backend run `PYTHONPATH=. pytest -s -q tests/advanced_pdf_eval.py`.

The test verifies source file hashes, checks 16 selected count/denominator/percentage triples, and runs six originals and 28 pairs of controls and in-memory edits through the review API. Each of two CSRs, two selected label sections and two administrative letters gets a mean SE, z/p, event and terminology probe. Four native tables also get a cell edit. Only the supplied guideline fixtures are seeded. These regression examples were used during development and do not establish clinical accuracy or performance on arbitrary PDFs.

### Download an issue report

After a review, select **Download issue report (PDF)**. The report includes scientific flags, missing evidence, source page references and a checklist of the other checks. COVER WATER stays a nonbinding example. A download uses saved findings without submitting the source document again.

The review response includes a review-specific `report_token`. Keep it private. The UI holds it in memory and sends it in the `X-Report-Token` header to `GET /api/reviews/{review_id}/report.pdf`. This copy excludes reviewer notes. To include saved decisions, enter the administrator token or reopen the review with it. The authenticated request uses `X-Admin-Token`. The ID alone grants no access.

The backend initializes the additional `review_exports` table on startup. Older reviews remain available through administrator access, with a notice if the original scope and warnings are unavailable. Generated PDFs are returned in memory. Handle downloaded reports as sensitive documents.

### Original PDF checks in Docker Compose

The main branch CI job brings up an empty Compose stack, attempts to verify four public PDFs against the original upload hashes, and submits test reports through the frontend proxy. It checks both CSR synopses, 17 individual sections of one PLR label, and COVER WATER as a nonbinding layout example. Test documents never enter the guideline index.

To repeat on a disposable stack, run the following from the repository root. This creates 20 reviews and one test decision. Use a separate project name and free ports 5173 and 8000.

```sh
export ADMIN_API_TOKEN=$(openssl rand -hex 32)
docker compose -p regulacheck-eval up --build --wait --wait-timeout 900
python -m pip install pymupdf==1.26.6 'httpx>=0.27,<1'
python backend/tests/compose_pdf_eval.py
docker compose -p regulacheck-eval down
```

For offline report inputs, pass a directory containing csr-a.pdf, csr-b.pdf, label.pdf and letter.pdf as the script argument. The same SHA-256 checks apply. The benchmark tests first evidence pages, two expected section absences, two known scientific flags, exports and review state. These results do not measure clinical correctness or regulatory approval.

CI uses the explicit `--allow-smoke` option because the FDA host sometimes returns HTTP 404 to cloud runners. If a download fails, the job prints a warning, names each generated input and checks its synthetic layout separately. A checksum mismatch still fails. The local command above is strict and requires all four originals.
