# AnswerPatch V2 Architecture

V2 extends the independently usable V1 application with stronger claim/evidence semantics and selective maintenance. It remains a local-first single-user system.

## V2 components

- Atomic claim decomposition (claims.py): deterministic clause decomposition by default, or optional provider-backed semantic decomposition using ANSWERPATCH_CLAIM_EXTRACTION_MODE=semantic. The mode is explicit; the deterministic extractor is not represented as an LLM semantic parser.
- Claim identity and lineage: logical claims have immutable text versions. Lineage candidates record SAME_CLAIM, SAME_FACT_REPHRASED, SPLIT_FROM, MERGED_FROM, and REPLACES_OR_RETIRED. Similarity is a candidate generator; low-confidence links require review.
- Evidence groups: ALTERNATIVE means OR (one independently sufficient member from a distinct logical source document); JOINT means AND (all required supporting members must validate). Repeated chunks from the same document cannot be counted as independent alternatives. Members carry SUPPORTS, CONTRADICTS or CONTEXTUALIZES roles.
- NLI adapter (nli.py): optional Hugging Face zero-shot NLI pipeline. Configure ANSWERPATCH_NLI_MODEL and install pip install -e ".[nli]". The model is not downloaded automatically. If no model is configured, the system explicitly labels its output as a lexical-overlap baseline, never as NLI. Lexical overlap is retrieval relevance only: it always yields NEUTRAL for support decisions and cannot authorize semantic repair.
- Confidence calibration: temperature scaling can be configured and loaded from a calibration JSON file; ECE is available for evaluation. A temperature must be fitted on a held-out labelled calibration set before claiming calibrated probabilities.
- Alternative evidence retrieval: when dependencies become stale, current-version chunks are retrieved and registered as a new alternative evidence group. Superseded evidence is excluded from current validation unless its exact content hash survives in the latest source version.
- Selective revalidation: only claims whose evidence chunk hashes disappeared from current versions are rechecked. Claims with unchanged evidence are retained without a validation pass; claims without recorded evidence are explicitly unresolved, not counted as preserved.
- Repair proposals and commits: current source sentences can be ranked as candidates using NLI when configured. A human explicitly approves a candidate; the commit path rechecks current source version, validation support and the V1 exact-source gate before creating a new answer version.
- Tamper-evident audit: V2 events form a global SHA-256 hash chain with sequence numbers, previous hashes and immutable database triggers. This detects row edits; it is not protection against an administrator replacing the entire database and recomputing the chain.

## Evidence decision semantics

For an evidence member marked SUPPORTS, entailment must be at least 0.80 and contradiction below 0.20 to count as support. A contradiction probability of at least 0.80 is recorded as a contradiction signal. Alternative groups pass if at least one supporting member passes. Joint groups pass only if every required SUPPORTS member passes. Mixed support and contradiction is CONFLICTED. Neutral, missing or stale evidence remains unresolved.

The default thresholds are conservative configuration defaults, not empirically calibrated universal cut-offs. Report model, calibration set, fitted temperature, thresholds and annotation protocol with every research evaluation.

## CLI workflow

    answerpatch --db answerpatch.db v2-register-claims --answer-id 1
    answerpatch --db answerpatch.db v2-add-evidence-group --answer-id 1 --claim-ordinal 0 --group-type ALTERNATIVE --members-json '[{"evidence_chunk_id":1,"relationship":"SUPPORTS"}]'
    answerpatch --db answerpatch.db v2-validate-claim --answer-id 1 --claim-ordinal 0
    answerpatch --db answerpatch.db v2-revalidate --answer-id 1
    answerpatch --db answerpatch.db v2-repair-proposals --answer-id 1 --claim-ordinal 0
    answerpatch --db answerpatch.db v2-audit-verify
    answerpatch --db answerpatch.db v2-evaluate --output v2-evaluation.json
    answerpatch --db answerpatch.db v2-fit-calibration --input calibration-data.json --output nli-calibration.json

## API

- POST /v2/answers/{id}/claims
- POST /v2/answers/{id}/evidence-groups
- POST /v2/answers/{id}/claims/{ordinal}/validate
- POST /v2/answers/{id}/revalidate
- POST /v2/answers/{id}/claims/{ordinal}/repair-proposals
- GET /v2/audit/verify
- GET /v2/audit/events

## Evaluation boundaries

The included benchmark compares the number of claim checks performed by dependency-selective maintenance with a full-regeneration strategy in a controlled scenario. It is a workflow and accounting benchmark, not a general factuality or NLI accuracy result. Scientific claims require a labelled multi-document dataset, held-out calibration, model ablations, confidence intervals and human adjudication.
