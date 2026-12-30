# AnswerPatch

**Atomic-Claim-Level Selective Revalidation and Repair of Previously Generated RAG Answers Under Source Evolution**

AnswerPatch maintains previously generated, source-grounded answers as their source documents evolve. It stores immutable source and answer versions, records claim-to-evidence provenance, detects source changes, and selectively revalidates claims whose evidence may have changed.

V1 is a local-first application with a Streamlit interface, FastAPI service, CLI, SQLite persistence, document ingestion, retrieval, grounded answer generation, source versioning and maintenance audit history.

## V1 capabilities

- Ingest TXT, Markdown, PDF and DOCX files (25 MiB per-file limit).
- Create immutable, SHA-256-addressed source versions.
- Extract text from PDF and DOCX; empty or unsupported documents are rejected.
- Split documents into sentence-level evidence chunks.
- Retrieve evidence using a transparent lexical ranking baseline.
- Generate extractive answers offline, or use an optional OpenAI-compatible chat-completions endpoint.
- Store answer versions, sentence-level claim occurrences and evidence snapshots.
- Detect added and removed evidence chunks after source revision.
- Revalidate claims against the latest source version.
- Preserve original answers and flag ambiguous claims rather than silently rewriting them.
- Inspect sources, answers, answer history and maintenance events.
- Use the Streamlit UI, FastAPI API or CLI.
- Run locally or with Docker Compose.

## Quick start

Python 3.12+ is required.

```bash
python -m venv .venv
# Windows: .venv\\Scripts\\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"
answerpatch --db answerpatch.db init
answerpatch --db answerpatch.db add-source --name handbook --file examples/handbook_v1.txt
answerpatch --db answerpatch.db ask --source handbook --question "When is support available?"
answerpatch --db answerpatch.db sources
```

Launch the interface:

```bash
streamlit run src/answerpatch/ui.py
```

Launch the API separately:

```bash
uvicorn answerpatch.api:app --reload
```

API documentation is available at `/docs`.

## Optional LLM generation

Without provider configuration, AnswerPatch uses clearly labelled extractive generation. To enable an OpenAI-compatible endpoint, set:

```bash
ANSWERPATCH_LLM_BASE_URL=https://your-provider.example/v1
ANSWERPATCH_LLM_API_KEY=your-key
ANSWERPATCH_LLM_MODEL=your-model
```

The adapter sends only retrieved evidence and asks the model to cite evidence IDs. Provider output is persisted with its retrieval evidence. Never commit API keys to Git.

## Source evolution workflow

1. Ingest a source.
2. Ask a question and inspect the retrieved evidence.
3. Revise the source by uploading changed content under the same source name.
4. Run maintenance for the answer ID.
5. Inspect the per-claim decision and audit event.
6. For an approved replacement, use the repair workflow with a sentence that exactly matches the latest source. The engine validates the evidence and commits a new answer version while preserving other claims.
7. Retrieve the original answer and its history.

A source change is an impact signal, not proof that a claim is false. V1's validator uses deterministic lexical/structural checks, not semantic entailment. Unsupported or ambiguous claims are marked unresolved; V1 does not invent repairs.

## CLI

```bash
answerpatch --db answerpatch.db add-source --name handbook --file examples/handbook_v1.txt
answerpatch --db answerpatch.db ask --source handbook --question "When is support available?"
answerpatch --db answerpatch.db revise-source --name handbook --file examples/handbook_v2.txt
answerpatch --db answerpatch.db maintain --answer-id 1
answerpatch --db answerpatch.db show-answer --answer-id 1
answerpatch --db answerpatch.db answer-history --answer-id 1
answerpatch --db answerpatch.db repair --answer-id 1 --claim-ordinal 0 --replacement "Support is available Monday to Saturday." --source handbook
answerpatch --db answerpatch.db events --answer-id 1
answerpatch --db answerpatch.db evaluate --output evaluation.json
```

## Docker

```bash
docker compose up --build
```

- Streamlit: http://localhost:8501
- API: http://localhost:8000
- API schema: http://localhost:8000/docs

The database is stored in the persistent `answerpatch-data` volume.

## Tests

```bash
python -m pytest
ruff check .
```

## Security

Read [docs/SECURITY.md](docs/SECURITY.md) before deployment. V1 is local-first and has no authentication; do not expose its ports to untrusted networks.

## V1 limitations

- Retrieval is lexical; semantic embeddings and reranking are later-version work.
- Claim extraction is sentence-level, not full semantic atomic decomposition.
- Evidence validation is a conservative deterministic baseline, not NLI.
- Alternative and joint evidence groups are not implemented in V1.
- Repairs require explicit user approval and an exact match to a sentence in the latest source; V1 does not generate speculative replacements.
- SQLite is the V1 persistence backend.
- OCR for scanned PDFs is not included.
- Authentication and multi-user isolation are not included in this local-first release.

## Engineering invariants

1. Historical source versions are never overwritten.
2. Historical answer versions are never overwritten.
3. Evidence snapshots retain the text and hash used at answer creation.
4. A changed source does not automatically invalidate a claim.
5. Ambiguous revalidation results remain unresolved.
6. Maintenance does not silently alter the stored answer.
7. Identical source content is idempotent.

## Repository structure

- `src/answerpatch/` — domain engine, storage, ingestion, retrieval, API, UI and CLI.
- `tests/` — unit, integration and workflow tests.
- `examples/` — versioned demonstration sources.
- `docs/` — architecture and evaluation protocol.

## License

No open-source license has been selected. Until one is added, standard copyright applies.
