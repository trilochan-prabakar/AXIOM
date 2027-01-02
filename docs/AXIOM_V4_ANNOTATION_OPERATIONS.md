# AXIOM V4 — Blind Annotation Operations

This document describes the annotation utilities added to support independent human review. The utilities do not create independent labels and do not prove that annotators worked independently.

## 1. Build a blind packet

Use the Python API:

```python
from axiom.v4_dataset import load_jsonl
from axiom.v4_annotation import build_annotation_packet
import json

rows = load_jsonl("data/v4_public_source_seed.jsonl")
packet = build_annotation_packet(rows, annotator_id="annotator-A")
with open("annotation-A.json", "w", encoding="utf-8") as output:
    json.dump(packet, output, ensure_ascii=False, indent=2)
```

The packet is sorted by episode ID, includes a SHA-256 digest of the source episode, and excludes gold transition edges and rationales. Create a separate packet for each annotator. Do not share completed annotations or model predictions before initial labels are locked.

## 2. Command-line workflow

Export a blind packet for one annotator:

```bash
axiom v4-annotation-export --input data/v4_researcher_pilot.jsonl --annotator-id reviewer-1 --output reviewer-1-packet.json
```

After the reviewer completes the packet, validate the submission against the exact original packet:

```bash
axiom v4-annotation-validate --packet reviewer-1-packet.json --submission reviewer-1-submission.json
```

Once two independently completed submissions have both passed validation, calculate agreement:

```bash
axiom v4-annotation-agreement --first reviewer-1-submission.json --second reviewer-2-submission.json
```

Keep the original packet for each annotator unchanged. Export separate packets with distinct annotator IDs. The command-line tools do not establish that reviewers were actually independent.

## 3. Complete annotations

For each packet row, fill `gold` with one or more transition edges using the canonical taxonomy and a non-empty rationale. Preserve all endpoint indices. Add `qualifier_assessments` entries where applicable:

- `side`: `previous` or `current`;
- `claim_index`: zero-based claim index;
- `family`: numeric, temporal, geographic, scope, condition, polarity, modality, or entity_relation;
- `status`: OBSERVED, EXPLICITLY_ABSENT, or UNASSESSED;
- `span`: exact supporting text span, required for OBSERVED;
- `value`: optional normalized value.

An unmentioned qualifier is not automatically EXPLICITLY_ABSENT. Use UNASSESSED when the available text does not support a safe decision.

For WITHDRAWAL, claim-set absence is insufficient. The episode must include a retirement_context object with non-empty provenance and evidence fields plus the exact previous-claim source_indices it covers. Packets preserve this context and submissions may not modify it. If explicit retirement evidence is unavailable, label the transition INCONCLUSIVE rather than WITHDRAWAL.

## 4. Validate and compare submissions

`validate_annotation_submission(packet, submission)` checks packet hashes, episode coverage, annotator identity, qualifier field structure, transition taxonomy and endpoint shapes.

`compare_annotation_submissions(first, second)` reports exact transition-graph agreement and nominal Cohen's kappa at the episode-graph level. Kappa may be undefined when expected agreement is 1. This statistic is not a substitute for reporting per-class disagreement, adjudication, annotator qualifications or confidence intervals.

## 5. Adjudication and evidence retention

Keep both raw submissions immutable. A third reviewer or documented consensus procedure should resolve disagreements after independent annotation. Preserve original labels, adjudicated labels, disagreement categories and rationale. Do not overwrite raw annotations with adjudicated results.

## 6. Current limitation

The existing 30 episodes are development-only and researcher-labelled. They are not a substitute for independent calibration or sealed test annotation. Do not move these episodes into calibration or test after seeing model behavior. New source groups and scenario families must be collected for held-out partitions.


## AI-assisted review pilot (provisional; not human annotation)

A separate AI-assisted review was recorded for the existing 30-episode development corpus:

- `research/v4_ai_annotation_pass_a.jsonl` — first review pass.
- `research/v4_ai_annotation_pass_b.jsonl` — second, separately phrased review pass.
- `research/v4_ai_annotation_agreement.json` — exact graph agreement and nominal Cohen's kappa.
- `research/v4_ai_annotation_adjudication.json` — provisional consensus record.

Both passes agree on all 30 episode graphs (100% exact agreement; nominal Cohen's kappa 1.0). This is **not** independent human inter-annotator reliability: both passes were produced by the same assistant model in a shared workflow, and the model had already inspected the researcher-labelled repository data. The agreement is an internal consistency check only. Original researcher labels remain unchanged. The records are not blinded, not a sealed evaluation, and do not establish semantic correctness. The p14 episode now carries an explicit retirement_context field identifying the removal context as researcher-supplied. It is not independently sourced evidence. The reconciler requires explicit retirement evidence before emitting WITHDRAWAL; omission alone yields INCONCLUSIVE.
