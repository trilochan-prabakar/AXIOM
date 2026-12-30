# AnswerPatch V2 Evaluation Protocol

## Comparators

1. No maintenance: retain prior answer without source revalidation.
2. Full regeneration: rerun generation and validate all claims after every source change.
3. V1 selective lexical baseline: revalidate claims with changed linked source versions using lexical overlap.
4. V2 dependency-selective NLI: use claim/evidence groups, current-version retrieval and NLI validation where a model is configured.

## Required measures

- Claim-level entailment/contradiction/neutral macro-F1.
- Affected-claim precision, recall and F1.
- Evidence-group decision accuracy, reported separately for ALTERNATIVE and JOINT.
- Alternative evidence recovery rate.
- Unaffected-claim preservation.
- Selective revalidation ratio and avoided checks versus full regeneration.
- Repair precision, repair recall, unsupported-addition rate and human acceptance.
- Expected calibration error, Brier score and reliability diagrams.
- Latency, token cost and model calls versus full regeneration.

## Calibration

Fit temperature on a held-out calibration split, never on the final test set. Report the model identifier, tokenizer, model revision, temperature, class priors, decision thresholds and ECE. The default temperature of 1.0 is uncalibrated. The lexical baseline is not an NLI system and must be reported separately.

## Controlled V2 smoke benchmark

Run answerpatch --db answerpatch.db v2-evaluate --output v2-evaluation.json. It creates a three-claim answer, changes one evidence sentence, preserves two unchanged evidence hashes, and compares selective checks with checking every claim. The report explicitly labels this as a hand-authored workflow benchmark and does not claim general accuracy.

## Dataset protocol

Construct examples with additions, deletions, factual value changes, negation changes, formatting-only edits, conflicting updates, temporal changes, scope changes, and evidence moved between documents. Annotate claim/evidence pairs as entailment, contradiction or neutral, plus evidence provenance and whether the source is independent or derivative. Use two annotators and adjudicate disagreements. Keep document families separated across train/calibration/test to prevent leakage.
