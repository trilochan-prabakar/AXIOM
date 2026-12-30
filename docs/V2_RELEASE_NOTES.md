# AnswerPatch V2.0.0 Release Notes

## Scope

V2 is the advanced general build on top of the complete V1 application. It adds claim/evidence reasoning, selective revalidation and validated repair without claiming the V4 research contribution.

## Added

- Atomic claim extraction with exact answer spans; optional provider-backed semantic decomposition.
- Logical claim identities, immutable claim versions and lineage candidates for rephrasing, splitting, merging and retirement.
- Alternative (OR) evidence groups restricted to distinct logical source documents.
- Joint (AND) evidence groups with stale required members treated as unresolved.
- Optional local Hugging Face NLI inference with entailment, contradiction and neutral outputs.
- Temperature scaling, held-out temperature fitting and expected calibration error.
- Current-version alternative evidence retrieval after evidence changes.
- Dependency-aware selective revalidation that uses chunk hashes to preserve unchanged evidence.
- Human-approved atomic-claim repair commits with source-version checks, NLI gating, exact span reconstruction and preserved sibling claims.
- SHA-256 hash-chained audit events and verification.
- V2 API, CLI and Streamlit workflows.
- Controlled comparison against full regeneration and expanded CI checks.

## Configuration

- Python 3.12+.
- Install base application: python -m pip install -e ".[dev]".
- Install local NLI dependencies: python -m pip install -e ".[nli]".
- Configure ANSWERPATCH_NLI_MODEL with a supported NLI model.
- Optional semantic extraction: ANSWERPATCH_CLAIM_EXTRACTION_MODE=semantic with the LLM provider variables configured.
- Configure a fitted calibration JSON using ANSWERPATCH_NLI_CALIBRATION. The default temperature is not calibrated.

## Safety and evaluation boundaries

- Without an NLI model, lexical overlap is used only for retrieval relevance; it never counts as semantic support. Semantic repair proposals require NLI. Verbatim source-evidence repair remains explicitly human approved.
- The deterministic claim extractor is not a semantic parser. Provider-backed extraction is optional and requires exact span preservation.
- The benchmark is a controlled workflow comparison, not a general factuality accuracy claim.
- V2 remains local-first and single-user; authentication, multi-user isolation and production hardening remain V3 scope.
