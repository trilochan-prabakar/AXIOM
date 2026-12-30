# Architecture

## Lifecycle

1. **Ingest** — a logical document receives immutable numbered versions. Each version is SHA-256 hashed and split into sentence-sized evidence chunks.
2. **Generate and register** — an answer is stored as an immutable answer version. The baseline splits it into sentence-level claim occurrences and links each claim to its strongest lexical evidence chunk.
3. **Detect evolution** — a source revision creates a new document version. Added and removed chunk hashes are reported; previous content remains stored.
4. **Impact analysis** — claim occurrences are affected when their linked evidence belongs to a superseded document version.
5. **Revalidate** — the baseline checks the latest source for a close lexical match. This is deliberately conservative and is not an entailment model.
6. **Repair or abstain** — this baseline does not invent replacement claims. Unsupported claims are marked unresolved for review. A future repair adapter may propose a replacement, but it must pass evidence validation before commit.
7. **Audit** — maintenance events preserve decisions and method metadata. Answer versions are immutable.

## Data model

- Document → DocumentVersion → EvidenceChunk
- Answer → AnswerVersion → ClaimOccurrence → Claim
- ClaimOccurrence → EvidenceSnapshot → EvidenceChunk
- Answer → append-only MaintenanceEvent

The prototype uses one evidence snapshot per claim occurrence. The research design can extend this to evidence groups: alternative groups (OR semantics) and joint groups (AND semantics), with provenance independence checks.

## Invariants

- Source and answer history is append-only.
- Identical source content is idempotent.
- A source change is not treated as proof of falsity.
- Unaffected claim text is never rewritten by maintenance.
- Ambiguous evidence results in abstention.
- The current answer pointer changes only when a validated answer version is committed. The baseline currently performs no automatic repair.

## Planned research extensions

- Claim identity and lineage across paraphrase, split, merge, and replacement.
- Multiple alternative and joint evidence groups.
- Semantic NLI with calibrated thresholds and human-labelled evaluation.
- Retrieval of independent alternative evidence.
- Validated claim-level repair with transactional answer assembly.
- PostgreSQL backend, vector retrieval, UI, and experiment tracking.
