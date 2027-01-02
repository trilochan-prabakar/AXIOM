# AXIOM V4 — Source-disjoint evaluation error analysis

**Evaluation artifact:** GitHub Actions run #1066, artifact `axiom-v4-development-evaluations`  
**Commit evaluated:** `d721d58268c3795328d10a9decf23243e665f960`  
**Dataset:** 11 provisional episodes from two source groups (OpenSSL 3.0 Migration Guide; RFC 9111 / RFC 7234).  
**Status:** Diagnostic analysis only. The labels are AI-assisted provisional and are not independent gold truth.

## Observed result

The combined test seed is structurally source-disjoint from the 49-episode development corpus under the implemented checks. It contains 11 episodes and two distinct source URLs. This establishes only the recorded structural separation, not semantic independence or annotation independence.

The current V4 run reports:

| Metric | Result |
|---|---:|
| Exact episode-graph match | 1/11 (9.09%) |
| Micro precision | 0.0667 |
| Micro recall | 0.0909 |
| Micro F1 | 0.0769 |
| Macro F1 | 0.0625 |
| False-paraphrase rate | 1.0000 |

These results do **not** support a generalization claim. The baseline outputs are also weak on this seed: exact matching produces only unmatched NEW/WITHDRAWAL outcomes, while fuzzy and V2-derived baselines produce false paraphrase links. AXIOM V4 has one exact graph match, macro-F1 0.0625 and false-paraphrase rate 1.0000; it still produces false paraphrase, NEW and INCONCLUSIVE outcomes. The seed is too small and provisional to establish comparative superiority.

## Per-episode diagnostic

| Episode | V4 output | Main observation |
|---|---|---|
| `openssl30-low-level-deprecation-001` | FACTUAL_MODIFICATION — exact match | Correctly links informal discouragement to formal deprecation. |
| `openssl30-legacy-provider-availability-001` | INCONCLUSIVE | A multi-clause polarity/modality scope warning causes abstention despite the intended qualification. |
| `openssl30-fips-provider-default-001` | INCONCLUSIVE + NEW | The candidate score is below threshold; the current wording does not preserve enough explicit lexical structure for the heuristic matcher. |
| `openssl30-engine-to-provider-001` | REFINEMENT | The provisional label says QUALIFICATION; this is a relation-taxonomy disagreement requiring adjudication. |
| `openssl30-versioning-scheme-001` | INCONCLUSIVE | The pair is below threshold; the changed release-version notation is also extracted as a numeric qualifier. |
| `openssl30-license-change-001` | SUPERSESSION | The provisional label says FACTUAL_MODIFICATION; explicit “replaced” cue drives the algorithm's classification. |
| `rfc9111-warning-header-obsoleted-001` | INCONCLUSIVE + NEW | Candidate continuity is not recognized even though the target explicitly says the Warning field is obsolete. |
| `rfc9111-location-invalidation-modality-001` | FACTUAL_MODIFICATION | RFC identifiers 7234 and 9111 are incorrectly treated as changed numeric qualifiers; the normative modality change is not captured. |
| `rfc9111-location-origin-scope-001` | FACTUAL_MODIFICATION | RFC identifiers are again treated as numeric changes, masking the intended host-to-origin boundary refinement. |
| `rfc9111-public-directive-reuse-qualification-001` | INCONCLUSIVE + NEW | Candidate continuity is not recognized for a qualification expressed with substantially different wording. |
| `rfc9111-no-store-response-scope-001` | INCONCLUSIVE + NEW | Candidate continuity is not recognized for the changed no-store scope/reuse wording. |

## Confirmed implementation issues

1. **RFC identifiers are parsed as numeric qualifiers.** The values in “RFC 7234” and “RFC 9111” are document identifiers, not claim-level numeric values. Their extraction creates spurious qualifier deltas and can misclassify a transition.
2. **Candidate recall is inadequate for some paraphrased technical claims.** Several semantically related pairs fall below the current heuristic threshold and become INCONCLUSIVE + NEW. Abstention is safer than fabricated lineage, but the current recall is insufficient.
3. **The taxonomy labels need adjudication.** The engine and provisional labels disagree on the engine-to-provider and license-transition cases. The current corpus does not establish that either side is authoritative.
4. **Clause-scope handling is conservative but blunt.** The legacy-provider example abstains when polarity/modality markers appear across a multi-clause sentence. A clause-aware representation is needed before safely classifying that case.
5. **The benchmark is not an independent gold evaluation.** All 11 labels are AI-assisted provisional; the source groups are distinct from development sources, but the annotation process is not independent.

## Closeout decision

Do not tune thresholds or rewrite labels merely to raise the score. The next algorithmic revision should first add regression coverage for RFC/document identifiers, then improve candidate retrieval using explicit proposition/entity anchors with safeguards against generic-token collisions. Relation classification should remain separate from candidate matching. Re-adjudicate disputed labels against the cited source passages and record the rationale before treating this seed as gold.

Until those steps and a larger independently adjudicated evaluation are complete, describe V4 as an **implemented, CI-verified research prototype with provisional source-disjoint diagnostics**, not as a validated general-purpose solution or publication-ready result.

## Reproduction

The evaluation artifact is produced by the `tests` workflow on push and pull-request events. The latest completed runs for the evaluated commit are:

- [Push workflow #1066](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53304963295)
- [PR workflow #1067](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53304970113)

Both passed. The optional provider-backed answer-maintenance experiment was skipped because provider endpoint/model configuration was absent.

## Follow-up correction after the recorded run

The evaluation artifact above predates a targeted correction. The numeric extractor now treats an integer immediately following the `RFC` document prefix as an identifier rather than a claim-level numeric qualifier. A regression test covers RFC 7234/RFC 9111 extraction and ensures the host-to-origin case is not classified as a numeric factual modification. This change is committed in `c685dc3` with its regression test in `b885000`. The reported 11-case metrics above remain the pre-fix artifact metrics; a new CI evaluation is required before reporting revised metrics or claiming that the issue is resolved end-to-end.

## Post-fix CI artifact verification

The subsequent CI artifact from push workflow #1075 was downloaded and inspected after the RFC identifier correction. The source-disjoint test metrics are: exact episode-graph match 1/11 (0.0909), micro precision 0.0667, micro recall 0.0909, micro-F1 0.0769, macro-F1 0.0625 and false-paraphrase rate 1.0000. The RFC document numbers are no longer emitted as numeric qualifier deltas. The RFC location-invalidation modality case is now predicted as QUALIFICATION rather than the earlier erroneous FACTUAL_MODIFICATION; the origin-boundary case is predicted PARAPHRASE rather than numeric FACTUAL_MODIFICATION. These remain disagreements with provisional labels and require source-based adjudication. The artifact confirms the targeted extraction correction, not broad performance improvement.

The 11 episode predictions after the correction are recorded in the CI artifact. One exact graph match is the OpenSSL low-level API deprecation episode. The other ten remain disagreements, primarily INCONCLUSIVE/NEW outcomes or relation-taxonomy differences. The exact artifact is attached to the passing [push workflow #1075](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53307175735); the [PR workflow #1076](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53307178943) also passed.


## Latest normative-requirement correction and CI evaluation (2027-01-02)

The follow-up correction recognizes the specific transition in which a prior normative requirement is removed while the action remains permitted. The RFC 9111 Location/Content-Location invalidation episode is now classified as `POLARITY_OR_MODALITY_CHANGE`, matching its provisional reference label. A regression test covers the exact previous/current claim pair.

The corrected source-disjoint artifact was generated by push workflow #1082. Across the 11 provisional episodes, the updated AXIOM V4 diagnostic is:

| Metric | Latest result |
|---|---:|
| Exact episode-graph match | 2/11 (18.18%) |
| Micro precision | 0.1333 |
| Micro recall | 0.1818 |
| Micro-F1 | 0.1538 |
| Macro-F1 | 0.1875 |
| False-paraphrase rate | 1.0000 |
| Qualifier-sensitive recall | 0.2000 |
| Split recall | 0.0000 |
| Merge recall | 0.0000 |

This improves the previous artifact's 1/11 exact graph match and 0.0769 micro-F1, but remains a weak diagnostic. Ten of eleven episode graphs still disagree with the provisional reference graphs. The baselines remain at zero micro-F1 on this seed; that does not establish a reliable comparative advantage because the sample is small and the reference labels are not independent gold. False-paraphrase rate remains 1.0 and split/merge recall remains zero.

The new RFC invalidation case is one of the two exact graph matches. The artifact confirms the targeted fix; it does not establish generalization, publication readiness, or a broad performance claim. The 11 labels remain `ai_assisted_provisional`.

- [Push workflow #1082](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53308310252) — passed.
- [PR workflow #1083](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53308315746) — passed.

The optional real-provider answer-maintenance experiment remains skipped because provider endpoint/model configuration is absent. No real-provider result is claimed.


## Expanded four-source, 20-episode evaluation (2027-01-02)

The latest combined artifact from [push workflow #1134](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53316484724) was downloaded and inspected. It supersedes the 11- and 16-episode metric snapshots above for current reporting. The corpus contains 20 episodes: OpenSSL (6), IETF HTTP caching (5), PostgreSQL (5) and Go (4). Every label remains `ai_assisted_provisional`; the results below are diagnostic against provisional reference graphs, not independent-gold performance.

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

The 20-episode result is weaker than the preceding 16-episode snapshot (5/16 exact; micro-F1 0.2778; macro-F1 0.1667). The five exact matches are:

- OpenSSL low-level API deprecation — FACTUAL_MODIFICATION.
- RFC 9111 Location/Content-Location invalidation modality — POLARITY_OR_MODALITY_CHANGE.
- PostgreSQL 17 session-authorization superuser semantics — FACTUAL_MODIFICATION.
- PostgreSQL WAL filename boundary function semantics — FACTUAL_MODIFICATION.
- PostgreSQL `pg_stat_bgwriter` counter removal — FACTUAL_MODIFICATION.

The 15 mismatches, grouped by observed failure mode, are:

| Failure mode | Episodes | Interpretation |
|---|---:|---|
| Candidate abstention / INCONCLUSIVE plus NEW | 6 | Candidate retrieval or similarity scoring fails to preserve lineage for the supplied paraphrases. |
| Relation taxonomy disagreement on a matched pair | 7 | A candidate is linked, but the predicted relation differs from the provisional label. |
| INCONCLUSIVE on a matched pair | 2 | The matcher finds a candidate but deliberately abstains on relation classification. |

The seven matched-pair taxonomy disagreements include qualification versus refinement (OpenSSL engine/provider guidance), factual modification versus supersession (OpenSSL license transition), refinement versus paraphrase (RFC origin scope), factual modification versus modality change (PostgreSQL old_snapshot_threshold and Go PGO overhead), and factual modification versus paraphrase (PostgreSQL pg_stat_statements timing-column rename). These are not safely resolvable by changing thresholds alone: they require clause-level semantic representation and source-based adjudication of the reference taxonomy.

The artifact's prediction inventory contains nine INCONCLUSIVE edges, seven NEW edges, four FACTUAL_MODIFICATION edges, three POLARITY_OR_MODALITY_CHANGE edges, two PARAPHRASE edges, one REFINEMENT edge and one SUPERSESSION edge. These are edge counts, not episode counts; an episode may emit more than one edge. The source-disjoint corpus contains no split or merge gold transitions, so its zero split/merge recall is not a meaningful test of those behaviors. It indicates absent coverage, not demonstrated failure on a representative split/merge sample.

### Decision and non-tuning rule

Do not tune the threshold or edit the provisional reference labels to improve this score. The dataset is too small, all labels are provisional, and the error mix combines candidate-retrieval failures with taxonomy ambiguity. A defensible next algorithm study would need a separate development set for clause-aware proposition decomposition and candidate retrieval, followed by a new untouched evaluation set. The current 20-episode corpus should remain frozen as a diagnostic snapshot; it must not become a tuning target.

The baseline methods (exact-normalized, fuzzy-greedy, existing V2 lineage and hybrid exact+V2) each report zero micro-F1 on this 20-episode evaluator. This is not evidence of V4 superiority: the sample is provisional and the baseline comparison needs a fair, documented implementation review. The false-paraphrase rate of 1.0 remains a major warning.

**Current disposition:** V4's implementation is CI-tested, but its source-disjoint research validation is weak and provisional. No publication-ready generalization or superiority claim is supported. The optional real-provider answer-maintenance experiment was not run because provider configuration was absent. A distinct model-family blind review and external independent reproduction are also not evidenced by this artifact.

- [Push workflow #1134](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53316484724) — passed; source-disjoint artifact inspected.
- [PR workflow #1135](https://github.com/trilochan-prabakar/AXIOM/actions/runs/53316488484) — passed.
