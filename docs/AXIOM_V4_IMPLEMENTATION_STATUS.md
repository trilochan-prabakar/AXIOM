# AXIOM V4 — Implementation Status and Reproducibility

**Research title:** Qualifier-Sensitive Claim-Lineage Reconciliation for Persistent RAG Answers under Source Evolution.

This status separates implemented software from claims that still require research evidence.

## Implemented

| Area | Implementation | Status |
|---|---|---|
| Claim representation | Typed proposition, qualifier cues, explicit OBSERVED / EXPLICITLY_ABSENT / UNASSESSED states | Implemented; extraction remains heuristic |
| Identity model | Separate lineage, proposition-version and answer-occurrence records | Implemented |
| Reconciliation | Deterministic scoring, global matching, typed transitions, qualifier deltas and abstention | Prototype v0.4; not research-validated |
| Structural lineage | Split and merge transitions with multi-endpoint records | Implemented |
| Persistence | Append-only reconciliation, transition, evidence, proposal and repair-commit ledgers | Implemented |
| Evidence | AND/OR support groups, versioned passage relationships, validation history | Implemented |
| Source evolution | Passage correspondence, modified/replaced/added/withdrawn records and stale-support invalidation | Implemented |
| Revalidation | Affected support identification and support-state updates | Implemented prototype; broad evaluation outstanding |
| Answer repair | Latest-source candidate extraction, calibrated NLI gate, editor approval, immutable answer version and lineage reconciliation | Implemented gated prototype |
| API | Workspace-scoped V4 reconciliation, evidence, source-transition and repair endpoints | Implemented |
| Benchmark | Exact, fuzzy, V2, hybrid, optional NLI/embedding/LLM and answer-maintenance proxy | Implemented; development diagnostics only |
| Natural-language dataset tooling | Versioned annotation protocol, strict JSONL episode validation, endpoint checks, source/template split-leakage checks, mandatory HTTPS citation metadata for public-source-derived episodes, SHA-256 manifest utility, CLI validation command, 30-episode development corpus, blind annotation packet export, submission validation, episode-graph agreement utilities and CLI commands for export/validation/agreement | Pilot is structurally validated; semantic correctness, independent annotation and generalization are not established |

## Persistence and API

Additive V4 migrations:
- 0005_v4_claim_lineage — lineage, proposition-version, occurrence, reconciliation and evidence tables.
- 0006_v4_occurrence_surface_text — preserves answer-occurrence wording independently.
- 0007_v4_evidence_source_versions — ties evidence transitions to exact source-version pairs.
- 0008_v4_repair_ledger — append-only repair proposals and commits.

Reconciliation/evidence operations require at least workspace member access. Repair proposal and commit endpoints require editor access. Workspace and answer ownership are checked.

## Reconciliation semantics

The current deterministic reconciliation algorithm is `axiom-v4-qualifier-sensitive-heuristic-0.4`. Version 0.4 adds identifier-aware tokenization, explicit source-change cue handling for supersession and split groups, more precise scope and geography extraction, vague-duration abstention, and targeted contradiction/value-change rules on top of version 0.3 retirement and clause-scope safeguards. The persistent service uses the same algorithm version in its idempotency lookup.

- UNCHANGED/PARAPHRASE preserve proposition-version identity while creating answer occurrences with their own surface wording.
- Material one-to-one changes create a new proposition version within a continuing lineage when continuity is supported.
- Split, merge, new and inconclusive targets receive new lineages where identity cannot safely be inherited; transition records preserve multi-endpoint relationships.
- INCONCLUSIVE is explicit; missing qualifier extraction is UNASSESSED, not proof of absence.
- WITHDRAWAL is emitted only when explicit per-claim retirement evidence is supplied. Absence from the current claim set alone yields INCONCLUSIVE; the CLI accepts a retirement_evidence index-to-evidence object.
- Explicit supersession cues are admitted into candidate generation only when shared proposition content is sufficient.

The lexical qualifier extractor does not reliably resolve every implicit entity, scope, time, geography, condition or modality construction. The unmatched-claim policy is conservative: omitted claims are INCONCLUSIVE unless explicit retirement evidence is provided. The pilot dataset records p14 retirement context with its exact previous-claim index; its provenance remains researcher-authored and is not independent verification.

## Repair safety

Repair proposals require an available and calibrated NLI validator (AXIOM_NLI_MODEL plus AXIOM_NLI_CALIBRATION). Candidate evidence is checked against the latest source version. A proposal is not committed until an editor explicitly approves it. Commit creates a new answer version, reconciles it against the previous version, records current supporting evidence and advances the current-version pointer. If the model or calibration is unavailable, the system abstains.

## Development benchmark results — do not overinterpret

Latest successful CI benchmark artifact:
- 85 deterministic template-generated claim-pair examples.
- AXIOM V4: 1.00 micro-F1 and macro-F1 on this fixture; 1.00 on its diagnostic test split.
- Exact normalized baseline: 0.1961 micro-F1.
- Fuzzy baseline: 0.2000 micro-F1.
- Existing V2 lineage baseline: 0.3684 micro-F1.
- Hybrid exact-plus-V2 baseline: 0.3684 micro-F1.
- Five synthetic answer-maintenance cases: all methods achieved exact answer match; full-regeneration proxy processed 20 claims, while fuzzy selective repair and AXIOM selective repair each processed 10.

**Critical qualification:** the claim-pair fixture reuses template families across service-entity splits. These numbers are regression diagnostics, not leakage-resistant held-out generalization evidence, natural-language performance or proof of research superiority. The maintenance fixture is a source-only proxy, not a live RAG generation experiment. NLI, embeddings and LLM judge were not configured in this run.

## Latest annotation-pilot CI verification

The latest pull-request workflow for the annotation-pilot commits completed successfully:
- PR workflow #637: https://github.com/trilochan-prabakar/AXIOM/actions/runs/53260330132
- All workflow steps passed, including compilation, PostgreSQL migration checks, the full unit/integration/end-to-end test command, V4 benchmark generation/evaluation, V3 checks, backup/restore, Compose validation and Docker image build.
- Push workflow #636 was still pending at the time of this status update: https://github.com/trilochan-prabakar/AXIOM/actions/runs/53260324995

This CI result validates the repository's automated engineering checks at the tested commit. It does not validate the semantic correctness of the AI review labels or establish research generalization.

## CI and engineering verification

Latest successful workflow on v4-development: 169 tests passed; reproducible application demo, reference evaluation, V2 selective-maintenance benchmark, V4 benchmark generation/evaluation, V3 performance/evaluation checks, PostgreSQL backup/restore, Docker Compose validation and Docker image build all passed. One third-party Starlette/httpx deprecation warning remains; the Alembic path-separator warnings were removed.

## Independent annotation tooling

`src/axiom/v4_annotation.py` provides deterministic blind packet construction that excludes gold edges and rationales, binds each packet row to a SHA-256 episode digest, validates one annotator's submission and computes exact episode-graph agreement plus nominal Cohen's kappa for two distinct annotator IDs. Tests cover packet determinism, gold-label exclusion, tamper detection, complete episode coverage, qualifier span validation and agreement calculations. These utilities support the protocol; they do not supply annotators, verify real-world independence or establish semantic correctness. Raw submissions and adjudicated outcomes must be retained separately.

## Dataset provenance validation

The JSONL validator now requires every `public_source_derived` episode to carry a source object with non-empty publisher, title, absolute HTTPS URL and precise locator fields. If source metadata is supplied for another provenance class, it is validated using the same shape. This is a structural traceability check only: it does not verify the source's continued availability, license compatibility, the accuracy of the derived claim, or the correctness of the researcher-assigned label.

## Researcher-authored pilot — scope and limitations

`data/v4_researcher_pilot.jsonl` contains 20 deliberately authored development episodes spanning all 13 canonical transition labels. `data/v4_public_source_seed.jsonl` adds four development episodes derived from NIST's official CSF 1.1-to-2.0 transition FAQ. `data/v4_kubernetes_source_seed.jsonl` adds six development episodes derived from the official Kubernetes Deprecated API Migration Guide, covering API retirement, field decomposition/renaming, replacement, a documented semantic reversal and a default-value change. The two public-source files use separate source groups; scenario families are distinct within each source group. Every row is marked `researcher_labelled`; the 20-example pilot is `researcher_authored`, while the NIST and Kubernetes seeds are `public_source_derived`. All three datasets are development-only. These examples exercise traceable provenance metadata and selected transition structures, but their gold labels are researcher-labelled, not independently annotated or adjudicated, calibrated or held out. Their inclusion is not evidence of model accuracy or research generalization.

The regression tests check structural validity, label coverage, source traceability, split assignment and deterministic manifest generation. They do not verify that the gold labels are semantically correct.

## Related-work audit

A preliminary primary-source audit has been added in `docs/AXIOM_V4_RELATED_WORK_AUDIT.md`. It identifies ERASE (Findings of NAACL 2025) and EvoLog (2026 preprint) as close neighboring work on evolving knowledge and RAG source validity. The working V4 contribution is therefore constrained to qualifier-sensitive claim-lineage reconciliation and answer/evidence correspondence; novelty remains unproven pending full feature-level comparison, further primary-source review and independent evaluation. No first/unique/superiority claim is made.

## Research phases

| Phase | Status |
|---|---|
| 1 — Research specification | Locked; this specification is authoritative |
| 2 — Architecture and formal model | Prototype implemented; formal review remains |
| 3 — Benchmark and ground truth | Protocol and dataset-validation tooling implemented; natural-language collection and independent annotation outstanding |
| 4 — Baselines | Exact/fuzzy/V2/hybrid implemented; NLI/embedding optional; LLM judge opt-in |
| 5 — Proposed method | Prototype implemented; calibration/ablation outstanding |
| 6 — Evidence and lineage | Prototype implemented |
| 7 — Selective revalidation | Core path implemented; end-to-end evaluation outstanding |
| 8 — Answer repair | Calibrated-NLI/editor-gated prototype implemented; independent evaluation outstanding |
| 9 — Integration and regression | CI green |
| 10 — Experimental evaluation | Not complete |
| 11 — Independent reproduction | Not complete |
| 12 — Research closeout | Not complete |

## Required before research completion

1. Expand the benchmark with multiple independently written templates per transition category.
2. Create annotation guidelines and obtain independent labels/adjudication.
3. Freeze thresholds using calibration data only; keep a truly template/source-disjoint test set.
4. Configure and calibrate NLI; run embedding and LLM-judge baselines with model/version/cost records.
5. Add ablations for qualifier features, global assignment, abstention and split/merge.
6. Evaluate end-to-end source/answer/evidence maintenance, including full regeneration and selective repair.
7. Report confidence intervals, statistical tests, failure cases and limitations.
8. Reproduce the final results in a clean environment with exact commit and configuration.
9. Verify all related-work references against primary sources and complete the paper.

No global novelty or comparative superiority claim is made by this status report.


## AI-assisted review pilot — provisional only

Two separately phrased AI review passes were recorded for the existing 30 development episodes under `research/`. They agree on all 30 episode graphs (exact agreement 1.0; nominal Cohen's kappa 1.0). This is an internal same-model consistency check, **not** independent human annotation or independent statistical sampling. The assistant had already inspected the original researcher-labelled data in this workflow, so the review was not blind. Original labels were not overwritten. No semantic correctness, generalization, calibration, or held-out test performance is established. See `research/v4_ai_annotation_agreement.json` for limitations and `research/v4_ai_annotation_adjudication.json` for provisional consensus.
