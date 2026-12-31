# Architecture decisions

- Shared API, parser, audit framework and (later) RAG infrastructure; isolated guideline scopes.
- Uploaded documents are evidence, not instructions. Samples are structurally illustrative only.
- ICH E3 Step 4 (30 Nov 1995) section 2 describes a brief synopsis, usually three pages, with numerical results. Annex I is an **example**, not a mandatory pixel-perfect layout.
- A standalone synopsis is not the entire integrated CSR. Sections 9–16 of ICH E3 describe the full report; do not flag missing full-CSR appendices in a standalone synopsis by default.
- Rule outcomes: PRESENT, NOT_FOUND, NOT_APPLICABLE, NOT_VERIFIABLE. Text presence only is never scientific adequacy.
- Unapproved guideline packs are never claimed to be compliant. Human review is always required.
- Seed rules are illustrative prompts subject to regulatory validation. Results include the source section and extracted evidence.
- Future workflow: upload -> extract page text -> metadata -> source-filtered hybrid retrieve -> deterministic checks -> grounded LLM interpretation -> citations -> human review -> report.
- Database scope keys: organization, document type, subtype, authority/jurisdiction, guideline version, approval status.
- Security: authentication, access controls, malware scanning, encrypted storage and retention policies must be added before processing confidential data.
