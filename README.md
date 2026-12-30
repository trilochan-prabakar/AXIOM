# AnswerPatch

**Atomic-Claim-Level Selective Revalidation and Repair of Previously Generated RAG Answers Under Source Evolution**

AnswerPatch is a research prototype for maintaining previously generated, source-grounded answers as their source documents change. It records immutable document and answer versions, decomposes answers into atomic claims, stores claim-to-evidence dependencies, detects source revisions, and selectively revalidates claims whose evidence changed.

> Research status: this repository starts with a deterministic, local-first maintenance engine. It does not claim that lexical matching is semantic entailment, and it does not silently rewrite an answer when evidence is ambiguous.

## What it does

- Register immutable versions of source documents (SHA-256).
- Split answer text into atomic sentence-level claims and persist their evidence links.
- Record the exact evidence snapshot used for each claim.
- Detect changed, added, and removed evidence when a source is revised.
- Identify affected claims through reverse dependencies.
- Revalidate each affected claim against current source text using explicit, inspectable rules.
- Preserve unaffected claims and create a new answer version only when a repair is accepted.
- Keep an append-only event history so prior answers remain reconstructable.

## Current implementation

The initial release is a Python 3.12 package using SQLite and the standard library. This keeps the core deterministic and easy to run. Semantic NLI and LLM-based repair are deliberately behind future interfaces; they are not simulated by keyword matching.

### Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate
# Linux/macOS: source .venv/bin/activate
python -m pip install -e ".[dev]"
answerpatch init --db answerpatch.db
answerpatch add-source --db answerpatch.db --name handbook --file examples/handbook_v1.txt
answerpatch create-answer --db answerpatch.db --question "What is the support window?" --text "Support is available Monday to Friday." --source handbook
answerpatch revise-source --db answerpatch.db --name handbook --file examples/handbook_v2.txt
answerpatch maintain --db answerpatch.db --answer-id 1
answerpatch show-answer --db answerpatch.db --answer-id 1
```

Run tests:

```bash
python -m pytest
```

## Design principles

1. **A source change is an impact signal, not proof that a claim is false.**
2. **Original versions are immutable.** Revisions append new records.
3. **Dependencies are explicit.** Revalidation starts from claims linked to changed evidence.
4. **Uncertainty is preserved.** Unsupported or conflicting claims become unresolved rather than being guessed.
5. **Repairs are auditable.** A repair creates a new answer version and an event linking old and new states.
6. **Unaffected claims are retained verbatim.**

## Current limitations

- Sentence-level extraction is a baseline, not a full atomic-claim decomposition model.
- The baseline validator uses conservative lexical/structural checks, not NLI or human-level entailment.
- Repair suggestions are deterministic and only use explicit candidate sentences from the current source. The engine refuses ambiguous cases.
- SQLite is the supported initial backend. PostgreSQL, vector retrieval, model-based validation, UI, and benchmark integrations are planned extensions.

## Research evaluation direction

Compare full-answer regeneration against dependency-aware selective revalidation on source-revision scenarios. Measure affected-claim detection precision/recall, unaffected-claim preservation, evidence validity, repair correctness, abstention quality, latency, and token/call savings. Report model-assisted results separately from deterministic baseline results.

## Repository layout

- `src/answerpatch/` — domain, storage, ingestion, impact analysis, validation, repair, orchestration, CLI.
- `tests/` — unit and end-to-end tests.
- `examples/` — small versioned source fixture.
- `docs/` — architecture and research protocol.

## License

No license has been selected yet.