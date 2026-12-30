# Evaluation protocol

## Research question

Does dependency-aware selective revalidation reduce unnecessary answer regeneration while maintaining factual correctness and preserving unaffected claims when source documents evolve?

## Baselines

1. **No maintenance** — retain the original answer without checking changed sources.
2. **Full regeneration** — regenerate every answer after any source revision.
3. **Selective lexical baseline** — revalidate only claims linked to superseded evidence (implemented here).
4. **Selective semantic system** — future NLI/retrieval/repair configuration, evaluated separately.

## Scenario construction

Create source histories with controlled edits: unchanged sentences, formatting-only edits, factual value changes, deletion, additions, conflicting updates, and irrelevant edits. Generate multi-claim answers with explicit evidence links. Include claims supported by one source and claims requiring multiple sources.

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
