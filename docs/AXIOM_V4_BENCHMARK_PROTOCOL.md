# AXIOM V4 — Natural-Language Benchmark Protocol

**Research title:** Qualifier-Sensitive Claim-Lineage Reconciliation for Persistent RAG Answers under Source Evolution.  
**Protocol version:** 0.1  
**Status:** Pre-registration-style protocol; no benchmark results are claimed by this document.  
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
- WITHDRAWAL: no supported continuation exists in the current set and the episode context supports retirement/absence. Do not use WITHDRAWAL as a fallback for a difficult match.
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

## 8. Split design and leakage prevention

The benchmark must not split only by entity name while reusing the same sentence templates across partitions.

Before annotation is complete, assign source groups and scenario families to partitions:

- development: method development and debugging;
- calibration: threshold and abstention calibration only;
- test: sealed until the method, label mapping and thresholds are frozen.

Group related source documents, paraphrase families, entities, scenario authors and transformation templates so near-duplicates cannot cross partitions. Where feasible, use domain-disjoint and source-disjoint grouping. Document unavoidable overlap explicitly.

The test set must not be used to choose thresholds, features, prompts, model versions or label mappings. Any test-driven change creates a new method version and requires a new held-out test set.

## 9. Annotation and adjudication

1. Publish and version this guideline before annotation.
2. Train annotators on development examples only.
3. Have at least two annotators independently label each calibration and test episode without seeing model predictions or each other's labels.
4. Record raw annotations before adjudication.
5. Adjudicate disagreements using a third reviewer or documented consensus procedure.
6. Preserve both original labels, the adjudicated label, disagreement category and rationale.
7. Report raw agreement and an appropriate chance-corrected agreement statistic, with confidence intervals where feasible.
8. If independent annotators are unavailable, mark the dataset researcher-labelled and treat results as preliminary; do not claim independent ground truth.

Adjudicators must not see AXIOM predictions before their initial decisions are locked.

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

## 12. Quality gates

The benchmark is not ready for final evaluation until:

- every episode has valid schema and unique ID;
- every endpoint index is in range;
- every label belongs to the frozen taxonomy;
- multi-endpoint edges satisfy split/merge cardinality;
- empty endpoints are used only for NEW/WITHDRAWAL;
- duplicate and near-duplicate audits are completed across splits;
- provenance and reuse status are recorded;
- annotation and adjudication completeness are reported;
- the test partition is sealed before threshold selection;
- a machine-readable dataset manifest records hashes and counts.

The existing 85-example template-generated fixture remains a regression dataset and must not be relabelled as this benchmark.

## 13. Threats to validity

The final report must discuss source-selection bias, domain coverage, annotator expertise, ambiguity, label-definition drift, source/template leakage, paraphrase-generation artifacts, model familiarity with public text, missing context, qualifier extraction errors, and differences between claim-pair classification and end-to-end RAG maintenance.

## 14. Immediate implementation sequence

1. Add a strict JSONL schema validator and dataset manifest.
2. Add a small, clearly marked researcher-authored pilot with provenance and annotation fields.
3. Add duplicate, split-leakage and endpoint-integrity checks.
4. Freeze annotation guidelines after pilot feedback.
5. Expand collection toward the targets above.
6. Obtain independent annotation and adjudication.
7. Seal the test partition and evaluate frozen baselines.

No performance or novelty conclusion should be drawn from protocol completion alone.
