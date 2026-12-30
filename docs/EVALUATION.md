# AnswerPatch V1 Evaluation Protocol

## Research question

Does dependency-aware selective revalidation reduce unnecessary answer regeneration while maintaining factual correctness and preserving unaffected claims when source documents evolve?

## Implemented V1 harness

Run:

```bash
answerpatch --db answerpatch.db evaluate --output evaluation.json
```

The current reference benchmark creates a two-claim answer, changes the evidence for one claim, leaves the other claim unchanged, runs maintenance and reports confusion-matrix metrics. It is a deterministic smoke test for the evaluation pipeline, not a statistically meaningful performance estimate. Its hand-authored expected labels must not be presented as general system accuracy.

The automated tests also cover:
- changed and unchanged evidence in one answer;
- formatting/lexically equivalent evidence;
- source version recurrence;
- repeated maintenance idempotency;
- explicit repair validation and immutable answer history;
- full ingest → ask → revise → maintain → approve repair flow.

## Baselines

1. **No maintenance** — retain the original answer without checking changed sources.
2. **Full regeneration** — regenerate every answer after any source revision.
3. **Selective lexical baseline** — revalidate only claims linked to superseded evidence (implemented here).
4. **Selective semantic system** — future NLI/retrieval/repair configuration, evaluated separately.

## Scenario construction

Build a larger versioned dataset with controlled edits: unchanged sentences, formatting-only edits, factual value changes, deletion, additions, conflicting updates, and irrelevant edits. Generate multi-claim answers with explicit evidence links. Include claims supported by one source and claims requiring multiple sources.

## Metrics

- Affected-claim precision, recall, and F1.
- Revalidation coverage (fraction of genuinely affected claims reassessed).
- Unaffected-claim preservation rate.
- Evidence support accuracy after revalidation.
- Repair correctness and unsupported-addition rate.
- Abstention precision/recall for ambiguous or conflicting evidence.
- Answer-level factual consistency.
- Latency and model/token cost versus full regeneration.

## Reporting requirements

Publish dataset construction rules, model versions, prompts, thresholds, random seeds, and annotation guidelines. Report confidence intervals and per-edit-category results. Separate deterministic baseline results from model-assisted results. Do not label lexical overlap as semantic entailment.
