"""Persistent V4 claim-lineage and evidence-ledger services."""
from __future__ import annotations

import hashlib
import json
import uuid
from difflib import SequenceMatcher
from dataclasses import asdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from .claims import extract_atomic_claims
from .models import (
    Answer,
    AnswerVersion,
    Document,
    DocumentVersion,
    EvidenceChunk,
    V4ClaimLineage,
    V4ClaimVersion,
    V4ClaimOccurrence,
    V4ReconciliationRun,
    V4ClaimTransition,
    V4TransitionSource,
    V4TransitionTarget,
    V4EvidenceGroup,
    V4EvidenceGroupMember,
    V4EvidenceValidation,
    V4EvidenceTransition,
)
from .text import normalize, tokens
from .v4 import _maximum_weight_matching, reconcile_claims, represent_claim

_CONTINUITY_RELATIONS = {
    "UNCHANGED",
    "PARAPHRASE",
    "REFINEMENT",
    "QUALIFICATION",
    "FACTUAL_MODIFICATION",
    "POLARITY_OR_MODALITY_CHANGE",
    "CONTRADICTION",
    "SUPERSESSION",
}
_EVIDENCE_RELATIONSHIPS = {"SUPPORTS", "CONTRADICTS", "CONTEXTUALIZES"}
_EVIDENCE_STATUSES = {"SUPPORTED", "UNSUPPORTED", "INCONCLUSIVE", "STALE", "CONTRADICTED"}


def _content_hash(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


class AXIOMV4:
    """Append-only SQLAlchemy-backed claim lineage and evidence ledger."""

    def __init__(self, session_factory: sessionmaker[Session]):
        self.session_factory = session_factory

    @staticmethod
    def _new_lineage(session: Session, answer: Answer) -> V4ClaimLineage:
        lineage = V4ClaimLineage(
            answer_id=answer.id,
            workspace_id=answer.workspace_id,
            lineage_key=str(uuid.uuid4()),
        )
        session.add(lineage)
        session.flush()
        return lineage

    @classmethod
    def _new_claim_version(
        cls,
        session: Session,
        answer: Answer,
        answer_version: AnswerVersion,
        claim_text: str,
        ordinal: int,
        start_offset: int,
        end_offset: int,
        lineage: V4ClaimLineage | None = None,
    ) -> tuple[V4ClaimVersion, V4ClaimOccurrence]:
        lineage = lineage or cls._new_lineage(session, answer)
        previous_number = session.scalar(
            select(func.max(V4ClaimVersion.version_number)).where(
                V4ClaimVersion.lineage_id == lineage.id
            )
        ) or 0
        proposition = asdict(represent_claim(claim_text))
        version = V4ClaimVersion(
            lineage_id=lineage.id,
            version_number=previous_number + 1,
            claim_text=claim_text,
            content_hash=_content_hash(normalize(claim_text)),
            proposition=proposition,
        )
        session.add(version)
        session.flush()
        occurrence = V4ClaimOccurrence(
            claim_version_id=version.id,
            answer_version_id=answer_version.id,
            ordinal=ordinal,
            surface_text=claim_text,
            start_offset=start_offset if start_offset >= 0 else None,
            end_offset=end_offset if end_offset >= 0 else None,
        )
        session.add(occurrence)
        session.flush()
        return version, occurrence

    @classmethod
    def _ensure_previous_occurrences(
        cls,
        session: Session,
        answer: Answer,
        answer_version: AnswerVersion,
        claims: list,
    ) -> list[V4ClaimOccurrence]:
        existing = list(session.scalars(
            select(V4ClaimOccurrence)
            .where(V4ClaimOccurrence.answer_version_id == answer_version.id)
            .order_by(V4ClaimOccurrence.ordinal)
        ))
        if existing:
            if len(existing) != len(claims):
                raise ValueError("stored V4 occurrences do not match extracted prior claims")
            for occurrence, claim in zip(existing, claims):
                version = session.get(V4ClaimVersion, occurrence.claim_version_id)
                stored_text = occurrence.surface_text or (version.claim_text if version else "")
                if version is None or stored_text != claim.text:
                    raise ValueError("stored V4 occurrence text differs from prior answer version")
            return existing
        occurrences = []
        for claim in claims:
            _, occurrence = cls._new_claim_version(
                session, answer, answer_version, claim.text, claim.ordinal,
                claim.start_offset, claim.end_offset,
            )
            occurrences.append(occurrence)
        return occurrences

    def reconcile_answer_versions(
        self,
        answer_id: int,
        current_answer_version_id: int,
        previous_answer_version_id: int | None = None,
        *,
        threshold: float = 0.48,
        ambiguity_margin: float = 0.04,
    ) -> dict:
        """Reconcile two immutable answer versions and persist all lineage edges.

        One-to-one continuity preserves a lineage ID. Split, merge, new and
        inconclusive targets receive new lineage IDs; the transition graph
        records their multi-endpoint relationship without forcing identity.
        """
        with self.session_factory() as session:
            with session.begin():
                answer = session.get(Answer, answer_id)
                if answer is None:
                    raise ValueError(f"unknown answer id: {answer_id}")
                current_version = session.get(AnswerVersion, current_answer_version_id)
                if current_version is None or current_version.answer_id != answer_id:
                    raise ValueError("current answer version does not belong to answer")
                previous_version = None
                if previous_answer_version_id is not None:
                    previous_version = session.get(AnswerVersion, previous_answer_version_id)
                    if previous_version is None or previous_version.answer_id != answer_id:
                        raise ValueError("previous answer version does not belong to answer")
                    if previous_version.version_number >= current_version.version_number:
                        raise ValueError("previous answer version must precede current version")

                previous_claims = extract_atomic_claims(previous_version.answer_text) if previous_version else []
                current_claims = extract_atomic_claims(current_version.answer_text)
                payload = {
                    "answer_id": answer_id,
                    "previous_answer_version_id": previous_answer_version_id,
                    "current_answer_version_id": current_answer_version_id,
                    "previous": [item.text for item in previous_claims],
                    "current": [item.text for item in current_claims],
                    "threshold": threshold,
                    "ambiguity_margin": ambiguity_margin,
                }
                input_hash = _content_hash(json.dumps(payload, sort_keys=True, separators=(",", ":")))
                existing_run = session.scalar(
                    select(V4ReconciliationRun).where(
                        V4ReconciliationRun.answer_id == answer_id,
                        V4ReconciliationRun.previous_answer_version_id == previous_answer_version_id,
                        V4ReconciliationRun.current_answer_version_id == current_answer_version_id,
                        V4ReconciliationRun.algorithm_version == "axiom-v4-qualifier-sensitive-heuristic-0.2",
                        V4ReconciliationRun.input_hash == input_hash,
                    )
                )
                if existing_run is not None:
                    return {
                        "run_id": existing_run.id,
                        "input_hash": existing_run.input_hash,
                        "idempotent_replay": True,
                        "result": existing_run.result,
                    }

                prior_occurrences = []
                if previous_version is not None:
                    prior_occurrences = self._ensure_previous_occurrences(
                        session, answer, previous_version, previous_claims
                    )
                current_existing = session.scalar(
                    select(V4ClaimOccurrence.id).where(
                        V4ClaimOccurrence.answer_version_id == current_answer_version_id
                    ).limit(1)
                )
                if current_existing is not None:
                    raise ValueError("current answer version already has V4 claim occurrences")

                result = reconcile_claims(
                    [item.text for item in previous_claims],
                    [item.text for item in current_claims],
                    threshold=threshold,
                    ambiguity_margin=ambiguity_margin,
                )
                run = V4ReconciliationRun(
                    answer_id=answer_id,
                    workspace_id=answer.workspace_id,
                    previous_answer_version_id=previous_answer_version_id,
                    current_answer_version_id=current_answer_version_id,
                    algorithm_version=result["algorithm"],
                    input_hash=input_hash,
                    configuration={"threshold": threshold, "ambiguity_margin": ambiguity_margin},
                    result=result,
                )
                session.add(run)
                session.flush()

                prior_versions = [
                    session.get(V4ClaimVersion, occurrence.claim_version_id)
                    for occurrence in prior_occurrences
                ]
                target_versions: dict[int, V4ClaimVersion] = {}
                transitions_persisted = []
                for item in result["transitions"]:
                    source_indices = list(item["source_indices"])
                    target_indices = list(item["target_indices"])
                    relation = item["relation"]
                    source_versions = [
                        prior_versions[index] for index in source_indices
                        if index < len(prior_versions) and prior_versions[index] is not None
                    ]
                    for target_index in target_indices:
                        if target_index in target_versions:
                            continue
                        one_to_one = (
                            len(source_versions) == 1
                            and len(target_indices) == 1
                            and len(source_indices) == 1
                        )
                        continuity = relation in _CONTINUITY_RELATIONS and one_to_one
                        claim = current_claims[target_index]
                        if relation in {"UNCHANGED", "PARAPHRASE"} and one_to_one:
                            # Same proposition version, new answer occurrence wording.
                            version = source_versions[0]
                            session.add(V4ClaimOccurrence(
                                claim_version_id=version.id,
                                answer_version_id=current_version.id,
                                ordinal=claim.ordinal,
                                surface_text=claim.text,
                                start_offset=claim.start_offset if claim.start_offset >= 0 else None,
                                end_offset=claim.end_offset if claim.end_offset >= 0 else None,
                            ))
                            session.flush()
                        else:
                            lineage = (
                                session.get(V4ClaimLineage, source_versions[0].lineage_id)
                                if continuity else None
                            )
                            version, _ = self._new_claim_version(
                                session, answer, current_version, claim.text, claim.ordinal,
                                claim.start_offset, claim.end_offset, lineage,
                            )
                        target_versions[target_index] = version

                    transition = V4ClaimTransition(
                        run_id=run.id,
                        relation=relation,
                        score=float(item["score"]),
                        score_kind=item["score_kind"],
                        rationale=list(item["rationale"]),
                        qualifier_delta=list(item.get("qualifier_delta", [])),
                    )
                    session.add(transition)
                    session.flush()
                    for ordinal, source_version in enumerate(source_versions):
                        session.add(V4TransitionSource(
                            transition_id=transition.id,
                            claim_version_id=source_version.id,
                            ordinal=ordinal,
                        ))
                    for ordinal, target_index in enumerate(target_indices):
                        target_version = target_versions.get(target_index)
                        if target_version is not None:
                            session.add(V4TransitionTarget(
                                transition_id=transition.id,
                                claim_version_id=target_version.id,
                                ordinal=ordinal,
                            ))
                    transitions_persisted.append({
                        "transition_id": transition.id,
                        "relation": relation,
                        "source_claim_version_ids": [item.id for item in source_versions],
                        "target_claim_version_ids": [
                            target_versions[index].id for index in target_indices
                            if index in target_versions
                        ],
                    })

                # Guard against an implementation defect that leaves a current
                # claim occurrence without a persisted lineage.
                for claim in current_claims:
                    if claim.ordinal not in target_versions:
                        version, _ = self._new_claim_version(
                            session, answer, current_version, claim.text, claim.ordinal,
                            claim.start_offset, claim.end_offset,
                        )
                        target_versions[claim.ordinal] = version

                session.flush()
                return {
                    "run_id": run.id,
                    "input_hash": input_hash,
                    "idempotent_replay": False,
                    "result": result,
                    "persisted_transitions": transitions_persisted,
                    "current_claim_version_ids": {
                        str(index): version.id for index, version in sorted(target_versions.items())
                    },
                }

    def reconcile_source_evidence(
        self,
        run_id: int,
        previous_document_version_id: int,
        current_document_version_id: int,
        *,
        similarity_threshold: float = 0.30,
    ) -> dict:
        """Reconcile evidence passages across source versions and stale old support.

        Exact passage hashes preserve their evidence identity. Matched but
        changed passages are recorded as MODIFIED or REPLACED; withdrawn
        passages invalidate their prior validation records. New passages are
        recorded but are never automatically assumed to support a claim.
        """
        if not 0.0 <= similarity_threshold <= 1.0:
            raise ValueError("similarity_threshold must be between 0 and 1")
        with self.session_factory() as session:
            with session.begin():
                run = session.get(V4ReconciliationRun, run_id)
                if run is None:
                    raise ValueError("unknown V4 reconciliation run")
                previous_version = session.get(DocumentVersion, previous_document_version_id)
                current_version = session.get(DocumentVersion, current_document_version_id)
                if previous_version is None or current_version is None:
                    raise ValueError("source document version not found")
                if previous_version.document_id != current_version.document_id:
                    raise ValueError("source versions must belong to the same document")
                if previous_version.version_number >= current_version.version_number:
                    raise ValueError("previous source version must precede current source version")

                existing = list(session.scalars(
                    select(V4EvidenceTransition).where(
                        V4EvidenceTransition.run_id == run_id,
                        V4EvidenceTransition.previous_document_version_id == previous_document_version_id,
                        V4EvidenceTransition.current_document_version_id == current_document_version_id,
                    )
                ))
                if existing:
                    return {
                        "run_id": run_id,
                        "idempotent_replay": True,
                        "transitions": [
                            {"id": item.id, "from": item.from_evidence_chunk_id,
                             "to": item.to_evidence_chunk_id, "relation": item.relation,
                             "score": item.score}
                            for item in existing
                        ],
                    }

                previous_chunks = list(session.scalars(
                    select(EvidenceChunk)
                    .where(EvidenceChunk.document_version_id == previous_document_version_id)
                    .order_by(EvidenceChunk.chunk_index)
                ))
                current_chunks = list(session.scalars(
                    select(EvidenceChunk)
                    .where(EvidenceChunk.document_version_id == current_document_version_id)
                    .order_by(EvidenceChunk.chunk_index)
                ))
                used_previous: set[int] = set()
                used_current: set[int] = set()
                transitions: list[dict] = []

                current_by_hash: dict[str, list[int]] = {}
                for index, chunk in enumerate(current_chunks):
                    current_by_hash.setdefault(chunk.content_hash, []).append(index)
                for old_index, old in enumerate(previous_chunks):
                    matches = current_by_hash.get(old.content_hash, [])
                    new_index = next((index for index in matches if index not in used_current), None)
                    if new_index is not None:
                        used_previous.add(old_index)
                        used_current.add(new_index)
                        transitions.append({
                            "from": old.id, "to": current_chunks[new_index].id,
                            "relation": "UNCHANGED", "score": 1.0,
                            "rationale": "exact evidence content hash match",
                        })

                old_remaining = [i for i in range(len(previous_chunks)) if i not in used_previous]
                new_remaining = [i for i in range(len(current_chunks)) if i not in used_current]
                score_matrix = []
                for old_index in old_remaining:
                    row = []
                    old_tokens = tokens(previous_chunks[old_index].content)
                    for new_index in new_remaining:
                        new_tokens = tokens(current_chunks[new_index].content)
                        union = old_tokens | new_tokens
                        lexical = len(old_tokens & new_tokens) / len(union) if union else 0.0
                        sequence = SequenceMatcher(
                            None,
                            normalize(previous_chunks[old_index].content),
                            normalize(current_chunks[new_index].content),
                        ).ratio()
                        row.append(round(0.65 * lexical + 0.35 * sequence, 6))
                    score_matrix.append(row)
                assignments = _maximum_weight_matching(score_matrix, similarity_threshold)
                for local_old, local_new in assignments:
                    old_index, new_index = old_remaining[local_old], new_remaining[local_new]
                    score = score_matrix[local_old][local_new]
                    relation = "MODIFIED" if score >= 0.65 else "REPLACED"
                    used_previous.add(old_index)
                    used_current.add(new_index)
                    transitions.append({
                        "from": previous_chunks[old_index].id,
                        "to": current_chunks[new_index].id,
                        "relation": relation,
                        "score": score,
                        "rationale": "best one-to-one passage correspondence above threshold",
                    })

                for old_index, old in enumerate(previous_chunks):
                    if old_index not in used_previous:
                        transitions.append({
                            "from": old.id, "to": None, "relation": "WITHDRAWN",
                            "score": 1.0, "rationale": "no current passage successor",
                        })
                for new_index, new in enumerate(current_chunks):
                    if new_index not in used_current:
                        transitions.append({
                            "from": None, "to": new.id, "relation": "ADDED",
                            "score": 1.0, "rationale": "no prior passage predecessor",
                        })

                if not transitions:
                    transitions.append({
                        "from": None, "to": None, "relation": "NO_PASSAGES",
                        "score": 1.0, "rationale": "neither source version contains evidence passages",
                    })
                persisted = []
                for item in transitions:
                    record = V4EvidenceTransition(
                        run_id=run_id,
                        previous_document_version_id=previous_document_version_id,
                        current_document_version_id=current_document_version_id,
                        from_evidence_chunk_id=item["from"],
                        to_evidence_chunk_id=item["to"],
                        relation=item["relation"],
                        score=float(item["score"]),
                        rationale={"description": item["rationale"]},
                    )
                    session.add(record)
                    session.flush()
                    item["id"] = record.id
                    persisted.append(item)
                    if item["relation"] in {"MODIFIED", "REPLACED", "WITHDRAWN"}:
                        affected_members = list(session.scalars(
                            select(V4EvidenceGroupMember).where(
                                V4EvidenceGroupMember.evidence_chunk_id == item["from"]
                            )
                        ))
                        for member in affected_members:
                            session.add(V4EvidenceValidation(
                                group_id=member.group_id,
                                evidence_chunk_id=member.evidence_chunk_id,
                                status="STALE",
                                method="source-version-reconciliation",
                                details={
                                    "run_id": run_id,
                                    "transition_id": record.id,
                                    "source_relation": item["relation"],
                                    "current_document_version_id": current_document_version_id,
                                },
                            ))
                session.flush()
                return {
                    "run_id": run_id,
                    "idempotent_replay": False,
                    "transitions": persisted,
                }

    def add_evidence_group(
        self,
        claim_occurrence_id: int,
        group_type: str,
        members: list[dict[str, Any]],
    ) -> int:
        if group_type not in {"ALTERNATIVE", "JOINT"}:
            raise ValueError("group_type must be ALTERNATIVE or JOINT")
        if not members:
            raise ValueError("at least one evidence member is required")
        evidence_ids = [int(item["evidence_chunk_id"]) for item in members]
        if len(set(evidence_ids)) != len(evidence_ids):
            raise ValueError("duplicate evidence chunk in group")
        for item in members:
            if item.get("relationship", "SUPPORTS") not in _EVIDENCE_RELATIONSHIPS:
                raise ValueError("invalid evidence relationship")

        with self.session_factory() as session:
            with session.begin():
                occurrence = session.get(V4ClaimOccurrence, claim_occurrence_id)
                if occurrence is None:
                    raise ValueError("unknown V4 claim occurrence")
                lineage = session.scalar(
                    select(V4ClaimLineage)
                    .join(V4ClaimVersion, V4ClaimVersion.lineage_id == V4ClaimLineage.id)
                    .where(V4ClaimVersion.id == occurrence.claim_version_id)
                )
                if lineage is None:
                    raise ValueError("claim lineage not found")
                for evidence_id in evidence_ids:
                    evidence = session.get(EvidenceChunk, evidence_id)
                    if evidence is None:
                        raise ValueError(f"unknown evidence chunk id: {evidence_id}")
                    document_version = session.get(DocumentVersion, evidence.document_version_id)
                    document = session.get(Document, document_version.document_id) if document_version else None
                    if document is None or document.workspace_id != lineage.workspace_id:
                        raise ValueError("evidence and claim must belong to the same workspace")
                group = V4EvidenceGroup(claim_occurrence_id=claim_occurrence_id, group_type=group_type)
                session.add(group)
                session.flush()
                for item in members:
                    session.add(V4EvidenceGroupMember(
                        group_id=group.id,
                        evidence_chunk_id=int(item["evidence_chunk_id"]),
                        relationship=item.get("relationship", "SUPPORTS"),
                    ))
                session.flush()
                return group.id

    def record_evidence_validation(
        self,
        group_id: int,
        evidence_chunk_id: int,
        status: str,
        method: str,
        details: dict | None = None,
    ) -> int:
        if status not in _EVIDENCE_STATUSES:
            raise ValueError("invalid evidence validation status")
        if not method.strip():
            raise ValueError("validation method must not be empty")
        with self.session_factory() as session:
            with session.begin():
                member = session.scalar(
                    select(V4EvidenceGroupMember).where(
                        V4EvidenceGroupMember.group_id == group_id,
                        V4EvidenceGroupMember.evidence_chunk_id == evidence_chunk_id,
                    )
                )
                if member is None:
                    raise ValueError("evidence chunk is not a member of the selected group")
                validation = V4EvidenceValidation(
                    group_id=group_id,
                    evidence_chunk_id=evidence_chunk_id,
                    status=status,
                    method=method,
                    details=details or {},
                )
                session.add(validation)
                session.flush()
                return validation.id

    def evaluate_evidence_group(self, group_id: int) -> dict:
        with self.session_factory() as session:
            group = session.get(V4EvidenceGroup, group_id)
            if group is None:
                raise ValueError("unknown V4 evidence group")
            members = list(session.scalars(
                select(V4EvidenceGroupMember).where(V4EvidenceGroupMember.group_id == group_id)
            ))
            latest_statuses = []
            for member in members:
                latest = session.scalar(
                    select(V4EvidenceValidation)
                    .where(
                        V4EvidenceValidation.group_id == group_id,
                        V4EvidenceValidation.evidence_chunk_id == member.evidence_chunk_id,
                    )
                    .order_by(V4EvidenceValidation.created_at.desc(), V4EvidenceValidation.id.desc())
                    .limit(1)
                )
                latest_statuses.append({
                    "evidence_chunk_id": member.evidence_chunk_id,
                    "relationship": member.relationship,
                    "status": latest.status if latest else "UNVALIDATED",
                })
            supporting = [
                item for item in latest_statuses if item["relationship"] == "SUPPORTS"
            ]
            statuses = [item["status"] for item in supporting]
            if not supporting:
                state = "UNSUPPORTED"
            elif group.group_type == "ALTERNATIVE":
                if "SUPPORTED" in statuses:
                    state = "SUPPORTED"
                elif all(status == "UNVALIDATED" for status in statuses):
                    state = "UNVALIDATED"
                elif "INCONCLUSIVE" in statuses or "UNVALIDATED" in statuses:
                    state = "INCONCLUSIVE"
                elif "STALE" in statuses:
                    state = "STALE"
                elif "CONTRADICTED" in statuses:
                    state = "CONTRADICTED"
                else:
                    state = "UNSUPPORTED"
            else:
                if all(status == "SUPPORTED" for status in statuses):
                    state = "SUPPORTED"
                elif "UNVALIDATED" in statuses:
                    state = "UNVALIDATED"
                elif "CONTRADICTED" in statuses:
                    state = "CONTRADICTED"
                elif "STALE" in statuses:
                    state = "STALE"
                elif "INCONCLUSIVE" in statuses:
                    state = "INCONCLUSIVE"
                else:
                    state = "UNSUPPORTED"
            return {
                "group_id": group_id,
                "group_type": group.group_type,
                "support_state": state,
                "members": latest_statuses,
            }
