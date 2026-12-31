# V3 source-evolution evaluation

CI runs `scripts/evaluate_v3_cases.py` over `examples/v3_source_evolution_cases.json`. The labelled fixture covers unchanged evidence, factual value changes, deletion, unrelated additions, negation changes, formatting-only edits and scope changes.

The report compares two controlled policies:

1. **Selective revalidation:** preserve claims linked to unchanged sources and revalidate claims whose source changed.
2. **Full revalidation:** validate every claim against its current evidence.

The report includes per-class recall, overall accuracy, check counts and avoided checks. CI publishes the JSON report as the `answerpatch-v3-evaluation` artifact.

This is a small hand-labelled deterministic regression fixture. It is not a representative production dataset, generalized factuality estimate or statistically meaningful accuracy claim. In the default no-NLI configuration, only normalized exact evidence matches are marked supported; non-exact paraphrases remain unresolved. Model-assisted NLI results must be reported separately with model revision, held-out calibration data and thresholds.
