# AXIOM V4 — Related-Work and Scope Audit

**Audit date:** 2027-01-02  
**Status:** Preliminary source-verified literature map; not a claim of exhaustive systematic review.

## Executive finding

AXIOM V4 must not claim that it is the first system to maintain evolving knowledge, track source validity, or reconcile facts as a RAG corpus changes. Those broad areas are already represented in prior work, including ERASE (Findings of NAACL 2025) and the 2026 preprint EvoLog. AXIOM's defensible research question is narrower: whether explicit qualifier-sensitive, claim-level lineage reconciliation across answer revisions can distinguish semantic continuity from material proposition changes and preserve auditable claim/evidence relationships, including one-to-many and many-to-one transitions.

This is a scope distinction to test experimentally, not proof of novelty or superiority. A final novelty claim requires a broader primary-source review and direct feature-level comparison.

## Primary sources reviewed

### 1. ERASE — Language Modeling with Editable External Knowledge

- Authors: Belinda Z. Li, Emmy Liu, Alexis Ross, Abbas Zeitoun, Graham Neubig, Jacob Andreas.
- Venue: Findings of the Association for Computational Linguistics: NAACL 2025.
- Primary source: https://aclanthology.org/2025.findings-naacl.168/
- PDF: https://aclanthology.org/2025.findings-naacl.168.pdf

ERASE updates external knowledge at document acquisition time by finding related stored facts and deciding whether to keep, edit or delete them. It evaluates evolving factual QA with CLARK-News and CLARK-Conversations, including single-hop and multi-hop edits. This overlaps with AXIOM's broad motivation of maintaining answer-relevant knowledge as sources evolve. The paper describes fact-level updates to a knowledge base; AXIOM's proposed distinction is explicit reconciliation of successive answer claims, qualifier-aware transition labels, persistent claim lineage, and evidence-version correspondence. These differences need implementation- and evaluation-level verification rather than assertion.

### 2. EvoLog — Tracking Knowledge Evolution with Logs for Retrieval-Augmented Generation

- Authors: Yuan Ren, Gang Zhou, Nan Yang, Feifei Li, Mingxue Liao, Pin Lv.
- Primary source: https://arxiv.org/abs/2612.30707
- Preprint first posted: 2026-11-05 (as shown on the arXiv record).

EvoLog explicitly models source evolution using Add, Replace, Delete and Restore operation logs, preserves original passages, tracks source-version active states, and constrains retrieval by query scope and source applicability. It evaluates dynamic RAG settings including stale-evidence interference, deletion/restoration and version evolution. This is a particularly close neighboring system for AXIOM's broad source-evolution and auditability framing.

The paper's described state model is source-version / passage oriented. The AXIOM V4 differentiation to investigate is claim-lineage reconciliation across answer versions, qualifier-sensitive distinctions (numeric, temporal, geographic, scope, condition, polarity and modality), explicit proposition-transition taxonomy, split/merge claim graph edges, and support-group-aware evidence correspondence. A direct comparison should determine whether EvoLog or cited related work also implements any of these at claim granularity. Do not state that EvoLog lacks a capability solely because the inspected sections do not mention it.

### 3. VersionRAG — Version-Aware Retrieval-Augmented Generation for Evolving Documents

- Primary source: https://arxiv.org/abs/2510.08109
- Authors in the expanded paper text: Linus Stuhlmann, Kajaluxan Mathitharan, Daniel Huwiler, Kurt Stockinger and Jonathan Fürst.
- Preprint first posted: 2025-10-09; expanded version available before this audit.

VersionRAG models document/category/version/content/change nodes, materializes explicit and implicit change facts between document versions, and routes version-specific content, version-listing and change queries through specialized retrieval paths. It reports two version-aware QA datasets: VersionQA-Software (869 questions over 882 document versions) and VersionQA-Legal (547 questions over 355 legal versions). Its work directly overlaps AXIOM's broad framing around document version lineage, source evolution and changes across versions.

The key distinction to investigate is the unit and purpose of reconciliation: VersionRAG's central task is version-aware retrieval and QA over document versions, with materialized document change facts; AXIOM V4's intended task is persistent answer-claim reconciliation, separating claim lineage, proposition version and answer occurrence, and classifying qualifier-sensitive claim transitions while tracking evidence support for those answer claims. This distinction is plausible from the published problem formulation, but it is not by itself evidence that no VersionRAG component handles claim-level or qualifier-sensitive reasoning. Inspect its full implementation and datasets and run a direct feature-level comparison before asserting separation.


### 4. Structural Alignment as the Basis to Improve Significant Change Detection in Versioned Sentences

- Authors: Tan Ping Ping, Karin Verspoor, Timothy Miller.
- Primary source: https://aclanthology.org/U15-1.pdf

This work studies versioned sentence change significance and structural alignment. It is relevant to the general task of distinguishing stylistic rewriting from meaning-changing revisions. AXIOM must acknowledge prior semantic change detection and explain its own proposition/qualifier taxonomy and persistent lineage scope.

### 5. Retrieval-Augmented Generation for Knowledge-Intensive NLP Tasks

- Authors: Patrick Lewis et al.
- Primary source: https://proceedings.neurips.cc/paper_files/paper/2020/file/6b493230205f780e1bc26945df7481e5-Paper.pdf

The foundational RAG paper already identifies provenance and knowledge updating as open issues. AXIOM should not present source-grounded answers or answer provenance alone as novel.

## Preliminary comparison matrix

| Dimension | ERASE | EvoLog | AXIOM V4 implementation |
|---|---|---|---|
| Evolving external knowledge | Yes | Yes | Yes |
| Explicit update/state history | Knowledge-base fact edits | Source operation logs and active states | Source/evidence and claim transition ledgers |
| Original evidence preservation | Knowledge-base facts are edited/managed | Original passages retained | Source/evidence versions retained |
| Retrieval-time validity filtering | Knowledge-base consistency maintenance | Explicit validity-constrained retrieval | Evidence support/revalidation path |
| Claim-level answer lineage | Not the central framing in reviewed paper | Not the central framing in reviewed sections | Explicit answer claim and lineage records |
| Qualifier-sensitive transition taxonomy | Not established in reviewed paper | Not established in reviewed sections | Implemented heuristically; evaluation outstanding |
| Explicit split/merge claim edges | Not established in reviewed paper | Not established in reviewed sections | Implemented in reconciliation prototype |
| Independent held-out evaluation for AXIOM | N/A | N/A | Not yet available |

“Not established in reviewed paper/sections” is deliberately not a claim of absence from the full system. Confirm each cell against complete primary papers, supplements and released code before publication.

## Required next prior-art checks

1. Obtain and inspect the full VersionRAG primary paper and artifact.
2. Inspect EvoLog's complete method, appendix, benchmark protocol and code if released.
3. Inspect ERASE's CLARK benchmark and fact-editing annotation schema.
4. Search claim alignment, proposition tracking, semantic textual change, fact lineage, temporal knowledge graphs, source-version provenance, and answer-maintenance systems.
5. Compare AXIOM's actual implementation—not just its design documents—against every overlapping capability.
6. Record publication dates, versions, venues, artifacts, and exact feature evidence.
7. Update this audit before writing the final paper's novelty/contribution statements.

## Safe contribution framing pending further review

A cautious working formulation is:

> AXIOM V4 investigates qualifier-sensitive reconciliation of persistent answer claims across source and answer revisions, with explicit claim-lineage transitions and version-specific evidence-support records.

Do not claim “first,” “unique,” “0.001% novelty,” or comparative superiority without complete prior-art verification and independent experiments.
