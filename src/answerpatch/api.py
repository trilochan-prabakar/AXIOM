"""HTTP API for the AnswerPatch V2 application."""
from __future__ import annotations
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import FastAPI, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from .engine import AnswerPatch
from .ingestion import read_document
from .v2 import AnswerPatchV2

DB_PATH = os.getenv("ANSWERPATCH_DB", "answerpatch.db")
app = FastAPI(title="AnswerPatch API", version="2.0.0")
engine = AnswerPatch(DB_PATH)
v2_engine = AnswerPatchV2(DB_PATH)

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=4000)
    source: str = Field(min_length=1, max_length=200)
    limit: int = Field(default=5, ge=1, le=20)

class SourceRevisionRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=2_000_000)


class RepairRequest(BaseModel):
    claim_ordinal: int = Field(ge=0)
    replacement_text: str = Field(min_length=1, max_length=4000)
    source: str = Field(min_length=1, max_length=200)

class EvidenceMemberRequest(BaseModel):
    evidence_chunk_id: int = Field(gt=0)
    relationship: str = "SUPPORTS"

class EvidenceGroupRequest(BaseModel):
    claim_ordinal: int = Field(ge=0)
    group_type: str
    members: list[EvidenceMemberRequest] = Field(min_length=1, max_length=50)

class V2RepairCommitRequest(BaseModel):
    claim_ordinal: int = Field(ge=0)
    evidence_chunk_id: int = Field(gt=0)


@app.get("/health")
def health():
    return {"status": "ok", "service": "answerpatch"}

@app.get("/sources")
def sources():
    return engine.list_sources()

@app.post("/sources")
async def upload_source(file: UploadFile = File(...), name: str | None = None):
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in {".txt", ".md", ".pdf", ".docx"}:
        raise HTTPException(415, "Supported formats: TXT, Markdown, PDF and DOCX")
    data = await file.read(25 * 1024 * 1024 + 1)
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "File exceeds the 25 MiB limit")
    try:
        with TemporaryDirectory() as temp_dir:
            temp_path = Path(temp_dir) / ("upload" + suffix)
            temp_path.write_bytes(data)
            content = read_document(temp_path)
        source_name = (name or Path(file.filename or "document").stem).strip()
        version_id = engine.add_source(source_name, content)
        return {"source": source_name, "version_id": version_id}
    except (ValueError, OSError) as exc:
        raise HTTPException(400, str(exc)) from exc

@app.get("/sources/{source_name}/versions")
def source_versions(source_name: str):
    try:
        return engine.source_versions(source_name)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.post("/ask")
def ask(request: AskRequest):
    try:
        return engine.answer_question(request.question, request.source, request.limit)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc

@app.post("/sources/revise")
def revise(request: SourceRevisionRequest):
    try:
        return engine.revise_source(request.name, request.content)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc

@app.post("/answers/{answer_id}/maintain")
def maintain(answer_id: int):
    try:
        return engine.maintain(answer_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc

@app.post("/answers/{answer_id}/repair")
def approve_repair(answer_id: int, request: RepairRequest):
    try:
        return engine.approve_repair(
            answer_id, request.claim_ordinal, request.replacement_text, request.source
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@app.get("/answers/{answer_id}")
def answer(answer_id: int):
    try:
        return engine.show_answer(answer_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc

@app.get("/answers/{answer_id}/versions")
def answer_versions(answer_id: int):
    try:
        return engine.answer_versions(answer_id)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc


@app.get("/answers/{answer_id}/events")
def events(answer_id: int):
    return engine.events(answer_id)

@app.post("/v2/answers/{answer_id}/claims")
def v2_register_claims(answer_id: int):
    try:
        return v2_engine.register_answer_claims(answer_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.post("/v2/answers/{answer_id}/evidence-groups")
def v2_add_evidence_group(answer_id: int, request: EvidenceGroupRequest):
    try:
        return {"group_id": v2_engine.add_evidence_group(
            answer_id, request.claim_ordinal, request.group_type,
            [member.model_dump() for member in request.members])}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.post("/v2/answers/{answer_id}/claims/{claim_ordinal}/validate")
def v2_validate_claim(answer_id: int, claim_ordinal: int, use_nli: bool = True):
    try:
        return v2_engine.validate_claim(answer_id, claim_ordinal, use_nli)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.post("/v2/answers/{answer_id}/revalidate")
def v2_revalidate_answer(answer_id: int):
    try:
        return v2_engine.revalidate_answer(answer_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.post("/v2/answers/{answer_id}/claims/{claim_ordinal}/repair-proposals")
def v2_repair_proposals(answer_id: int, claim_ordinal: int, limit: int = 5, use_nli: bool = True):
    try:
        return v2_engine.propose_repairs(answer_id, claim_ordinal, limit, use_nli)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc

@app.get("/v2/audit/verify")
def v2_audit_verify():
    return v2_engine.verify_audit()

@app.get("/v2/audit/events")
def v2_audit_events(answer_id: int | None = None):
    return v2_engine.audit_events(answer_id)

@app.post("/v2/answers/{answer_id}/repair")
def v2_commit_repair(answer_id: int, request: V2RepairCommitRequest):
    try:
        return v2_engine.commit_repair(answer_id, request.claim_ordinal, request.evidence_chunk_id)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
