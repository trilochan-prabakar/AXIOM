# AXIOM V4 — Research Contribution and Prior-Art Defence

**Research title:** Qualifier-Sensitive Claim-Lineage Reconciliation for Persistent RAG Answers under Source Evolution  
**Project:** AXIOM V4  
**Document status:** Research-positioning and evidence-boundary document  
**Prepared:** 2027-01-02  
**Implementation reference:** `v4-development` current verified head `c17a96c54a0427cf7211aceee7163c0896a88dc5`  
**Research status:** Contribution is specified and implemented as a prototype; empirical validation remains provisional.

---

## 1. Executive position

AXIOM V4 investigates a specific maintenance problem in persistent retrieval-augmented generation (RAG): when source documents and generated answers evolve, how can a system determine whether a later answer claim is the same proposition expressed differently, a materially changed proposition, a qualified refinement, a contradiction, a superseding claim, or a structural transformation involving multiple claims—while retaining the evidence history that supported each version?

The broad problem is established prior art. Existing research and software already address evolving knowledge bases, source/document versioning, temporal retrieval, provenance, stale-state detection, memory repair, impact analysis and selective recomputation. AXIOM V4 does **not** claim those ideas as individually novel.

The proposed contribution is narrower:

> **AXIOM V4 implements a qualifier-sensitive claim-lineage reconciliation layer for persistent RAG answers. It separates persistent claim lineage from proposition versions and answer occurrences, classifies transitions across answer revisions—including split and merge—and records version-specific evidence-support correspondence to support selective revalidation.**

The intended distinction is the *unit and semantics of reconciliation*: successive answer-claim occurrences and their proposition-level continuity, rather than only source-document versions, retrievable chunks, fact-store entries or downstream agent-execution dependencies.

This is a defensible research direction, not a proven novelty or superiority result. A final novelty claim requires further direct comparison with overlapping systems and stronger independent evaluation.

## 2. The problem AXIOM V4 addresses

A persistent RAG answer can remain in use after its supporting sources change. A later answer may contain:

- the same proposition with different wording;
- a paraphrase with low lexical overlap;
- a changed numeric value, unit, comparator or entity;
- a changed time, geography, population, scope or condition;
- a polarity or modality change;
- a contradiction or contextual supersession;
- one prior claim represented by several later claims (split);
- several prior claims represented by one later claim (merge);
- an explicitly retired claim; or
- a case where the available evidence is insufficient to decide.

String similarity alone is not a reliable identity test. A high-overlap pair can differ in a decisive qualifier; a low-overlap pair can express the same proposition. A one-to-one matcher cannot represent genuine split and merge relationships. A missing claim in a later answer does not, by itself, establish that the earlier claim was withdrawn.

AXIOM V4 therefore treats claim reconciliation as a structured transition problem, with evidence history retained across source versions.

## 3. The specific AXIOM V4 model

### 3.1 Three distinct identity layers

AXIOM V4 separates three identities that must not be collapsed:

1. **Claim lineage ID** — the persistent identity for a hypothesized continuing proposition. It can span multiple proposition versions and is not a text hash.
2. **Proposition version ID** — the identity of a particular factual/qualified formulation within a lineage. Material changes create a new proposition version.
3. **Answer occurrence ID** — the exact occurrence of a claim in a specific answer version, preserving its wording and occurrence context.

This separation allows a proposition to evolve without erasing its historical formulations, and allows multiple occurrences to refer to a proposition version without confusing occurrence identity with proposition identity.

### 3.2 Qualifier-sensitive transition reconciliation

The canonical transition taxonomy is:

- `UNCHANGED`
- `PARAPHRASE`
- `REFINEMENT`
- `QUALIFICATION`
- `FACTUAL_MODIFICATION`
- `POLARITY_OR_MODALITY_CHANGE`
- `CONTRADICTION`
- `SUPERSESSION`
- `SPLIT`
- `MERGE`
- `WITHDRAWAL`
- `NEW`
- `INCONCLUSIVE`

The current implementation uses typed heuristic proposition representations and qualifier cues, including numeric, unit, temporal, geographic, scope, condition, polarity and modality signals. It uses candidate scoring and global one-to-one assignment, with separate handling for multi-endpoint split/merge transitions.

Important conservative rules:

- Similarity is candidate evidence, not proof of identity.
- A material qualifier difference must not be hidden by a high lexical score.
- Unknown qualifier state is not silently treated as explicit absence.
- Ambiguous matching or unresolved scope may produce `INCONCLUSIVE`.
- Absence from a later answer is `INCONCLUSIVE`, not `WITHDRAWAL`, unless explicit retirement evidence is supplied.
- Split and merge require multi-endpoint evidence; shared subject words alone are insufficient.

The implementation is heuristic. It does not fully parse all natural-language propositions, implicit scopes, clause operators or domain-specific conditions. Heuristic scores are not calibrated probabilities.

### 3.3 Version-specific evidence correspondence

The evidence model retains correspondence between claim versions and source-version evidence. It supports:

- immutable source and evidence versions;
- evidence transition records;
- stale-support marking after evidence changes;
- **AND** support groups, where all required members must remain supported;
- **OR** support groups, where at least one independently sufficient alternative may support the claim;
- selective revalidation; and
- evidence-grounded repair proposals and editor-triggered commits.

A changed passage is not automatically a valid replacement for old evidence. A new source passage must be checked before it is treated as supporting a claim. Historical evidence and validation records remain available for audit.

## 4. Research question and contribution claims

### 4.1 Primary research question

Can qualifier-sensitive claim-lineage reconciliation distinguish wording variation from proposition-level changes and structural claim transformations across successive persistent RAG answer versions, while preserving source-version evidence correspondence and enabling selective revalidation?

### 4.2 Intended contributions

| ID | Intended contribution | Current evidence status |
|---|---|---|
| C1 | Claim identity model separating lineage, proposition version and answer occurrence | Implemented in V4 prototype; covered by regression tests |
| C2 | Qualifier-sensitive transition reconciliation with ambiguity abstention and split/merge representation | Implemented heuristically; current source-disjoint diagnostic is weak |
| C3 | Version-specific evidence correspondence, AND/OR support groups and stale-support updates | Implemented; engineering regression coverage exists |
| C4 | Natural-language source-evolution benchmark with provenance and annotation controls | Partial: 49 development episodes and 20 source-disjoint test episodes; 20 test labels remain AI-assisted provisional |
| C5 | Persistent RAG answer-maintenance prototype with selective revalidation and repair | Integration exists; full provider-backed generated-answer experiment has not been completed |

The table intentionally distinguishes implementation from research validation. The architecture being implemented does not prove that it is accurate, superior or generalizable.

### 4.3 Safe contribution wording

Use this wording in a report, abstract draft or presentation:

> AXIOM V4 presents a qualifier-sensitive claim-lineage reconciliation layer for persistent RAG answers under source evolution. The model distinguishes persistent claim lineage, proposition versions and answer occurrences; represents typed transitions across successive answer versions, including multi-endpoint split and merge; and maintains version-specific evidence-support correspondence for selective revalidation. The current implementation is a deterministic heuristic prototype, and its empirical effectiveness remains under evaluation.

Do **not** use claims such as:
- “the first system to maintain RAG answers as sources evolve”;
- “the first claim-lineage or provenance system”;
- “solves stale knowledge in RAG”;
- “outperforms existing systems”;
- “achieves reliable split/merge detection”; or
- “publication-ready” / “validated” without new supporting evidence.

## 5. Prior-art landscape and comparison

This section separates peer-reviewed research, preprints and software repositories. A feature not visible in a README or in a limited code inspection is recorded as **not established in the inspected material**, not as proof that the system lacks it.

### 5.1 Research systems

#### ERASE — Language Modeling with Editable External Knowledge

**Source:** Li et al., Findings of NAACL 2025.  
https://aclanthology.org/2025.findings-naacl.168/

ERASE updates an external knowledge base when new documents are acquired. It retrieves related stored facts and decides whether to keep, edit or delete them, aiming to prevent outdated facts from affecting later answers. It is direct prior art for updating external facts in response to source evolution.

**Overlap:** evolving knowledge, fact updates and improved QA under document streams.

**AXIOM V4 scope distinction:** AXIOM's research object is the transition between claim occurrences in successive persistent answer versions, with separate lineage/proposition-version/occurrence identities and qualifier-sensitive typed transitions. ERASE's central mechanism is editing stored knowledge-base entries at document acquisition time.

**Caution:** this is a distinction in the published problem formulation and method, not proof that ERASE cannot be adapted to answer-claim lineage.

#### VersionRAG — Version-Aware Retrieval-Augmented Generation for Evolving Documents

**Source:** Stuhlmann et al., arXiv:2510.08109; listed in the AXIOM related-work audit as Findings of EACL 2027, to appear.  
Paper: https://arxiv.org/abs/2510.08109  
Repository reference: https://github.com/jofulab/versionrag

VersionRAG explicitly models document/version/change lineage and routes queries to version-aware retrieval. Its evaluation includes software and legal document-version QA.

**Overlap:** source-version history, change representation and RAG over evolving documents.

**AXIOM V4 scope distinction:** the VersionRAG core modules inspected for the existing AXIOM audit model document, version, content and change objects, with version-aware retrieval. The inspected schemas and retrieval paths did not expose the same persistent answer-claim occurrence/proposition-version lineage or qualifier-sensitive claim transition graph. AXIOM's proposed unit of reconciliation is the answer claim across answer revisions, not only a source document version or retrieval result.

**Inspection boundary:** the prior audit inspected the README, graph builder, change extractor, schemas, enums, query router, graph retriever and query parser at commit `d19f2cc37d96dd936a2c18fad63618a55c8f43b2`. This was a core-module spot-check, not an exhaustive review of every file, dataset or later revision.

#### EvoLog — Tracking Knowledge Evolution with Logs for RAG

**Source:** Ren et al., arXiv:2612.30707.  
https://arxiv.org/abs/2612.30707

EvoLog records source Add/Replace/Delete/Restore operations and uses source-version applicability to prevent outdated evidence from being returned for a query's temporal scope.

**Overlap:** source-state evolution, append-only change history and stale-evidence avoidance.

**AXIOM V4 scope distinction:** AXIOM records evidence transitions as part of claim-level reconciliation across persistent answer versions. Its central question is whether a later answer claim continues, qualifies, modifies, contradicts, splits, merges or retires an earlier claim.

**Caution:** EvoLog is close prior art for source/evidence evolution. AXIOM must not claim source-update logging, stale-evidence filtering or dynamic RAG as new.

#### When Does a Memory Descendant Need Repair? Structural Lineage vs. Stale State in Persistent Agent Memory

**Source:** Chae et al., arXiv:2611.35443.  
https://arxiv.org/abs/2611.35443

This work distinguishes structural dependency from material-support provenance in persistent agent memory, studies which descendants become stale after source corrections, and investigates selective repair.

**Overlap:** persistent lineage, evidence/material support, stale-state detection and selective repair. This is particularly relevant to AXIOM's evidence-support graph.

**AXIOM V4 scope distinction:** AXIOM's explicit model distinguishes claim lineage, proposition version and answer occurrence, and classifies qualifier-sensitive transitions between answer revisions. The memory-descendant work focuses on dependency/support structure and repair adequacy in persistent agent memory.

**Research implication:** AXIOM's AND/OR support groups and stale-support mechanism must be compared directly with the paper's material-support provenance and support certificates. This is a real conceptual overlap, not a peripheral citation.

#### From Faulty Memories to Corrected Actions

**Source:** Yu et al., arXiv:2608.10502.  
https://arxiv.org/abs/2608.10502  
Code: https://github.com/xiaoqi-7/memory-rollback

This work builds a typed memory-to-action dependency graph, checks independent trusted support, deactivates unsupported memory state and selectively replays affected execution to repair answers and persistent state.

**Overlap:** provenance, independent evidence support, selective repair and preservation of unaffected state.

**AXIOM V4 scope distinction:** AXIOM's core unit is a claim occurrence/proposition lineage across answer versions and its qualifier-sensitive transition. The cited work's core task is recovery across memory and agent execution traces after diagnosed faulty memories.

**Caution:** selective repair and dependency tracing are established ideas. AXIOM must demonstrate a measurable benefit from its claim-transition representation rather than relying on the existence of an audit graph.

#### MHG-Mem and Entity-Event RAG

- MHG-Mem, *Remembering Through Change: Provenance-Preserving Hypergraph Memory for Multimodal Agents*: https://arxiv.org/abs/2610.29995
- *Respecting Temporal-Causal Consistency — Entity-Event RAG*, EACL 2026: https://aclanthology.org/2026.eacl-long.90/

These are adjacent work on provenance-preserving evolving memory and temporal/causal consistency in RAG. They reinforce that temporal evolution, provenance and change-aware retrieval are not individually novel. The present document does not assert a full implementation-level comparison with these systems.

#### LedgerRAG — Governance-Driven Agentic Chain of Retrieval for Dynamic Knowledge Scenarios

**Source:** Wang et al., *Electronics* 15(7), 1376 (26 March 2026).  
Paper: https://www.mdpi.com/2079-9292/15/7/1376  
DOI: https://doi.org/10.3390/electronics15071376

LedgerRAG maintains a claim-level evidence ledger. It uses evidence coverage, temporal validity, source authority and conflict signals to trigger retrieval, refresh and stopping decisions. Ledger entries include evidence text and metadata such as timestamp, authority, stance and relevance; ledger deltas are retained in an audit log. The paper evaluates regulatory change, cross-source conflict and streaming updates.

**Overlap:** this is a close comparator for claim-level evidence state, dynamic RAG governance, temporal validity, conflict handling and auditability. These are not novel AXIOM contributions in isolation.

**AXIOM V4 scope distinction:** the paper's central object is the evolving claim–evidence ledger that governs retrieval and current-answer generation. AXIOM V4's proposed object is the transition between claim occurrences in successive persistent answer versions, explicitly separating claim lineage, proposition version and answer occurrence and assigning typed qualifier-sensitive transitions, including split and merge. The reviewed paper does not establish this same identity model or transition graph. This is a paper-level scope distinction, not proof that LedgerRAG could not be extended to include it.

#### MEMOREPAIR — Barrier-First Cascade Repair in Agentic Memory

**Source:** Zhao et al., arXiv:2605.07242.  
Paper: https://arxiv.org/abs/2605.07242

MEMOREPAIR formalizes cascade updates in persistent agent memory. After source deletion, correction or interface migration, it withdraws affected descendants before repair, constructs successors from retained support and repaired predecessors, and republishes only validated predecessor-closed successors. Its fixed repair-cost selection problem is reduced to maximum-weight predecessor closure and solved with an s-t min-cut.

**Overlap:** dependency/influence provenance, invalidation propagation, stale derived-state withdrawal, support-aware repair and validated successor publication are direct prior art for cascading repair.

**AXIOM V4 scope distinction:** MEMOREPAIR's unit is the derived artifact in an agent-memory dependency cascade; AXIOM V4's unit is the claim occurrence/proposition lineage across answer revisions and the qualifier-sensitive semantic transition between them. This does not make AXIOM's repair workflow novel. AXIOM must show that claim-transition classification adds measurable value beyond dependency-aware invalidation and repair.

#### ChronoMem — Version Control and Semantic Rollback for Large Language Model Agent Memory

**Source:** Su et al., arXiv:2607.27773.  
Paper: https://arxiv.org/abs/2607.27773

ChronoMem adds whole-memory snapshots, structured version histories and natural-language semantic rollback to persistent LLM-agent memory. Its post-exposure evaluation tests whether an agent can answer and summarize as if later updates had not occurred.

**Overlap:** persistent memory version histories, correction handling, historical state selection and rollback-consistent downstream behavior.

**AXIOM V4 scope distinction:** ChronoMem's central operation is selecting and restoring a prior global memory state. AXIOM V4's proposed operation reconciles individual claim occurrences across successive answer versions rather than rolling back the whole memory state. The reviewed paper does not establish the same qualifier-sensitive claim-transition taxonomy or three-layer claim identity model. This is a paper-level comparison, not an exhaustive implementation comparison.

### 5.2 GitHub software comparators

#### Sovereign Black Ice

Repository: https://github.com/Monke-06/sovereign2

The public project description presents a local-first knowledge-integrity and impact-tracking system. Its documented workflow includes document versioning, claim extraction/comparison, evidence-linked AI answers, impact analysis and human review.

**Overlap:** this is one of the closest functional/product overlaps among the inspected GitHub projects.

**AXIOM V4 distinction:** the V4 specification defines a formal three-layer claim identity and a qualifier-sensitive transition taxonomy, including multi-endpoint split/merge and explicit inconclusive/withdrawal semantics. The repository README establishes the project's broad workflow, but does not by itself establish whether the implementation contains an equivalent model. A source-code and schema-level comparison remains necessary before making stronger claims.

#### RAGBrain

Repository: https://github.com/Nagendhra-Madishetti/ragbrain

The public repository describes a bi-temporal RAG framework with event time and system time, as-of retrieval, system-time replay, provenance and audit.

**Overlap:** temporal facts, evolving knowledge, provenance, historical state and grounded answers.

**AXIOM V4 distinction:** RAGBrain's described center is reconstructing what the system knew at a past time using bi-temporal fact state. AXIOM's center is reconciling the identity and semantic transition of claims across persistent answer versions, including qualifier changes and split/merge.

**Caution:** temporal fact history is strong adjacent prior art; do not position AXIOM as novel merely because it preserves history.

#### raglineage

Repository: https://github.com/PranavMotarwar/raglineage

The README describes immutable lineage nodes for retrievable units, source references, transform chains, content hashes, dataset versioning/diffing, incremental rebuilds, answer auditing and staleness checks.

**Overlap:** lineage-aware RAG, versioned provenance, answer auditing and staleness detection.

**AXIOM V4 distinction:** the documented atomic unit in raglineage is a retrievable lineage node/chunk with its transform and dataset history. AXIOM's V4 research unit is a claim occurrence linked to a proposition version and persistent claim lineage, with typed semantic transitions between answer versions.

**Caution:** this is based on public repository documentation. A full code-level comparison has not been completed.

#### Stale-Aware RAG over Versioned Documents

Repository: https://github.com/janhavi2729/stale-aware-rag

The README describes a verification cascade that detects obsolete retrieved chunks and replaces them with current authoritative revisions before generation.

**Overlap:** stale evidence detection and repair under source/document versioning.

**AXIOM V4 distinction:** the described system repairs retrieval context before generation; AXIOM V4 reconciles claims already present in persistent answer versions and preserves their lineage and evidence correspondence.

**Caution:** the public repository appears to be a small project with a limited commit history in the inspected search result. The comparison is README-level, not a proof of implementation boundaries.

#### KBVC — Knowledge Base Version Control

Repository: https://github.com/Saiyam-Sandhir-Jain/kbvc

This project was included in the initial GitHub landscape review as an adjacent knowledge-lifecycle/version-control system. It should be treated as a secondary comparator until its current repository contents and implementation are inspected directly. Do not use it as evidence of a precise feature absence or claim a verified technical distinction from README-level information alone.

### 5.3 Comparison matrix

Legend:
- **Yes** = documented or implemented in the inspected source.
- **Partial / adjacent** = related capability, but not the same stated unit or task.
- **Not established** = not demonstrated in the inspected material; not proof of absence.
- **Heuristic prototype** = implemented, but not empirically validated to the required standard.

| Capability / research unit | AXIOM V4 | ERASE | VersionRAG | EvoLog | LedgerRAG | Memory Descendant Repair | Faulty Memories Repair | MEMOREPAIR | ChronoMem | Sovereign Black Ice | RAGBrain | raglineage | Stale-Aware RAG |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Source/document evolution | Yes | Yes | Yes | Yes | Yes | Yes | Yes | Source/artifact corrections | Memory snapshots | Yes | Yes | Yes | Yes |
| Historical provenance/change records | Yes | Fact edits | Version/change graph | Evolution log | Append-oriented evidence ledger | Dependency/support history | Memory/action trace | Repair-event/successor history | Snapshot/version history | Yes, per README | Bi-temporal facts | Lineage graph | Version metadata |
| Persistent answer or memory history | Yes | Knowledge-base state | Not central in inspected modules | Not central in reviewed formulation | Claim-level evidence state; answer-claim lineage not established | Yes, persistent memory | Yes, answer/trace state | Derived artifact dependency graph | Whole-memory history | Yes, per README | Yes, fact/system-time replay | Answer audit | Not central |
| Claim lineage distinct from proposition version and occurrence | Yes | Not established | Not established in inspected modules | Not central | Not established in reviewed formulation | Related memory lineage, different model | Related trace dependencies | Not central to stated repair contract | Not central to rollback task | Not established from README | Fact identity/history | Chunk lineage | Not established |
| Qualifier-sensitive claim transition taxonomy | Heuristic prototype | Not central | Not established in inspected modules | Not central | Not established in reviewed formulation | Not central | Not central to stated task | Not central | Not central | Claim comparison documented; exact taxonomy not established | Temporal fact changes, not same taxonomy established | Not central | Not central |
| Split/merge answer-claim transitions | Heuristic prototype | Not established | Not established in inspected modules | Not central | Not established in reviewed formulation | Not central | Not central | Not central | Not central | Not established from README | Not established | Not established | Not established |
| Explicit ambiguity abstention / withdrawal evidence semantics | Implemented in prototype | Different edit decisions | Not established | Source applicability rules | Temporal/conflict triggers, different semantics | Different repair decisions | Fault/support decisions | Withdrawal barrier/validated publication | Rollback selection | Not established from README | Temporal validity controls | Not established | Cascade verification |
| Version-specific evidence support | Yes | Fact/source association | Document/version/content graph | Passage/source applicability | Claim-level evidence ledger with stance/time/authority | Material-support provenance | Independent support checks | Retained support and influence dependencies | Memory snapshots | Evidence-linked answers per README | Fact provenance | Source lineage | Current authoritative replacement |
| AND/OR support groups | Yes | Not established | Not established | Not established | Evidence sets, different representation | Support certificates/material support | Independent support check | Retained support dependencies | Not established | Not established from README | Not established | Not established | Not established |
| Selective revalidation/repair | Yes | Knowledge-base editing | Version-aware retrieval | Retrieval filtering | Triggered evidence refresh/retrieval | Selective memory repair | Selective execution replay | Barrier-first cascade repair | Global semantic rollback | Impact analysis/review | Temporal filtering/replay | Incremental rebuild | Chunk replacement |
| Full generated persistent-answer maintenance evaluation | Not completed | Evolving QA evaluated | VersionQA evaluated | Dynamic RAG evaluated | Dynamic knowledge governance benchmark | Memory repair evaluated | Agent recovery evaluated | Agent-memory repair benchmarks | Post-exposure rollback evaluation | Not established here | Benchmarks described | Not established here | Project benchmark plan |

This matrix is a research map, not a claim that every system was run under identical conditions. The systems solve overlapping but non-identical tasks; their published scores must not be ranked as if they were directly comparable.

## 6. What the current experiments establish

### 6.1 Engineering verification

At frozen V4 head `0fb31d76c94dfd5e6cdd277dac433b2cf1168b77`, the repository records:

- 282 unit, integration and end-to-end tests passed in the latest full CI workflows;
- push workflow #1172 passed: https://github.com/trilochan-prabakar/AXIOM/actions/runs/53323001361
- PR workflow #1173 passed: https://github.com/trilochan-prabakar/AXIOM/actions/runs/53323006456
- V4 dataset validation/evaluation and annotation-evidence checks passed;
- source-disjoint combined-corpus checks passed;
- V3 evaluations, PostgreSQL backup/restore, Docker Compose validation and Docker image build passed.

These establish engineering regression/CI status at that commit. They do not establish research validity, semantic accuracy or superiority.

### 6.2 Current source-disjoint diagnostic

The latest combined source-disjoint test corpus contains 20 episodes across four source groups:

- OpenSSL: 6
- IETF HTTP caching: 5
- PostgreSQL: 5
- Go: 4

All 20 reference transition graphs are marked `ai_assisted_provisional`. They have not been independently adjudicated. Current AXIOM V4 results recorded in the repository:

| Metric | Result |
|---|---:|
| Exact episode-graph match | 5/20 (0.2500) |
| Micro precision | 0.1852 |
| Micro recall | 0.2500 |
| Micro-F1 | 0.2128 |
| Macro-F1 | 0.1292 |
| Qualifier-sensitive recall | 0.2632 |
| False-paraphrase rate | 1.0000 |
| Split recall | 0.0000 |
| Merge recall | 0.0000 |

This is a weak diagnostic result. It is not an independent-gold test and does not support a generalization or superiority claim.

The current error analysis identifies:
- candidate abstention / `INCONCLUSIVE` plus `NEW` outcomes;
- transition-taxonomy disagreements on matched pairs; and
- inconclusive classifications where the candidate matcher finds a pair but the relation classifier abstains.

The 20-episode corpus contains no split or merge gold transitions. Therefore, the reported zero split/merge recall is a lack-of-coverage result, not a representative measurement of split/merge capability. The implementation has split/merge logic and regression tests, but this corpus does not validate it empirically.

### 6.3 Baselines

Exact-normalized, fuzzy-greedy, existing-V2 and hybrid exact-plus-V2 adapters each recorded zero micro-F1 on the current 20-episode evaluator. This does **not** establish that AXIOM is superior. The dataset is small and provisional, and the adapter output spaces differ: some baselines cannot emit the full transition taxonomy or explicit inconclusive edges. Baseline failure must be investigated and the comparison made fair before drawing conclusions.

### 6.4 Answer-maintenance experiment

The provider-backed harness exists, but a real-provider generated-answer experiment has not been completed because provider endpoint/model configuration was absent in CI. Both planned answer-generation paths make one answer-generation call per episode; no generation-call savings are claimed.

The available five-episode synthetic answer-maintenance proxy is not a full generated-RAG experiment. The simple claim-level fuzzy selective baseline ties AXIOM on all reported correctness metrics and processes the same number of proxy claims. AXIOM has not demonstrated an advantage over that baseline on this proxy.

### 6.5 Annotation status

The 49-episode development corpus includes researcher-authored and public-source-derived cases; some source-derived labels are AI-assisted provisional. The two recorded review passes share a model/workflow and are retrospective/non-blind. They are internal consistency checks, not independent model-family review or ground truth.

The project protocol explicitly accepts AI-first annotation; human annotators are not a prerequisite. However, AI annotation must be disclosed accurately. A distinct model-family blind review can provide cross-model scrutiny, but it is not automatically human ground truth or statistical independence.

## 7. Threats to validity

1. **Small evaluation sample:** 20 source-disjoint episodes are insufficient for stable per-category conclusions.
2. **Provisional labels:** all current source-disjoint reference graphs are AI-assisted provisional, not independently adjudicated gold.
3. **Coverage gaps:** the source-disjoint set has no split/merge gold cases.
4. **Heuristic representation:** implicit qualifiers, clause scope, modality and proposition decomposition are not fully resolved.
5. **Candidate-retrieval errors:** a correct relation cannot be classified if the correct predecessor is not proposed or matched.
6. **Taxonomy ambiguity:** some real-world transitions may reasonably be labelled differently without clearer annotation rules and evidence.
7. **Baseline asymmetry:** current adapters do not all support the same output labels or structural edges.
8. **Synthetic answer proxy:** the available proxy is not a generated-RAG quality evaluation.
9. **No provider-backed run:** the full answer-maintenance harness has not been run against a real configured provider.
10. **No external reproduction:** no independent third-party reproduction is recorded.
11. **Prior-art incompleteness:** LedgerRAG, MEMOREPAIR and ChronoMem are now included as close paper-level comparators; no source-code audit or matched experimental comparison has been completed for them. Some other software comparisons remain README-level.
12. **No calibrated confidence claim:** heuristic candidate scores must not be presented as calibrated probabilities.

## 8. Research closeout requirements

The following items are not required to call the engineering implementation frozen, but they are required before making strong academic effectiveness or superiority claims.

### Priority 1 — Freeze the current diagnostic and annotation packet

- Preserve the 20-episode source-disjoint corpus and its current metrics as an immutable diagnostic snapshot.
- Do not tune thresholds, prompts, features or labels against it.
- Keep the blind review packet free of AXIOM predictions and provisional labels.
- Preserve raw model outputs, provider/model identifiers, prompts, packet hashes and timestamps.

### Priority 2 — Complete cross-model AI review

- Run the blind packet through a genuinely distinct model family/provider.
- Supply only the episode claims, source references and annotation guideline.
- Require relation labels, endpoint indices, rationales and source locators.
- Preserve raw output unchanged and validate it mechanically.
- Compare disagreements only after both submissions are locked.
- Use a separately prompted adjudication pass for disagreements; retain `INCONCLUSIVE` where evidence remains insufficient.
- Keep all AI-derived labels explicitly provisional and describe the dependence structure.

### Priority 3 — Expand and rebalance the benchmark

- Continue toward the existing 600-episode collection target.
- Add substantial split and merge coverage, as well as hard paraphrase/qualifier negatives.
- Balance the canonical transition classes and qualifier families.
- Keep source groups, scenario families and templates disjoint across development, calibration and test.
- Freeze a new test set before any method or threshold changes.
- Report confidence intervals and per-class metrics, not only pooled F1.

### Priority 4 — Repair the evaluation design before comparing algorithms

- Separate candidate retrieval from relation classification.
- Ensure every baseline receives identical input and context.
- Either extend baselines to the canonical taxonomy or compare only on a clearly defined common subset.
- Include exact, fuzzy, embedding, NLI, LLM-judge, existing V2 and fair hybrid baselines where each actually runs.
- Include ablations for qualifier features, global assignment, split/merge, abstention and evidence support.
- Report unsupported labels, timeouts, abstentions, thresholds, calibration, model versions, runtime and cost.
- Do not treat a baseline's inability to emit a label as evidence that AXIOM correctly predicts that label.

### Priority 5 — Complete the end-to-end answer-maintenance experiment

- Run the existing provider-backed harness on a documented, reproducible provider/model configuration.
- Preserve raw generated answers, extracted claims, transition graphs, model identifiers, prompts and input hashes.
- Compare selective maintenance with full regeneration and a simple claim-level selective baseline.
- Use independent answer-quality assessment, not only exact normalized claim coverage.
- Measure correctness, unsupported additions, unaffected-content preservation, latency, tokens and cost.
- Do not claim savings unless the experiment measures them.

### Priority 6 — Complete direct prior-art review

- Compare AXIOM's support groups and stale-support semantics directly with material-support provenance/certificates in *When Does a Memory Descendant Need Repair?*
- Compare repair proposal/commit behavior with the memory-to-action dependency graph and independent-support checks in *From Faulty Memories to Corrected Actions*.\n- Compare AXIOM's claim-transition layer with LedgerRAG's claim-level evidence ledger; distinguish answer-revision lineage from evidence-ledger governance.\n- Compare AXIOM's repair semantics with MEMOREPAIR's barrier-first withdrawal and predecessor-closed successor publication.\n- Compare AXIOM's per-claim revision reconciliation with ChronoMem's whole-memory semantic rollback.
- Expand the VersionRAG review to datasets and evaluation scripts.
- Inspect Sovereign Black Ice, RAGBrain, raglineage, Stale-Aware RAG and KBVC source schemas and tests before asserting feature absence.
- Recheck the literature and public repositories immediately before paper submission.

### Priority 7 — Independent reproduction

- Provide a clean environment, pinned dependencies, exact commands, immutable dataset hashes and expected artifact schema.
- Have another person/team reproduce the benchmark and at least one end-to-end workflow from a clean checkout.
- Record differences rather than silently adjusting the reproduction.

## 9. What can be claimed today

| Statement | Safe today? | Reason |
|---|---|---|
| AXIOM V4 has a locked research direction and specified contribution | **Yes** | Authoritative specification and implementation exist |
| Three-layer claim identity is implemented | **Yes, as prototype** | Present in implementation and regression coverage |
| Qualifier-sensitive transition taxonomy is implemented | **Yes, heuristically** | Implemented, but empirical diagnostic is weak |
| Split/merge transitions are implemented | **Yes, as prototype** | Logic and tests exist; current source-disjoint corpus does not evaluate them |
| Version-specific evidence support and selective revalidation are implemented | **Yes** | Present in V4 implementation and CI |
| 283 tests passed on current verified head | **Yes** | Current-head push and PR workflows passed on `c17a96c` |
| V4 generalizes to unseen source domains | **No** | Current source-disjoint labels are provisional and sample is small |
| V4 outperforms existing methods | **No** | Baseline comparison is limited and not yet fair enough |
| V4 improves full generated-RAG answer maintenance | **No** | Real-provider experiment not completed |
| V4 is publication-ready | **No** | Research validity, evaluation and reproduction gaps remain |

## 10. Final disposition

**Engineering disposition:** V4 implementation is frozen for this research-closeout pass at `c17a96c54a0427cf7211aceee7163c0896a88dc5`. Current-head push workflow #1188 and PR workflow #1189 both passed; the full pytest suite reported **283 passed, 1 warning**. Dataset validation/evaluation, platform integration checks, PostgreSQL backup/restore and Docker image build also passed. The optional provider-backed answer-maintenance experiment was skipped because provider configuration is absent.

**Research disposition:** the contribution is specified and implemented as a heuristic research prototype. Its empirical effectiveness remains provisional. The current 20-episode source-disjoint diagnostic is weak; the labels are AI-assisted provisional; split/merge are not represented in the test set; fair baseline investigation and real-provider answer-maintenance evaluation remain outstanding.

**Prior-art disposition:** the broad problem is established prior art. AXIOM's defensible scope is the particular combination of three-layer claim identity, qualifier-sensitive transition reconciliation across persistent answer versions, multi-endpoint transition representation and version-specific evidence-support correspondence. This is a scoped contribution hypothesis, not a global first claim.

**Change-control disposition:** this document is a documentation artifact only. It does not authorize changes to V4 implementation, branch history, PR state or release tags. The existing `v4-development` branch and draft PR #3 remain untouched. V5 planning may proceed separately after this V4 research-positioning document is reviewed.

---

## References and repository records

### AXIOM primary records

- [AXIOM repository](https://github.com/trilochan-prabakar/AXIOM)
- [V4 research specification](AXIOM_V4_RESEARCH_SPECIFICATION.md)
- [V4 related-work audit](AXIOM_V4_RELATED_WORK_AUDIT.md)
- [V4 implementation status](AXIOM_V4_IMPLEMENTATION_STATUS.md)
- [V4 benchmark protocol](AXIOM_V4_BENCHMARK_PROTOCOL.md)
- [V4 source-disjoint error analysis](AXIOM_V4_SOURCE_DISJOINT_ERROR_ANALYSIS.md)
- [V4 blind source-disjoint review packet protocol](AXIOM_V4_BLIND_SOURCE_DISJOINT_REVIEW.md)
- [V4 dataset provenance and license review](AXIOM_V4_DATA_PROVENANCE_AND_LICENSES.md)
- [Current verified V4 head](https://github.com/trilochan-prabakar/AXIOM/commit/c17a96c54a0427cf7211aceee7163c0896a88dc5)
- [Current-head push CI workflow #1188](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53335589024)
- [Current-head PR CI workflow #1189](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53335595411)
- [Open draft PR #3](https://github.com/trilochan-prabakar/AXIOM/pull/3)

### Research prior art

- Li et al. (2025), [Language Modeling with Editable External Knowledge](https://aclanthology.org/2025.findings-naacl.168/)
- Stuhlmann et al., [Version-Aware Retrieval-Augmented Generation for Evolving Documents](https://arxiv.org/abs/2510.08109)
- Ren et al., [EvoLog: Tracking Knowledge Evolution with Logs for RAG](https://arxiv.org/abs/2612.30707)
- Chae et al., [When Does a Memory Descendant Need Repair?](https://arxiv.org/abs/2611.35443)
- Wang et al., [LedgerRAG: Governance-Driven Agentic Chain of Retrieval for Dynamic Knowledge Scenarios](https://www.mdpi.com/2079-9292/15/7/1376)\n- Zhao et al., [MEMOREPAIR: Barrier-First Cascade Repair in Agentic Memory](https://arxiv.org/abs/2605.07242)\n- Su et al., [ChronoMem: Version Control and Semantic Rollback for LLM Agent Memory](https://arxiv.org/abs/2607.27773)\n- Yu et al., [From Faulty Memories to Corrected Actions](https://arxiv.org/abs/2608.10502)
- [MHG-Mem](https://arxiv.org/abs/2610.29995)
- [Entity-Event RAG](https://aclanthology.org/2026.eacl-long.90/)

### GitHub software comparators

- [Sovereign Black Ice](https://github.com/Monke-06/sovereign2)
- [RAGBrain](https://github.com/Nagendhra-Madishetti/ragbrain)
- [raglineage](https://github.com/PranavMotarwar/raglineage)
- [Stale-Aware RAG](https://github.com/janhavi2729/stale-aware-rag)
- [KBVC](https://github.com/Saiyam-Sandhir-Jain/kbvc)
