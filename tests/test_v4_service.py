from sqlalchemy import select
from sqlalchemy.orm import Session

from axiom.database import make_engine, make_session_factory
from axiom.models import (
    Answer,
    AnswerVersion,
    Base,
    Document,
    DocumentVersion,
    EvidenceChunk,
    V4ClaimLineage,
    V4ClaimVersion,
    V4ClaimOccurrence,
    V4ClaimTransition,
    V4TransitionSource,
    V4TransitionTarget,
    V4ReconciliationRun,
)
from axiom.v4_service import AXIOMV4


def _service(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'service.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    return engine, factory, AXIOMV4(factory)


def _answer(factory, first_text, second_text):
    with factory() as session:
        with session.begin():
            answer = Answer(question="What changed?")
            session.add(answer)
            session.flush()
            first = AnswerVersion(answer_id=answer.id, version_number=1, answer_text=first_text)
            second = AnswerVersion(answer_id=answer.id, version_number=2, answer_text=second_text)
            session.add_all([first, second])
            session.flush()
            answer_id, first_id, second_id = answer.id, first.id, second.id
    return answer_id, first_id, second_id


def test_persistent_reconciliation_keeps_lineage_and_records_new_proposition_version(tmp_path):
    engine, factory, service = _service(tmp_path)
    answer_id, first_id, second_id = _answer(
        factory,
        "The service supports 12 users.",
        "The service supports 20 users.",
    )

    result = service.reconcile_answer_versions(answer_id, second_id, first_id)
    assert result["idempotent_replay"] is False
    assert result["result"]["transitions"][0]["relation"] == "FACTUAL_MODIFICATION"

    with factory() as session:
        lineages = list(session.scalars(select(V4ClaimLineage)))
        versions = list(session.scalars(select(V4ClaimVersion).order_by(V4ClaimVersion.version_number)))
        occurrences = list(session.scalars(select(V4ClaimOccurrence).order_by(V4ClaimOccurrence.answer_version_id)))
        transitions = list(session.scalars(select(V4ClaimTransition)))
        sources = list(session.scalars(select(V4TransitionSource)))
        targets = list(session.scalars(select(V4TransitionTarget)))
        runs = list(session.scalars(select(V4ReconciliationRun)))
        assert len(lineages) == 1
        assert len(versions) == 2
        assert versions[0].lineage_id == versions[1].lineage_id
        assert len(occurrences) == 2
        assert occurrences[1].surface_text == "The service supports 20 users."
        assert len(transitions) == len(sources) == len(targets) == len(runs) == 1

    replay = service.reconcile_answer_versions(answer_id, second_id, first_id)
    assert replay["idempotent_replay"] is True
    assert replay["run_id"] == result["run_id"]
    engine.dispose()


def test_paraphrase_reuses_proposition_version_but_preserves_occurrence_text(tmp_path):
    engine, factory, service = _service(tmp_path)
    answer_id, first_id, second_id = _answer(
        factory,
        "The service supports 12 users.",
        "12 users are supported by the service.",
    )
    result = service.reconcile_answer_versions(answer_id, second_id, first_id)
    assert result["result"]["transitions"][0]["relation"] == "PARAPHRASE"

    with factory() as session:
        versions = list(session.scalars(select(V4ClaimVersion)))
        occurrences = list(session.scalars(
            select(V4ClaimOccurrence).order_by(V4ClaimOccurrence.answer_version_id)
        ))
        assert len(versions) == 1
        assert len(occurrences) == 2
        assert occurrences[0].claim_version_id == occurrences[1].claim_version_id
        assert occurrences[1].surface_text == "12 users are supported by the service."
    engine.dispose()


def test_split_creates_child_lineages_and_multi_endpoint_transition(tmp_path):
    engine, factory, service = _service(tmp_path)
    answer_id, first_id, second_id = _answer(
        factory,
        "The portal is available in Chennai and Bengaluru.",
        "The portal is available in Chennai. The portal is available in Bengaluru.",
    )
    result = service.reconcile_answer_versions(answer_id, second_id, first_id)
    assert any(item["relation"] == "SPLIT" for item in result["result"]["transitions"])

    with factory() as session:
        transition = session.scalar(select(V4ClaimTransition).where(V4ClaimTransition.relation == "SPLIT"))
        source_ids = list(session.scalars(
            select(V4TransitionSource.claim_version_id).where(V4TransitionSource.transition_id == transition.id)
        ))
        target_ids = list(session.scalars(
            select(V4TransitionTarget.claim_version_id).where(V4TransitionTarget.transition_id == transition.id)
        ))
        assert len(source_ids) == 1
        assert len(target_ids) == 2
        assert len(list(session.scalars(select(V4ClaimLineage)))) == 3
    engine.dispose()


def test_evidence_groups_preserve_alternative_and_joint_support_semantics(tmp_path):
    engine, factory, service = _service(tmp_path)
    answer_id, first_id, second_id = _answer(
        factory,
        "The service supports 12 users.",
        "The service supports 12 users.",
    )
    result = service.reconcile_answer_versions(answer_id, second_id, first_id)
    occurrence_id = result["persisted_transitions"][0]["target_claim_version_ids"][0]

    with factory() as session:
        occurrence = session.scalar(select(V4ClaimOccurrence).where(
            V4ClaimOccurrence.answer_version_id == second_id
        ))
        occurrence_id = occurrence.id
        document = Document(name="policy", workspace_id=None)
        session.add(document)
        session.flush()
        version = DocumentVersion(
            document_id=document.id, version_number=1,
            content_hash="a" * 64, content="The service supports 12 users.",
        )
        session.add(version)
        session.flush()
        first = EvidenceChunk(
            document_version_id=version.id, chunk_index=0,
            content="Supports 12 users.", content_hash="b" * 64,
        )
        second = EvidenceChunk(
            document_version_id=version.id, chunk_index=1,
            content="The 12-user limit is confirmed.", content_hash="c" * 64,
        )
        session.add_all([first, second])
        session.flush()
        first_evidence_id, second_evidence_id = first.id, second.id

    alternative = service.add_evidence_group(
        occurrence_id, "ALTERNATIVE",
        [{"evidence_chunk_id": first_evidence_id}, {"evidence_chunk_id": second_evidence_id}],
    )
    joint = service.add_evidence_group(
        occurrence_id, "JOINT",
        [{"evidence_chunk_id": first_evidence_id}, {"evidence_chunk_id": second_evidence_id}],
    )
    service.record_evidence_validation(alternative, first_evidence_id, "SUPPORTED", "test-oracle")
    assert service.evaluate_evidence_group(alternative)["support_state"] == "SUPPORTED"
    service.record_evidence_validation(joint, first_evidence_id, "SUPPORTED", "test-oracle")
    assert service.evaluate_evidence_group(joint)["support_state"] == "UNVALIDATED"
    service.record_evidence_validation(joint, second_evidence_id, "SUPPORTED", "test-oracle")
    assert service.evaluate_evidence_group(joint)["support_state"] == "SUPPORTED"
    engine.dispose()
