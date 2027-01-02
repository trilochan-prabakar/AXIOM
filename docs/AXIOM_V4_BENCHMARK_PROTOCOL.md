# AXIOM V4 — Natural-Language Benchmark Protocol

**Research title:** Qualifier-Sensitive Claim-Lineage Reconciliation for Persistent RAG Answers under Source Evolution.  
**Protocol version:** 0.2  
**Status:** Protocol updated after the 30-episode development pilot and AI-assisted review. The 600-episode collection target and source-disjoint sealed evaluation requirements remain unmet. AI annotation and AI adjudication are the accepted annotation workflow; human annotators are not a project prerequisite.  
**Target branch:** `v4-development`

## 1. Purpose

This protocol defines how AXIOM V4's synthetic regression fixture will be supplemented by a natural-language claim-lineage benchmark. The benchmark is intended to test whether qualifier-sensitive reconciliation distinguishes wording variation from proposition changes, structural transformations and evidence-state changes.

The protocol is not itself evidence of performance, independent annotation, dataset provenance or novelty. Those claims require completed collection, annotation and audit records.

## 2. Unit of analysis

The primary unit is a **reconciliation episode** containing:

- an ordered set of prior atomic claim occurrences;
- an ordered set of current atomic claim occurrences;
- source-version context sufficient to interpret the transition;
- zero or more evidence passages for each source version;
- one or more gold transition edges;
- an annotation rationale and ambiguity assessment.

A transition edge has this schema:

```json
{
  "source_indices": [0],
  "target_indices": [1],
  "relation": "QUALIFICATION",
  "rationale": "The current claim adds an explicit access condition."
}
```

Indices are zero-based and refer to the claim arrays in the same episode. Empty source indices represent NEW; empty target indices represent WITHDRAWAL. SPLIT and MERGE use multiple endpoints. An episode may contain multiple independent edges.

## 3. Canonical label set

The benchmark must use the canonical taxonomy in the authoritative research specification:

- UNCHANGED
- PARAPHRASE
- REFINEMENT
- QUALIFICATION
- FACTUAL_MODIFICATION
- POLARITY_OR_MODALITY_CHANGE
- CONTRADICTION
- SUPERSESSION
- SPLIT
- MERGE
- WITHDRAWAL
- NEW
- INCONCLUSIVE

Annotators must not invent new top-level labels. If a case is outside the taxonomy, mark it for protocol review and do not silently force a label.

## 4. Annotation decision rules

### 4.1 Identity and wording

- UNCHANGED: normalization-level wording variation only; no proposition-level change.
- PARAPHRASE: different wording with the same asserted proposition and relevant truth conditions.
- REFINEMENT: the current claim adds compatible specificity while retaining the prior claim's meaning.
- Do not label a pair PARAPHRASE solely because it has high lexical or embedding similarity.

### 4.2 Qualifiers and factual content

- QUALIFICATION: a truth-condition-bearing temporal, geographic, scope, conditional or comparable qualifier is added, removed or changed, without a better-fitting factual-modification or polarity label.
- FACTUAL_MODIFICATION: an asserted value, unit, comparator, entity, relation or factual attribute changes.
- POLARITY_OR_MODALITY_CHANGE: polarity or modal force changes without a sufficiently supported CONTRADICTION label.
- Record the exact span and type of each observable qualifier. Distinguish OBSERVED, EXPLICITLY_ABSENT and UNASSESSED. Missing information is UNASSESSED, not EXPLICITLY_ABSENT.

### 4.3 Contradiction and supersession

- CONTRADICTION requires incompatible assertions under the same relevant scope and conditions. A changed value is not automatically a contradiction if the claims may refer to different periods or contexts.
- SUPERSESSION requires contextual evidence that the later claim replaces or retires the earlier one. A newer timestamp alone is insufficient.

### 4.4 Structural transitions

- SPLIT: one prior claim is represented by two or more current claims whose combined content accounts for the prior proposition.
- MERGE: one current claim combines two or more prior claims.
- Do not infer a split or merge from shared subject words alone.
- Preserve all participating endpoints in one multi-endpoint edge.

### 4.5 New, withdrawn and inconclusive

- NEW: no supported predecessor exists in the compared prior set.
- WITHDRAWAL: no supported continuation exists in the current set and explicit retirement/absence evidence supports the removal. The episode must carry a `retirement_context` object with provenance, evidence and the exact previous-claim indices it covers. Absence from the current claim array alone is insufficient. Do not use WITHDRAWAL as a fallback for a difficult match.
- INCONCLUSIVE: evidence is insufficient, ambiguous or conflicting. Annotators must state what additional context would resolve the case.

## 5. Qualifier annotation fields

For every claim, annotate where applicable:

- numeric value, unit and comparator;
- temporal scope;
- geographic scope;
- quantifier and population scope;
- condition or exception;
- polarity;
- modality;
- entity and relation;
- extraction certainty and exact supporting text span.

Use the following status values for each qualifier family:

- OBSERVED — an explicit value/span is present;
- EXPLICITLY_ABSENT — the annotation context supports that the qualifier is absent;
- UNASSESSED — it cannot safely be determined from available text.

Do not convert an unmentioned qualifier into an explicit absence.

## 6. Dataset composition targets

The initial collection target is **at least 600 episodes**, subject to feasibility and quality gates. These are collection targets, not completed counts.

| Category family | Target minimum |
|---|---:|
| Unchanged and paraphrase | 80 |
| Refinement and qualification | 80 |
| Numeric, unit and comparator modification | 60 |
| Temporal and geographic changes | 60 |
| Scope and conditional changes | 60 |
| Polarity, modality and contradiction | 60 |
| Supersession | 40 |
| Split and merge | 60 |
| New and withdrawal | 60 |
| Ambiguous / inconclusive / hard negatives | 100 |

An episode may satisfy more than one descriptive coverage tag, but it has one adjudicated transition graph. Report actual counts by canonical relation and qualifier family after collection.

## 7. Source and provenance requirements

Each episode must carry:

- stable episode ID;
- source provenance class;
- source identifier or a documented synthetic-authoring identifier;
- source-version identifiers or explicit controlled-context identifiers;
- collection date;
- license / reuse status where applicable;
- claim text and offsets where source text is retained;
- evidence passage identifiers and hashes where applicable;
- authoring and annotation history.

Permitted provenance classes must remain distinct:

1. public-source-derived, with retrievable citation and reuse review;
2. researcher-authored natural-language scenario;
3. controlled synthetic transformation;
4. adapted scenario, with its source and transformation disclosed.

Do not describe researcher-authored examples as independently sourced. Do not describe any labels as independently adjudicated until the adjudication has actually occurred. Do not include private, confidential or personally identifying source material.

Public-source reuse and attribution handling for the current 29 source-derived episodes is summarized in [Dataset Provenance and Source-License Review](AXIOM_V4_DATA_PROVENANCE_AND_LICENSES.md). This is not legal advice; page-level third-party marks and final redistribution terms must still be checked.

## 8. Split design and leakage prevention

The benchmark must not split only by entity name while reusing the same sentence templates across partitions.

Before annotation is complete, assign source groups and scenario families to partitions:

- development: method development and debugging;
- calibration: threshold and abstention calibration only;
- test: sealed until the method, label mapping and thresholds are frozen.

Group related source documents, paraphrase families, entities, scenario authors and transformation templates so near-duplicates cannot cross partitions. Where feasible, use domain-disjoint and source-disjoint grouping. Document unavoidable overlap explicitly. The dataset validator enforces disjointness not only for declared source-group and scenario-family IDs, but also for canonicalized source URLs and case-folded, whitespace-normalized claim text across partitions. These automated checks catch common relabeling and exact-text leakage paths; they do not establish semantic independence or detect every paraphrase/template overlap.

The test set must not be used to choose thresholds, features, prompts, model versions or label mappings. Any test-driven change creates a new method version and requires a new held-out test set.

## 9. Annotation and adjudication

### AI-first annotation and adjudication path

Human annotators are not required. The benchmark uses AI annotation as its default reference-labeling workflow, with explicit provenance and adjudication controls.

1. Freeze and hash the episode corpus, canonical taxonomy and annotation guideline before annotation.
2. Generate two blind annotation packets that exclude existing labels, AXIOM predictions and model evaluation outputs.
3. Run two separately prompted AI annotation passes. Prefer distinct model families/providers where available. If only one model family is used, treat the result as same-model consistency, not independent model agreement.
4. Preserve both raw outputs immutably. Record model/provider/version, prompt hash, run timestamp, decoding parameters where available, corpus revision/hash and whether prior labels, implementation details or predictions were visible.
5. Compare complete transition graphs, endpoint indices, relation labels and qualifier assessments. Report exact episode-graph agreement, per-relation disagreement and adjudication rate. Cohen's kappa may be reported as a descriptive nominal statistic but is not evidence of semantic correctness.
6. Run a separately prompted AI adjudication pass on disagreements. The adjudicator receives the episode text, guideline and competing labels, but not AXIOM predictions. It must provide an evidence-linked rationale for the selected graph or retain INCONCLUSIVE when evidence is insufficient.
7. Preserve the raw passes and adjudication output as separate immutable artifacts. The adjudicated dataset must retain per-episode annotation status and method metadata.
8. Mark AI-produced labels `annotation_status: "ai_assisted_provisional"` and record `annotation_method`. Never mark AI outputs as human-independent annotations or human-adjudicated labels.
9. Freeze a source-disjoint test partition before method/threshold selection. The AI reference labels for that partition must be generated without access to AXIOM predictions, development labels or test scores. Evaluate once after the method is frozen; any test-driven change requires a new holdout.

The resulting reference set is called **AI-adjudicated reference labels**. It is not human ground truth. If two passes share a model family or context, disclose that dependence. This protocol removes the need for human annotators but does not remove the need for independent source separation, provenance, reproducibility or leakage controls.


## 10. Required baseline fairness

Every method must receive identical episode inputs and the same source/context information. Record:

- method and software version;
- model identifier and exact revision where relevant;
- prompts and decoding parameters for generative judges;
- thresholds and calibration dataset;
- runtime, hardware and dependency versions;
- token/API cost where applicable;
- errors, timeouts and unavailable conditions.

Required baselines are exact normalized matching, fuzzy matching, embedding similarity, NLI-based matching, LLM-as-judge, existing V2 lineage, a fair hybrid, and ablations of AXIOM V4. Do not report an optional baseline as evaluated unless it actually ran on the same examples.

### Implemented adapter capability audit

The current adapters do not all solve the same transition-graph task. Their output spaces must be disclosed alongside aggregate scores; a low score from a method that cannot emit a gold relation is not a clean comparison of semantic matching quality.

| Adapter | Pairing strategy | Relations it can emit | Structural split/merge | Abstention |
|---|---|---|---|---|
| Exact normalized | Greedy exact normalized one-to-one | UNCHANGED, WITHDRAWAL, NEW | No | No |
| Fuzzy greedy | Greedy lexical/sequence one-to-one | PARAPHRASE, WITHDRAWAL, NEW | No | No |
| Existing V2 lineage | Existing V2 candidate lineage | UNCHANGED, PARAPHRASE, SPLIT, MERGE, WITHDRAWAL, NEW (as adapted) | Yes, when V2 emits structural edges | No explicit INCONCLUSIVE edge |
| Hybrid exact + V2 | Exact one-to-one first, then V2 on leftovers | Same as adapted V2 | Yes, when V2 emits structural edges | No explicit INCONCLUSIVE edge |
| NLI semantic | Maximum-weight one-to-one assignment | CONTRADICTION, PARAPHRASE, QUALIFICATION, INCONCLUSIVE, WITHDRAWAL, NEW | No | Pair-level INCONCLUSIVE only when assigned |
| Embedding similarity | Cosine-threshold one-to-one assignment | PARAPHRASE, WITHDRAWAL, NEW | No | No |
| LLM-as-judge | Confidence-threshold one-to-one assignment | Judge-returned pair relation, plus WITHDRAWAL and NEW for unmatched endpoints | No | Depends on judge relation vocabulary; no multi-endpoint assignment |
| AXIOM V4 | Qualifier-sensitive reconciliation with multi-endpoint transitions | Full V4 transition taxonomy, including INCONCLUSIVE and structural transitions | Yes | Yes |

The matrix describes the current code paths, not an intrinsic limit of the underlying model families. In particular, the NLI, embedding and LLM adapters use one-to-one maximum-weight matching, while exact and fuzzy adapters are intentionally simple controls. The V2 adapter can produce split/merge edges, but inherits V2's candidate-generation and relation taxonomy. The current aggregate benchmark therefore mixes methods with unequal relation coverage and different assignment constraints.

For this reason:
- Report per-relation metrics and each adapter's supported output space, not only pooled micro/macro-F1.
- Treat zero split/merge recall as uninformative for adapters that cannot emit those relations, and do not compare their structural capability as though they had been tested.
- Do not claim V4 superiority from the current 20-episode diagnostic: labels are provisional, the sample has no gold split/merge cases, and several baseline adapters have narrower output spaces.
- A fair follow-up should add a clearly specified structural-capable comparator or ablation, and evaluate all methods on relation-balanced, independently reviewed episodes. Any adapter extension must be frozen before the next untouched test partition is labelled or scored.

## 11. Metrics and reporting

Report, at minimum:

- micro-F1 and macro-F1 over transition edges;
- per-class precision, recall and F1;
- exact episode-level graph match;
- qualifier-family detection and classification metrics;
- false-paraphrase rate on qualifier-changing cases;
- false factual-change rate on paraphrases;
- split/merge edge precision, recall and F1;
- abstention coverage and selective risk;
- contradiction and supersession precision/recall;
- confidence intervals and paired significance tests where appropriate;
- per-domain and per-source-group results;
- error examples and adjudication notes.

State whether metrics are edge-level or episode-level. Do not pool all examples as a substitute for the sealed test result. Report calibration separately from discrimination.

## Real-provider answer-maintenance experiment

The repository includes `scripts/run_v4_answer_maintenance_experiment.py` for a provider-backed development experiment. The combined 49-episode development evaluation is now emitted as a CI artifact; its current exact graph match and micro/macro F1 are 1.0000 against development labels only. It generates a prior answer from prior claims used as evidence, extracts the prior answer's atomic claims, reconciles those claims against current source-derived claims, and compares V4 selective maintenance with a separately generated full-regeneration answer. The report retains per-episode answers, extracted claims, transition graphs, provider/model metadata, prompt version and dataset hashes.

The provider is configured through `AXIOM_LLM_BASE_URL`, `AXIOM_LLM_MODEL` and optionally `AXIOM_LLM_API_KEY`. The script intentionally does not commit credentials or run paid/provider-dependent calls in ordinary CI. It skips episodes with an empty previous or current claim side and reports those skips.

This harness is a development experiment, not a completed result. Both V4-selected-evidence maintenance and full regeneration now invoke the provider to generate an answer, so each path incurs one answer-generation call per episode; no generation-call savings are claimed. Exact normalized source-claim coverage is a surface metric, not semantic entailment. The V4-selected evidence retains prior answer claims for UNCHANGED/PARAPHRASE transitions and uses current source-claim text for changed targets. A real-provider run, independent answer-quality assessment, multiple-run variance analysis and a source-disjoint held-out experiment are still required before making end-to-end performance claims.

## 12. Quality gates

The benchmark is not ready for final evaluation until:

- every episode has valid schema and unique ID;
- every endpoint index is in range;
- every previous and current claim endpoint is covered exactly once, with no endpoint reused across separate edges;
- every label belongs to the frozen taxonomy;
- multi-endpoint edges satisfy split/merge cardinality;
- empty endpoints are used only for NEW/WITHDRAWAL;
- duplicate and near-duplicate audits are completed across splits;
- provenance and reuse status are recorded;
- annotation and adjudication completeness are reported;
- the test partition is sealed before threshold selection;
- a machine-readable dataset manifest records hashes and counts.

Current completed data: 20 researcher-authored pilot episodes, four NIST source-derived episodes, six Kubernetes source-derived episodes, 11 Python release-history source-derived episodes and eight Terraform Kubernetes provider release-note episodes (49 natural-language development episodes total), plus a separate 85-example template-generated controlled fixture. The original 30 episodes retain researcher labels; the 11 Python and eight Terraform episodes are explicitly marked `ai_assisted_provisional` and have two recorded same-model, retrospective non-blind review passes plus separate provisional AI synthesis records. This is consistency evidence, not independent annotation or ground truth. Human annotators are not a project prerequisite. All 49 natural-language episodes are development-only. The synthetic fixture has predeclared development/calibration/test partitions, but the evaluator marks it diagnostic rather than a held-out generalization result. The 600-episode collection target remains unmet (49/600; 551 additional source-grounded episodes are still required). The 85-example fixture must not be relabelled as a natural-language benchmark.

## 13. Threats to validity

The final report must discuss source-selection bias, domain coverage, annotator expertise, ambiguity, label-definition drift, source/template leakage, paraphrase-generation artifacts, model familiarity with public text, missing context, qualifier extraction errors, and differences between claim-pair classification and end-to-end RAG maintenance.

## 14. Immediate implementation sequence

1. Add a strict JSONL schema validator and dataset manifest. **Complete.**
2. Add a researcher-authored pilot with provenance and annotation fields. **Complete (20 episodes).**
3. Add duplicate, split-leakage and endpoint-integrity checks. **Complete.**
4. Freeze annotation guidelines after pilot feedback. **Complete for the current pilot.**
5. Expand collection toward the targets above. **In progress; 49 natural-language development episodes are currently available: 20 researcher-authored, four NIST, six Kubernetes, 11 AI-assisted provisional Python release-history and eight AI-assisted provisional Terraform provider cases.**
6. Run AI-assisted review and adjudication with immutable provenance. **Two retrospective, non-blind same-model review passes cover all 49 current development episodes; the original 30 retain researcher labels and the 19 Python/Terraform labels remain AI-assisted provisional. This is same-model consistency only.** Human annotators are not a project prerequisite.
7. Obtain independent model-family AI review where available and seal a source-disjoint test partition. **Not complete.**

No performance or novelty conclusion should be drawn from protocol completion alone.


## 13. Structural split-audit reporting

Every generated dataset manifest must report, separately for development, calibration and test:

- the number of distinct declared source groups;
- the number of distinct canonical source URLs;
- the number of distinct case-folded, whitespace-normalized claim strings.

The manifest also reports corpus-wide unique source-group and source-URL totals. A zero count means the partition contains no values of that kind; it must not be interpreted as a successful held-out evaluation. These counts complement the validator's cross-partition overlap rejection for declared source groups, scenario families, canonical source URLs and normalized claim text. They do not establish semantic source independence, detect every paraphrase/template overlap, validate source facts or establish label correctness.


## 14. Initial source-disjoint test seed

A six-episode OpenSSL 3.0 migration seed is assigned to the `test` partition and is stored separately at `data/v4_openssl_source_disjoint_test.jsonl`. Its source group and official source URL do not occur in the current development corpus. The seed is AI-assisted provisional, not independently adjudicated; do not call it a sealed gold test set or report its scores as independent generalization. The repository regression suite validates the combined development-plus-test corpus with cross-partition checks for declared source groups, scenario families, canonical source URLs and normalized claim text. Semantic source independence, factual review and independent annotation remain open requirements.


## 14. Current source-disjoint diagnostic snapshot (2027-01-02)

The current source-disjoint test seed contains 20 episodes across four source groups: OpenSSL (6), IETF HTTP caching (5), PostgreSQL (5) and Go (4). The latest passing CI for the source-disjoint evaluation artifact is from [push workflow #1134](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53316484724). The subsequent implementation-status documentation update passed [push #1144](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53319897353) and [PR #1145](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53319901659). The baseline-capability audit added in commit `f876de9be751915ea3a897a1fc2e3e925ba9e259` is a documentation-only clarification; its CI runs are pending at the time of this edit.

All 20 labels are AI-assisted provisional. The corpus is source-disjoint from the development corpus under automated structural checks, but it is not a sealed independently adjudicated gold test set. Its current V4 metrics are exact episode-graph match 5/20 (0.2500), micro precision 0.1852, micro recall 0.2500, micro-F1 0.2128, macro-F1 0.1292, qualifier-sensitive recall 0.2632 and false-paraphrase rate 1.0000. Split and merge recall are both 0.0000, but the source-disjoint seed contains no gold SPLIT or MERGE transitions; these metrics therefore provide no meaningful coverage of structural transformations. The corpus also does not provide representative explicit WITHDRAWAL/NEW-only episodes. Do not interpret absent relation coverage as a successful capability test or as a representative failure-rate estimate.

The five exact graph matches and 15 mismatches are detailed in [Source-disjoint Evaluation Error Analysis](AXIOM_V4_SOURCE_DISJOINT_ERROR_ANALYSIS.md). The current diagnostic is weak and does not support a generalization or superiority claim. Keep the source-disjoint seed frozen; do not tune features, thresholds, prompts or label mappings against it. A future held-out study requires a new untouched source-group partition after method changes, independent cross-model annotation and explicit relation coverage targets for SPLIT, MERGE, WITHDRAWAL and NEW.

## 15. Evidence gates and current completion status

| Evidence gate | Current status | What can be claimed |
|---|---|---|
| Implementation and regression suite | CI passed | Engineering implementation is regression-tested on the recorded CI commit. |
| 20-episode source-disjoint diagnostic | Evaluated; provisional labels | Diagnostic only; no independent-gold generalization claim. |
| Split/merge source-disjoint coverage | Missing | Synthetic regression tests exist; natural-language source-disjoint performance is unknown. |
| Independent model-family annotation | Not completed | Blind packet exporter exists; no completed cross-model review result. |
| Real-provider answer-maintenance experiment | Not run | Harness exists; provider experiment is not evidenced. |
| Broader baseline comparison | Partial / needs fair review | Existing baseline outputs are diagnostic; zero scores do not establish superiority. |
| External independent reproduction | Not completed | Hosted CI success is not external reproduction. |
| Publication-level validation | Not completed | No publication-ready generalization or novelty claim is supported. |

This table separates engineering completion from research validation. It must not be converted into a single completion percentage. External dependencies and missing evidence remain open until the corresponding artifacts are committed and independently inspected.
