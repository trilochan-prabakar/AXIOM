# AXIOM V4 Research Specification

**Status:** Authoritative V4 research baseline  
**Project:** AXIOM  
**Official title:** Qualifier-Sensitive Claim-Lineage Reconciliation for Persistent RAG Answers under Source Evolution

## 1. Abstract

Retrieval-Augmented Generation (RAG) systems commonly persist generated answers, but the source documents supporting those answers can change after generation. Reliable maintenance therefore requires more than detecting changed documents or comparing claim strings: a system must determine whether a claim has merely been reworded, whether its proposition has changed, whether a qualifier has altered its truth conditions, whether multiple claims have split or merged, and whether the evidence supporting the claim remains valid. AXIOM V4 investigates qualifier-sensitive claim-lineage reconciliation for persistent RAG answers under source evolution. It separates persistent claim lineages from proposition versions and answer occurrences; represents proposition structure and truth-condition-bearing qualifiers; reconciles successive claim sets using a staged, evidence-aware decision process; and records one-to-one and structural transitions with confidence and abstention. The resulting lineage decisions drive evidence revalidation and selective answer maintenance while preserving unaffected content and provenance. AXIOM will be evaluated against exact, fuzzy, embedding, NLI, LLM-judge and hybrid matching baselines, as well as maintenance policies that omit the proposed lineage method. A controlled, sequential benchmark will measure lineage quality, qualifier sensitivity, structural transformation detection, evidence integrity, answer-maintenance correctness and computational cost. The research contribution is a testable reconciliation method and its evaluation, not the independent invention of claim extraction, provenance graphs, source versioning, or selective repair.

## 2. Problem statement

A persistent RAG answer contains factual propositions supported by evidence captured from particular source versions. When a source evolves, an answer-maintenance system must decide which prior propositions continue, which have changed, which have become unsupported, and how the current answer should be updated.

Text similarity is insufficient for this task. For example, “The service is available in Chennai” and “The service is available only in Chennai” are lexically similar but have different scope. “The service is available until June” and “The service is available from June” differ in temporal meaning. “At least 12 units” and “at most 12 units” differ in numeric relation. A polarity reversal can preserve nearly all tokens while reversing the proposition. Conversely, a paraphrase can use substantially different words while preserving the same proposition.

Existing AXIOM V2 lineage candidates use normalized text similarity and record SAME_CLAIM, SAME_FACT_REPHRASED, SPLIT_FROM, MERGED_FROM and REPLACES_OR_RETIRED. V2's matcher is a candidate heuristic, not a qualifier-sensitive semantic reconciliation method. V4 must retain V1–V3 behavior and investigate a more explicit representation and decision procedure without presenting existing claim lineage, evidence groups, NLI, provenance, or selective maintenance as new in themselves.

**Problem:** Given ordered versions of an answer and its source documents, determine the most defensible lineage and transition relationships between claim occurrences while distinguishing wording-only changes from changes to proposition meaning and truth conditions, preserving evidence provenance, and abstaining when available information does not justify a reliable assignment.

## 3. Motivation

1. Persistent answers can become stale even when the answer text itself has not changed.
2. Wording similarity can create false continuity between propositions with different truth conditions.
3. Exact identity can miss legitimate paraphrases and refinements.
4. Qualifiers such as quantity, unit, time, location, scope, condition, modality and polarity frequently determine whether a claim is true.
5. One-to-one matching cannot faithfully represent claim splitting or merging.
6. Evidence support can change independently of claim wording: evidence can be edited, replaced, withdrawn, or supplemented by alternative or jointly required sources.
7. Incorrect lineage decisions propagate into revalidation and repair, potentially invalidating good claims or preserving unsupported ones.
8. A reproducible benchmark is needed to measure these failure modes rather than rely on illustrative examples.

## 4. Research gap and positioning

The gap is deliberately narrow and provisional: **the need to evaluate an explicit qualifier-sensitive, structural claim-lineage reconciliation procedure for sequential persistent-RAG answer maintenance, with proposition-level identity separated from occurrence and evidence-version identity.**

The following overlap must be acknowledged:

- Zhang (2026), *Provenance-Native Audit Infrastructure for LLM-Maintained Wiki Knowledge Systems*, includes persistent claim versions, provenance graphs, semantic comparison, change detection and retraction propagation. AXIOM must compare qualifier and value-flip behavior rather than claim these capabilities as new.
- DAKC includes content-addressed claims, dependencies, source-version provenance, support sets, history and incremental rebuilding. Its distinction between exact identity and advisory fuzzy matching is a direct design comparison.
- KPR includes claim extraction, conflict detection, knowledge updates and selective document editing.
- CoverCache (Wang and Tian, CloudCom 2026) is a particularly important overlap: its published abstract describes claim-level response reuse, current requester-authorized support-path validation, preserving covered claims, repairing uncovered slots, versioned state snapshots, and a challenge involving missing/conflicting qualifiers. Its emphasis is multi-tenant response-cache reuse and support validity, while AXIOM's proposed focus is longitudinal proposition-version lineage and structural reconciliation (including qualifier deltas and split/merge transitions). This is a material overlap, not a peripheral citation; the full paper and implementation must be inspected before final novelty positioning.
- ClaimFlow (Pramanick et al., EMNLP 2026) is direct overlap on claim evolution and typed cross-claim relations including support, extension, qualification and refutation. Its task is scientific-claim relation classification across citing papers; AXIOM must differentiate its temporal source/answer-version reconciliation setting, structured truth-condition qualifier deltas, and structural lineage assignment rather than claiming claim evolution or qualification relations as new.
- VitaminC (Schuster, Fisch and Barzilay, NAACL 2021) provides a large contrastive fact-verification benchmark built from Wikipedia revisions and synthetic revisions, including factual revision flagging and evidence pairs that differ subtly. AXIOM must not claim factual-revision sensitivity or contrastive evidence evaluation as new; its benchmark must target lineage transitions across persistent answer versions and structured qualifier/split/merge labels.
- The Living Ledger includes persistent evidence and claim objects, provenance, dependencies and localized recomputation.
- The related-work review must also cover Chae et al. on persistent memory lineage and selective repair; Xu et al. on RAG source revocation and targeted invalidation; PALIMPSEST; RAGONITE; SPARE-RAG; CONSIST; Grounded Continuation; MemoRepair; MemTX; PACMI; REVISE; StateMem; ClaimWriter; Sovereign Black Ice; PaperTrail; and ProvenanceGuard.

No global first-ever claim is authorized. The novelty claim is not established by this specification. It must be assessed against verified primary publications, implementations and benchmark results. If a direct equivalent is found, narrow or revise the contribution while preserving research integrity.

## 5. Research question and hypotheses

**RQ:** Can a qualifier-sensitive claim-lineage reconciliation method distinguish wording changes from factual changes and structural claim transformations across successive RAG answer versions, while preserving evidence provenance and enabling reliable selective revalidation?

Subquestions:

- RQ1: Does structured qualifier comparison reduce false paraphrase assignments relative to text-only matching?
- RQ2: Does the method preserve paraphrase recall without increasing factual-change false negatives?
- RQ3: Can it correctly represent splits, merges, supersession, contradiction and withdrawal?
- RQ4: Do lineage-aware decisions improve evidence revalidation and answer maintenance?
- RQ5: What are the costs and abstention characteristics of the method?

Pre-registered hypotheses to test (not assumed results):

- H1: The proposed method improves macro-F1 over exact and fuzzy matching on qualifier-sensitive transition classes.
- H2: It reduces false-paraphrase rate on qualifier-flip and polarity-flip controls.
- H3: It improves split/merge detection over one-to-one matching baselines.
- H4: It reduces false invalidation while not increasing unsupported-claim retention.
- H5: Any quality gain has a measurable computational cost that can be reported.

## 6. Scope and non-goals

### In scope

- Sequential versions of persistent RAG answers and their source documents.
- Atomic factual claim representation with explicit qualifiers and provenance.
- Claim lineage and proposition-version separation.
- One-to-one, one-to-many and many-to-one transition reconciliation.
- Confidence, calibrated uncertainty where data permits, and abstention.
- Evidence changes, support-state revalidation and selective maintenance.
- Controlled benchmark construction, fair baselines, ablations and reproducibility.

### Non-goals

- Replacing the V1–V3 product or rewriting its existing persistence and workspace infrastructure.
- Claiming atomic claim extraction, provenance graphs, source versioning, evidence groups, NLI, selective repair or answer history as individually novel.
- Building a general-purpose knowledge graph or universal ontology.
- Treating an LLM judge as authoritative ground truth.
- Autonomous repair without current evidence checks and required approval controls.
- Treating similarity scores as proof of semantic equivalence.
- Claiming production factuality or generalization from a small synthetic fixture.
- Adding AI/ML components solely for appearance.

## 7. Formal data model and definitions

Let an answer lineage be an ordered sequence of answer versions (A_1,\ldots,A_T). Each answer version contains zero or more claim occurrences. Source documents likewise have ordered immutable source versions.

### 7.1 Identifiers

- **Claim lineage ID (CLID):** Stable identifier for a hypothesized continuing factual thread across proposition versions. It is not a hash of wording and does not assert that every linked version is semantically identical.
- **Claim version ID (CVID):** Identifier for one immutable proposition representation within a lineage.
- **Claim occurrence ID (COID):** Identifier for one appearance of a claim version in a specific answer version, including its text span and ordinal. A proposition may occur in multiple answers or positions.
- **Answer version ID (AVID):** Identifier for an immutable answer snapshot.
- **Source ID (SID):** Stable identity for a logical source document.
- **Source version ID (SVID):** Identifier for an immutable revision of a source.
- **Evidence passage ID (EPID):** Identifier for an immutable passage/chunk belonging to one source version, with text and content hash.
- **Transition ID (TID):** Identifier for a recorded directed relation between one or more source CVIDs and one or more target CVIDs.
- **Reconciliation decision ID (RDID):** Identifier for one algorithm execution and its input versions, candidate set, features, thresholds/configuration, outcome and provenance.

### 7.2 Proposition representation

A proposition representation (P) contains, where extractable:

- subject/entity and entity identifiers;
- predicate/relation;
- object, value or event;
- polarity;
- modality and epistemic force;
- quantitative value, comparator, unit and interval semantics;
- temporal interval, point, reference time and temporal relation;
- geographic or jurisdictional scope;
- population/entity scope and quantification;
- conditions and exceptions;
- causal or relational arguments where relevant;
- source-language surface form and exact answer offsets;
- extraction method, schema version and extraction confidence.

Missing fields are explicitly unknown; they are not inferred as absent. The representation must preserve qualifiers that affect truth conditions. It must not split a proposition into fragments that lose its argument structure.

### 7.3 Qualifier set

A qualifier set (Q(P)) is the typed collection of proposition attributes that constrain the circumstances under which P holds. Each qualifier has a type, normalized value, source span, normalization method and confidence. Qualifiers include numeric, unit, temporal, geographic, scope, conditional, polarity, modality, population and exception fields. A qualifier may be known, explicitly absent, or unknown; these states must not be conflated.

### 7.4 Claim lineage vs proposition version vs occurrence

A lineage is a continuity hypothesis across time. A proposition version is the immutable semantic content at a point in that lineage. An occurrence is a placement of that proposition in one answer version. Thus:
- wording can change while proposition version remains semantically equivalent;
- a qualifier change can create a new proposition version within a continuing lineage;
- a proposition can be repeated in multiple answer occurrences;
- split and merge transitions connect multiple proposition versions and cannot be represented as a single one-to-one identity edge;
- a low-confidence relationship may remain unlinked or inconclusive.

### 7.5 Evidence and support state

Evidence passage identity is scoped to a source version. A content hash can identify unchanged passage content across revisions but does not establish that the passage still appears in the current source or remains sufficient for a claim. Evidence support is a versioned decision, not an eternal property.

Support groups preserve V2 semantics:
- **ALTERNATIVE / OR:** at least one independently sufficient supporting member validates;
- **JOINT / AND:** every required supporting member validates;
- member relations include SUPPORTS, CONTRADICTS and CONTEXTUALIZES.
Evidence from the same logical source must not be counted as independent alternatives merely because it was split into multiple chunks.

### 7.6 Reconciliation confidence and abstention

A reconciliation confidence is a score or calibrated probability tied to a defined outcome and model/configuration. Raw heuristic scores must not be called probabilities. Calibration is claimed only after fitting and evaluating on held-out labelled data.

Abstention is a first-class result used when evidence is missing, qualifier parsing is uncertain, candidate relations conflict, confidence falls below a predeclared threshold, or structural assignment is ambiguous. Abstention must not silently become SAME or NEW.

## 8. Transition taxonomy

Transitions are directed from prior proposition version(s) to subsequent proposition version(s):

1. **UNCHANGED:** proposition and truth-condition-bearing qualifiers are unchanged; surface form may be identical.
2. **PARAPHRASE:** wording differs but proposition and relevant qualifiers are semantically equivalent.
3. **REFINEMENT:** target adds compatible detail while retaining the prior proposition's core; determine whether the new detail narrows scope or supplies an elaboration.
4. **QUALIFICATION:** a qualifier is added, removed or altered and changes the conditions/scope under which the proposition holds. Record qualifier-level delta.
5. **FACTUAL_MODIFICATION:** an entity, relation, value, comparator, unit, date or other proposition argument changes.
6. **POLARITY_OR_MODALITY_CHANGE:** negation, possibility, obligation, certainty or other modality changes.
7. **CONTRADICTION:** target proposition is incompatible with the prior proposition under aligned scope and time; do not infer contradiction from mere difference.
8. **SUPERSESSION:** a later proposition replaces an earlier one as current, with the replacement basis recorded; supersession is not automatically logical contradiction.
9. **SPLIT:** one prior proposition maps to two or more target propositions whose combined content decomposes the earlier proposition.
10. **MERGE:** two or more prior propositions map to one target proposition.
11. **WITHDRAWAL:** a prior proposition is explicitly removed or retracted without a supported successor.
12. **NEW:** target proposition has no justified predecessor in the compared history.
13. **INCONCLUSIVE:** available evidence does not justify a reliable transition assignment.

The taxonomy must support a multi-label or primary-transition-plus-attributes representation where a single pair exhibits more than one phenomenon (for example, a numeric modification accompanied by a scope change). The algorithm must not force all transitions into a mutually exclusive one-to-one label if that loses information. For benchmark scoring, annotation guidelines must specify the primary label and secondary attributes.

## 9. Proposed reconciliation method: required decision process

The algorithm is a research target. The following is a required staged design, not a claim that it has already been implemented or validated.

### Stage 1 — Input validation and normalization

- Load immutable prior/current answer versions and associated source-version metadata.
- Validate schema and preserve raw text and offsets.
- Normalize only representation fields needed for comparison; never overwrite raw text.
- Record parser/extractor version and deterministic configuration.

### Stage 2 — Structured claim extraction

- Extract candidate atomic claims from both versions.
- Preserve subject, predicate, object/value, polarity, modality and qualifiers.
- Preserve exact character offsets.
- Represent unknown or ambiguous fields explicitly.
- Flag malformed or low-confidence parses for abstention/adjudication.

### Stage 3 — Candidate generation

Use a union of independently auditable candidate generators:
- exact normalized text and structured-key equality;
- lexical/fuzzy similarity;
- embedding similarity when configured;
- entity/predicate overlap;
- qualifier-compatible retrieval;
- source/evidence dependency overlap.

Candidate generation is recall-oriented only. A candidate score must never alone establish lineage.

### Stage 4 — Pairwise proposition and qualifier comparison

For each candidate pair, compute separate features:
- entity alignment;
- predicate/argument alignment;
- numeric value/comparator/unit delta;
- temporal delta;
- geographic and jurisdiction delta;
- scope/population delta;
- condition/exception delta;
- polarity and modality delta;
- evidence overlap and evidence-version change;
- wording similarity;
- extraction uncertainty.

Classify the semantic relation using explicit rules over structured differences plus optional model-based semantic signals. Similarity cannot override a detected truth-condition-changing qualifier difference. If fields are missing or disagree, preserve uncertainty.

### Stage 5 — Global assignment and structural transitions

- Construct a candidate bipartite graph between prior and current propositions.
- Solve high-confidence one-to-one assignments subject to explicit compatibility constraints.
- Detect split candidates using multi-target coverage and proposition decomposition.
- Detect merge candidates using multi-source coverage and argument/qualifier composition.
- Do not treat a cluster as split/merge solely because multiple similarities exceed a threshold.
- Check that the combined semantic content is defensible; otherwise mark ambiguous.
- Preserve competing candidate assignments and rationale in the decision record.

### Stage 6 — Transition decision and abstention

- Apply predeclared decision rules and thresholds.
- Return transition type, qualifier delta, confidence type, supporting features, conflicting features and abstention reason.
- Thresholds are tuned only on a calibration set, then frozen for test.
- Keep an INCONCLUSIVE outcome when the available evidence does not justify a stable relation.

### Stage 7 — Lineage persistence

- Preserve CLID across justified continuity transitions.
- Create new CVIDs for proposition changes.
- Create COIDs for answer-version occurrences.
- Record split/merge as graph edges with multiple endpoints.
- Never rewrite old versions or prior reconciliation decisions; append new decisions with algorithm version and inputs.

### Stage 8 — Evidence-lineage reconciliation

- Map current source passages to prior evidence by exact content identity and source-version lineage.
- Distinguish unchanged, modified, replaced, newly added and withdrawn evidence.
- Re-evaluate support only where evidence or proposition changes can affect the decision.
- Preserve AND/OR semantics and source independence constraints.
- Mark stale evidence as stale; do not let historical evidence silently support a current claim.
- Record support state and evidence validation method separately from lineage relation.

### Stage 9 — Selective maintenance

- Propagate source passage changes to dependent claim occurrences.
- Reconcile changed claims and their successor propositions.
- Revalidate affected support sets.
- Preserve unaffected claim text, lineage and evidence snapshots.
- Propose repairs only from current evidence; maintain existing explicit approval and validation safeguards.
- Compare selective maintenance with full revalidation/full regeneration.

## 10. Evidence model and graph

The versioned graph contains nodes for Source, SourceVersion, EvidencePassage, ClaimLineage, ClaimVersion, ClaimOccurrence, AnswerVersion, ReconciliationDecision and SupportGroup. Directed typed edges include HAS_VERSION, CONTAINS_PASSAGE, OCCURS_IN, INSTANCE_OF_LINEAGE, SUPPORTED_BY, CONTRADICTED_BY, CONTEXTUALIZED_BY, SUPERSEDES, PARAPHRASES, QUALIFIES, MODIFIES, SPLIT_FROM, MERGED_FROM, WITHDRAWS and RECONCILED_BY.

Every support edge references the exact EPID/SVID and validation decision used. Every claim transition references prior and target CVIDs and its RDID. AND/OR groups are explicit; no flattening may erase their semantics. Historical nodes and decisions are append-only. A changed source version creates new evidence identities and revalidation decisions; it does not mutate old provenance.

## 11. System architecture

V4 adds a research reconciliation layer to the existing AXIOM application. It must not replace V1–V3.

1. **Source Version Manager:** reuse existing immutable source versioning, chunking and changed-passage detection; add explicit cross-version passage correspondence where necessary.
2. **Atomic Claim Extraction:** build on existing deterministic extractor and optional semantic extraction, with a versioned structured representation and qualifier spans.
3. **Claim Representation:** typed proposition and qualifier schema, validation and serialization.
4. **Qualifier-Sensitive Reconciliation:** candidate generation, structured comparison, assignment, split/merge, transition classification, confidence and abstention.
5. **Versioned Claim-Evidence Graph:** integrate with existing claim/evidence persistence while adding explicit V4 identifiers and transition records.
6. **Selective Revalidation:** use source and claim lineage impact paths to identify affected propositions and support groups.
7. **Evidence-Grounded Answer Repair:** preserve existing approval and current-evidence validation constraints; repair only affected content.
8. **Persistent History and Audit:** append-only decisions, algorithm/configuration versions, evidence references and reproducible event history.

The V4 implementation must be isolated behind a V4 service/API/CLI boundary or otherwise preserve backward compatibility. A database migration must be additive, reversible where feasible, and tested against the existing PostgreSQL schema. Existing V1/V2 SQLite workflows and V3 workspace isolation must remain intact.

## 12. Benchmark methodology

Create a dedicated versioned benchmark with stable IDs and machine-readable gold annotations. Each case contains prior/current answer versions, source versions, claim spans, structured proposition annotations, qualifier deltas, evidence passages, expected transition graph and ambiguity notes.

### 12.1 Categories

- Wording: exact, formatting-only, syntactic paraphrase, semantic paraphrase, hard lexical negative.
- Qualifiers: numeric value, comparator, unit, temporal, geographic, scope, population, condition, exception.
- Logical: negation, polarity, modality, contradiction, supersession.
- Structural: split, merge, refinement, replacement, withdrawal, new claim.
- Evidence: passage edit, replacement, withdrawal, source removal, alternative source introduction, jointly required source change.
- Sequential: at least three successive versions with cumulative and interacting changes.

### 12.2 Dataset design

- Build deterministic synthetic controls for known semantic transformations, then add carefully curated natural-language examples.
- Use templates only as one benchmark stratum; do not present template performance as broad natural-language generalization.
- Split by template family, underlying proposition, entity/source family and transformation pattern to reduce leakage.
- Separate development, calibration and held-out test sets.
- Publish schema, generation seed, annotation handbook, dataset hashes and split manifest.
- Use two independent annotators for ambiguous or high-impact cases where practical, with adjudication and agreement reporting.
- Keep gold lineage IDs and transition edges separate from system outputs.
- Include adversarial near-miss examples where wording is similar but a qualifier changes truth conditions, and paraphrases with low lexical overlap.

## 13. Baselines and fairness

At minimum evaluate:
1. Exact normalized claim matching.
2. Fuzzy text matching.
3. Embedding similarity.
4. NLI-based semantic matching.
5. LLM-as-judge reconciliation.
6. Hybrid baseline combining established signals.
7. Full-answer regeneration.
8. Claim-level selective repair without V4 lineage reconciliation.

Use identical input versions and test splits. Tune each baseline on the same development/calibration budget. Record model/version, prompts, thresholds, compute and failure handling. Do not intentionally weaken baselines. If a published implementation is unavailable, document the faithful reproduction design and deviations. NLI/LLM baselines must be distinguished from deterministic rules and must not be treated as ground truth.

## 14. Metrics

### Lineage
- lineage precision, recall and F1;
- pairwise and graph-edge precision/recall/F1;
- transition accuracy and macro-F1;
- lineage fragmentation and false-merge rates.

### Qualifier sensitivity
- numeric value/comparator detection;
- unit-change detection;
- temporal, geographic, scope, condition and exception change detection;
- polarity/modality detection;
- false-paraphrase rate;
- false-factual-change rate.

### Structural
- split and merge precision/recall/F1;
- contradiction and supersession detection;
- withdrawal and new-claim detection.

### Evidence integrity
- evidence-link correctness;
- support precision/recall;
- stale-evidence detection;
- unsupported-claim detection;
- AND/OR support decision correctness.

### Answer maintenance
- repair correctness;
- false invalidation rate;
- unsupported retention/introduction rate;
- unaffected-content preservation;
- answer consistency;
- proportion of answer content requiring revalidation/repair.

### Efficiency and uncertainty
- runtime and memory;
- token and model-call counts;
- reconciliation, revalidation and repair cost;
- cost relative to full revalidation/regeneration;
- coverage and selective risk under abstention;
- calibration metrics (ECE/Brier/reliability plots) only when confidence is probabilistically calibrated.

Report per-category results, macro averages, confidence intervals and suitable paired statistical tests. Report all failures and abstentions. Avoid aggregating away rare but important qualifier classes.

## 15. Experimental questions and ablations

The experiments must answer RQ1–RQ5 and all ten questions in the master project prompt. Required ablations:
- remove structured qualifier comparison;
- remove entity/predicate alignment;
- remove evidence dependency features;
- remove structural split/merge handling;
- remove abstention;
- replace global assignment with greedy matching;
- vary confidence thresholds;
- deterministic extraction vs optional semantic extraction;
- with and without NLI;
- selective maintenance vs full revalidation/regeneration.

Use fixed seeds, pinned model revisions, frozen thresholds and logged configuration. Repeat stochastic experiments sufficiently to estimate variability. Do not claim statistical significance where sample size or assumptions do not support it.

## 16. Implementation roadmap

1. Research specification and scope freeze.
2. Formal model and architecture.
3. Benchmark schema, annotation guide and gold data.
4. Fair baseline implementations and measurements.
5. Proposed qualifier-sensitive reconciliation method.
6. Evidence and lineage integration.
7. Selective revalidation.
8. Evidence-grounded answer repair.
9. Integration, security, regression and adversarial testing.
10. Experimental evaluation and ablations.
11. Independent reproduction.
12. Research closeout, paper, demo and repository audit.

Subtasks may be added when justified by engineering dependencies; do not inflate phase count. Every phase needs artifacts, tests and explicit exit criteria.

## 17. Success criteria

V4 is not complete merely because code exists or tests pass. Completion requires:

- Formal definitions and transition semantics are unambiguous and implemented.
- Benchmark schema, annotation rules, gold graph and leakage-resistant splits are published.
- Baselines are implemented fairly and evaluated on the same held-out test set.
- The proposed method is deterministic where intended, auditable, and abstains when uncertain.
- Qualifier, polarity, split and merge cases have dedicated regression coverage.
- Evidence lineage remains tied to exact source versions and AND/OR support semantics.
- Selective maintenance preserves unaffected content and does not retain unsupported claims.
- V1–V3 compatibility and workspace isolation remain intact.
- Unit, integration, migration, security, end-to-end and CI tests pass.
- Independent reproduction regenerates benchmark and results from documented commits/configurations.
- Research paper reports actual results, limitations, threats to validity and negative findings.
- No result, reference, novelty claim or completion status is fabricated.

A numerical improvement threshold must be pre-registered after baseline pilot measurements and before held-out test evaluation. Do not choose a threshold after seeing test results.

## 18. Limitations and threats to validity

- Structured extraction can omit or misparse implicit qualifiers.
- Natural language can encode scope, presupposition, temporal reference and modality in ways that are difficult to normalize.
- Domain-specific predicates and units may require domain adaptation.
- Synthetic data can overestimate performance on natural text.
- Annotation of entailment, contradiction, refinement and supersession can be subjective.
- NLI and LLM outputs can be model-dependent and prompt-sensitive.
- Source passage correspondence does not prove claim support.
- A correct lineage graph does not guarantee a correct generated repair.
- A benchmark built around known transformations may not represent production distributions.
- Runtime and cost depend on model/provider, hardware and workload.
- Confidence scores are not probabilities without calibration.
- A system can preserve provenance accurately while the original source itself is false or unreliable.

## 19. Related-work verification ledger

The following references were supplied in the V4 research brief and must be verified against primary sources before paper submission. The URLs are discovery pointers, not a substitute for bibliographic verification.

| Work | Discovery pointer | Required comparison |
|---|---|---|
| Zhang (2026), Provenance-Native Audit Infrastructure for LLM-Maintained Wiki Knowledge Systems | https://doi.org/10.53941/aiet.2026.100010 | Claim versioning, typed provenance, semantic comparison, revision detection |
| DAKC | https://github.com/thejasrao262003/dependency-aware-knowledge-compilation | Exact identity, advisory fuzzy matching, dependencies, incremental rebuild |
| KPR | https://arxiv.org/abs/2609.26634 ; https://github.com/alexmartin1722/kpr | Claim extraction, conflict detection, selective authoring |
| CoverCache | https://doi.org/10.1109/CLOUDCOM71355.2026.00038 | Claim reuse, support-path validation, selective repair |
| ClaimFlow | https://aclanthology.org/2026.emnlp-main.67/ | Claim evolution and typed relations |
| VitaminC | https://aclanthology.org/2021.naacl-main.52/ | Factual revision and evidence consistency |
| The Living Ledger | https://www.researchsquare.com/article/rs-11802005/latest | Persistent evidence, provenance and localized recomputation |
| Other related work | See master V4 research prompt | Review each named system/publication individually and record exact overlap |

For every item, record authors, exact title, publication type/status, venue/date, DOI or canonical URL, method, data/evaluation, overlap, difference and verification date. Do not cite an item in the paper until verified. Preprints, working papers, repositories and peer-reviewed publications must be labelled accurately.

## 19.1 Verified prior-art findings and positioning update (2027-01-01)

The initial related-work ledger has been checked against accessible publisher/venue and project pages for selected high-overlap works:

- Zhang, Bailing (2026), *Provenance-Native Audit Infrastructure for LLM-Maintained Wiki Knowledge Systems*, Artificial Intelligence and Emerging Technologies 3(3), DOI 10.53941/aiet.2026.100010. The publisher page identifies publication on 1 September 2026 and describes typed claim-evidence provenance, semantic/textual diffs, confidence propagation and retraction propagation. This rules out broad novelty claims around persistent claim versions, provenance graphs, semantic change detection and downstream invalidation.
- Pramanick et al. (2026), *ClaimFlow: Tracing the Evolution of Scientific Claims in NLP*, EMNLP 2026, pages 1531–1557, DOI 10.18653/2026.emnlp-main.67. The ACL Anthology describes 5,689 claims and 4,871 cross-paper relations, including support, extension, qualification and refutation. This rules out claiming claim evolution or qualification relations in isolation.
- Schuster, Fisch and Barzilay (2021), *Get Your Vitamin C! Robust Fact Verification with Contrastive Evidence*, NAACL-HLT 2021, pages 624–643, DOI 10.18653/v1/2021.naacl-main.52. The ACL Anthology describes more than 400,000 claim-evidence pairs derived from Wikipedia revisions and synthetic revisions. This rules out claiming subtle factual revision detection or contrastive evidence benchmarks as new.
- Martin and Van Durme (2026), *Knowledge Pull Requests for Continual Document Authoring*, arXiv:2609.26634 (preprint). The arXiv abstract describes claim extraction, conflict filtering/routing, change logs and selective document revision. It is a preprint, not to be labelled peer-reviewed absent further evidence.
- Wang and Tian (2026), *CoverCache: Claim-Level Reuse and Repair for Multi-Tenant LLM-as-a-Service*, CloudCom 2026, pages 235–242, DOI 10.1109/CLOUDCOM71355.2026.00038. Accessible proceedings metadata and abstract summaries describe per-claim reuse, support-path validation, selective repair and explicit missing/conflicting-qualifier challenge cases. The full IEEE paper was not accessible during this verification pass. Treat it as a high-overlap published work and inspect the full text before asserting a narrow novelty boundary.
- DAKC is an active public software project with PyPI releases and a public repository. Its project description explicitly covers claim-level dependencies, incremental recomputation and full-rebuild verification. The repository's identity policy and implementation details require source-code review before final comparison.

The supplied *Living Ledger* Research Square page could not be accessed or independently verified in this pass. Retain it in the review queue, but do not use it as a verified scholarly citation until metadata and full text are confirmed. Other names in the master brief likewise remain pending individual verification.

**Positioning consequence:** AXIOM must not frame its gap as "no system handles qualifiers" or "no system tracks evolving claims." A defensible candidate contribution to test is narrower: a longitudinal, proposition-version reconciliation procedure that (i) separates lineage identity, proposition version and answer occurrence; (ii) emits typed qualifier-level deltas and explicit uncertainty; (iii) models split/merge as multi-endpoint transitions; and (iv) evaluates the combined effect on selective maintenance across sequential source/answer versions. Even this narrower contribution remains provisional until the full CoverCache paper, DAKC implementation and other pending related work are compared directly.

## 20. Governance and change control

- This document is the authoritative AXIOM V4 research baseline.
- V1–V3 behavior must remain compatible; V4 changes are additive.
- Research direction changes require concrete new evidence of a material integrity or feasibility issue.
- Algorithm versions, schema versions, benchmark versions and experiment configurations must be recorded.
- No pull request is merged and no destructive Git operation is performed without explicit user authorization.
- No release is tagged until all release gates and independent reproduction criteria are met.
- Implemented, tested, experimentally validated and proposed capabilities must be labelled distinctly.

---

## References and source basis

This specification consolidates the AXIOM V4 master research brief and the existing AXIOM V1–V3 architecture/evaluation boundaries. It does not claim that all listed related work has been independently verified in this document. See the related-work verification ledger before any scholarly citation or novelty conclusion.
