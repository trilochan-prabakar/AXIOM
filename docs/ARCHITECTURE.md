# AnswerPatch V1 Architecture

## Runtime components

- **Ingestion** extracts text from TXT, Markdown, PDF and DOCX with a 25 MiB per-file limit. Scanned-PDF OCR is not part of V1.
- **Version registry** stores immutable document versions with SHA-256 hashes and sentence-level evidence chunks.
- **Retriever** ranks latest-version chunks using a transparent lexical score. This is a reproducible baseline, not semantic embedding retrieval.
- **Generation adapter** uses extractive generation offline or an optional OpenAI-compatible chat-completions endpoint. Provider calls receive retrieved evidence only and must cite evidence IDs.
- **Claim store** records sentence-level claim occurrences and the evidence snapshots captured at answer creation.
- **Maintenance engine** detects stale evidence dependencies and conservatively revalidates claims against the latest source.
- **Repair workflow** accepts a user-approved replacement only if it exactly matches a sentence in the latest source version. It creates a new answer version, clones unaffected claim occurrences and their evidence snapshots, and records a repair event in one SQLite transaction.
- **FastAPI** exposes source upload, source history, question answering, maintenance, repair, answer history and audit events.
- **Streamlit** provides the local user interface for those workflows.
- **CLI** provides scriptable ingestion, retrieval, answer, maintenance, repair and history commands.

## Lifecycle

1. **Ingest** — a logical source receives immutable numbered versions. Each version is SHA-256 hashed and split into sentence-level evidence chunks.
2. **Retrieve** — query terms rank chunks from the latest version of the selected source.
3. **Generate and register** — the system creates an extractive answer or uses the configured generation adapter. The answer, sentence-level claim occurrences and evidence snapshots are persisted.
4. **Detect evolution** — a source revision creates a new document version. Added and removed chunk hashes are reported; previous content remains stored.
5. **Impact analysis** — claim occurrences are candidates for revalidation when their linked evidence belongs to a superseded document version.
6. **Revalidate** — the baseline checks the latest source for an exact or high-overlap match. This is a deterministic lexical rule, not an entailment model.
7. **Repair or abstain** — ambiguous claims remain unresolved. A user can approve a replacement only when its normalized text exactly matches a sentence in the latest source. A new answer version is committed with unaffected claims retained.
8. **Audit** — maintenance and repair events preserve decisions and method metadata. Repeated maintenance against the same source state does not append duplicate revalidation events.

## Data model

- Document → DocumentVersion → EvidenceChunk
- Answer → AnswerVersion → ClaimOccurrence → Claim
- ClaimOccurrence → EvidenceSnapshot → EvidenceChunk
- Answer → append-only MaintenanceEvent

The V1 schema is intentionally compact. Evidence groups, claim lineage, alternative/joint evidence semantics and semantic entailment are later-version work.

## Invariants

- Source versions, answer versions, evidence chunks, evidence snapshots and maintenance events are append-only, with SQLite triggers preventing updates/deletes on historical rows.
- Identical current source content is idempotent. Reintroducing a previously seen content version after a later revision creates a new version.
- A source change is an impact signal, not proof of falsity.
- Unaffected claim text and evidence snapshots are retained during approved repair.
- A repair must match current source evidence and requires explicit user approval.
- Ambiguous evidence results in review rather than speculative rewriting.
- The current answer pointer changes only after the new answer version and its claim/evidence records are committed in the same transaction.

## Interfaces

- Streamlit local UI: document upload, source history, question answering, evidence inspection, answer history, maintenance and approved repair.
- FastAPI: /health, /sources, /sources/{name}/versions, /ask, /sources/revise, /answers/{id}, /answers/{id}/versions, /answers/{id}/events, /answers/{id}/maintain, /answers/{id}/repair.
- CLI: init, add-source, revise-source, ask, search, create-answer, maintain, repair, show-answer, answer-history, sources, events.

## Known V1 boundaries

- Lexical retrieval rather than dense semantic retrieval.
- Sentence-level claim extraction rather than model-based atomic decomposition.
- Lexical revalidation rather than calibrated NLI.
- User-approved evidence-exact repair rather than autonomous generative repair.
- SQLite local-first persistence rather than multi-user PostgreSQL.
- No authentication, workspace isolation, OCR or scheduled background maintenance.
