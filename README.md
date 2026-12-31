# AnswerPatch

**Current release: V2.0.0**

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

See [V2.0.0 release notes](docs/V2_RELEASE_NOTES.md).

## V2 capabilities

V2 adds an advanced claim/evidence reasoning layer while retaining the complete V1 application:

- Deterministic atomic-clause extraction and claim lineage candidates across immutable answer versions.
- Explicit ALTERNATIVE (OR) and JOINT (AND) evidence groups, with SUPPORTS, CONTRADICTS and CONTEXTUALIZES relationships.
- Optional Hugging Face NLI validation with entailment, contradiction and neutral scores. Install with `python -m pip install -e ".[nli]"` and set `ANSWERPATCH_NLI_MODEL` to a supported NLI model. No model is downloaded implicitly.
- Optional provider-backed semantic claim decomposition. Set `ANSWERPATCH_CLAIM_EXTRACTION_MODE=semantic` to use the configured OpenAI-compatible LLM endpoint; the default is transparent deterministic decomposition.
- Human-approved V2 repair commits that recheck current source version and evidence validation before creating a new immutable answer version.
- Temperature scaling and expected calibration error utilities. Fit temperature on a held-out calibration set; the default temperature is not calibrated.
- Current-version alternative evidence retrieval when a linked evidence chunk has disappeared. Unchanged chunk hashes are preserved without revalidation.
- Selective revalidation, evidence-backed repair proposals and human approval before any repair is committed.
- A SHA-256 hash-chained V2 audit stream with verification endpoint.
- A controlled selective-maintenance versus full-regeneration benchmark.

Without an NLI model, validation explicitly uses the lexical baseline and does not claim semantic entailment. Read [V2 architecture](docs/V2_ARCHITECTURE.md) and [V2 evaluation protocol](docs/V2_EVALUATION.md) before interpreting results.

### V2 CLI

```bash
answerpatch --db answerpatch.db v2-register-claims --answer-id 1
answerpatch --db answerpatch.db v2-add-evidence-group --answer-id 1 --claim-ordinal 0 --group-type ALTERNATIVE --members-json '[{"evidence_chunk_id":1,"relationship":"SUPPORTS"}]'
answerpatch --db answerpatch.db v2-validate-claim --answer-id 1 --claim-ordinal 0
answerpatch --db answerpatch.db v2-revalidate --answer-id 1
answerpatch --db answerpatch.db v2-repair-proposals --answer-id 1 --claim-ordinal 0
answerpatch --db answerpatch.db v2-commit-repair --answer-id 1 --claim-ordinal 0 --evidence-chunk-id 12
answerpatch --db answerpatch.db v2-audit-verify
answerpatch --db answerpatch.db v2-evaluate --output v2-evaluation.json
answerpatch --db answerpatch.db v2-fit-calibration --input calibration-data.json --output nli-calibration.json
```

### V2 API

- POST /v2/answers/{id}/claims
- POST /v2/answers/{id}/evidence-groups
- POST /v2/answers/{id}/claims/{ordinal}/validate
- POST /v2/answers/{id}/revalidate
- POST /v2/answers/{id}/claims/{ordinal}/repair-proposals
- POST /v2/answers/{id}/repair
- GET /v2/audit/verify
- GET /v2/audit/events

## V3 development status

V3 development is active on the `v3-development` branch. The branch adds a SQLAlchemy/Alembic persistence foundation, PostgreSQL CI coverage, authenticated workspaces, a separate authenticated multi-workspace Streamlit UI, document versioning, extractive answers and durable revalidation jobs. The V3 UI supports first-time bootstrap, sign-in, invitation acceptance, workspace switching/creation, queued document ingestion with job-status refresh, Q&A, answer history, evidence inspection, revalidation jobs, evidence-checked repair and audit verification. It talks only to the authenticated V3 API and does not replace or modify the V1/V2 local UI. V3 is not yet a released production-ready replacement for V1/V2. The current V3-only deployment boundary and known gaps are documented in [V3 deployment](docs/V3_DEPLOYMENT.md), with the release gates in [V3 acceptance](docs/V3_ACCEPTANCE.md), [V3 release notes](docs/V3_RELEASE_NOTES.md) and [V3 evaluation](docs/V3_EVALUATION.md).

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

The Compose deployment runs the authenticated V3 application surface with PostgreSQL, a durable worker and the separate V3 Streamlit UI. Configure the deployment secrets first:

```bash
cp .env.example .env
# Set strong ANSWERPATCH_POSTGRES_PASSWORD and ANSWERPATCH_BOOTSTRAP_TOKEN values in .env.
docker compose up --build -d
docker compose ps
```

- V3 Streamlit UI: http://127.0.0.1:8501
- V3 API health: http://127.0.0.1:8000/v3/health
- The V3-only Compose profile disables legacy routes and the interactive API schema; use the V3 API reference in [V3 deployment](docs/V3_DEPLOYMENT.md).
- Complete the one-time owner/workspace setup in the UI's **First-time setup** tab, then remove `ANSWERPATCH_BOOTSTRAP_TOKEN` from the runtime environment and restart the API.

PostgreSQL data is stored in the persistent `answerpatch-postgres` volume. The legacy V1/V2 Streamlit interface remains available separately with `streamlit run src/answerpatch/ui.py` when running the local SQLite application.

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
