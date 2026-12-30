"""HTTP API for the AnswerPatch V2 application."""
from __future__ import annotations
import os
import hmac
from pathlib import Path
from tempfile import TemporaryDirectory
from fastapi import Depends, FastAPI, File, Header, HTTPException, UploadFile
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel, Field
from .engine import AnswerPatch
from .ingestion import read_document
from .v2 import AnswerPatchV2
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from .auth import (
    AuthenticationError, AuthorizationError, authenticate, create_session,
    create_user, require_workspace_role, resolve_session, revoke_session,
)
from .database import make_engine, make_session_factory
from .models import Base, Document, DocumentVersion, EvidenceChunk, User, Workspace, WorkspaceMembership

DB_PATH = os.getenv("ANSWERPATCH_DB", "answerpatch.db")
app = FastAPI(title="AnswerPatch API", version="3.0.0")
v3_database_engine = make_engine()
v3_session_factory = make_session_factory(v3_database_engine)
bearer_scheme = HTTPBearer(auto_error=False)


def get_v3_session():
    """Yield one request-scoped V3 ORM session with commit/rollback semantics."""
    with v3_session_factory() as session:
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_v3_session),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(401, "Bearer authentication required", headers={"WWW-Authenticate": "Bearer"})
    user = resolve_session(db, credentials.credentials)
    if user is None:
        raise HTTPException(401, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"})
    return user


def _workspace_slug(db: Session, name: str) -> str:
    import re
    base = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")[:70] or "workspace"
    import secrets
    return f"{base}-{secrets.token_hex(4)}"


class BootstrapRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=12, max_length=1024)
    workspace_name: str = Field(min_length=1, max_length=200)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)


class WorkspaceCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class V3DocumentCreateRequest(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    content: str = Field(min_length=1, max_length=2_000_000)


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


@app.get("/v3/health")
def v3_health(db: Session = Depends(get_v3_session)):
    from sqlalchemy import text
    db.execute(text("SELECT 1"))
    return {"status": "ok", "service": "answerpatch-v3", "database": "reachable"}


@app.post("/v3/bootstrap", status_code=201)
def v3_bootstrap(
    request: BootstrapRequest,
    bootstrap_token: str | None = Header(default=None, alias="X-Bootstrap-Token"),
    db: Session = Depends(get_v3_session),
):
    """Create the first owner/workspace exactly once, guarded by an operator secret."""
    configured_token = os.getenv("ANSWERPATCH_BOOTSTRAP_TOKEN", "")
    if len(configured_token) < 32:
        raise HTTPException(503, "Initial bootstrap is disabled until a strong ANSWERPATCH_BOOTSTRAP_TOKEN is configured")
    if not bootstrap_token or not hmac.compare_digest(bootstrap_token, configured_token):
        raise HTTPException(403, "Invalid bootstrap token")
    if db.scalar(select(User.id).limit(1)) is not None:
        raise HTTPException(409, "Initial bootstrap is already complete")
    try:
        user = create_user(db, request.email, request.password)
        workspace = Workspace(name=request.workspace_name.strip(), slug=_workspace_slug(db, request.workspace_name))
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        token, _ = create_session(db, user)
        db.commit()
        return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "email": user.email},
                "workspace": {"id": workspace.id, "name": workspace.name, "role": "owner"}}
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Bootstrap could not be completed; an account may already exist") from exc
    except ValueError as exc:
        db.rollback()
        raise HTTPException(400, str(exc)) from exc


@app.post("/v3/auth/login")
def v3_login(request: LoginRequest, db: Session = Depends(get_v3_session)):
    try:
        user = authenticate(db, request.email, request.password)
        token, _ = create_session(db, user)
        db.commit()
        return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "email": user.email}}
    except AuthenticationError as exc:
        raise HTTPException(401, str(exc), headers={"WWW-Authenticate": "Bearer"}) from exc


@app.post("/v3/auth/logout")
def v3_logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_v3_session),
):
    if credentials is None or not revoke_session(db, credentials.credentials):
        raise HTTPException(401, "Session is no longer active")
    return {"status": "logged_out"}


@app.get("/v3/me")
def v3_me(user: User = Depends(get_current_user)):
    return {"id": user.id, "email": user.email, "active": user.is_active}


@app.get("/v3/workspaces")
def v3_list_workspaces(user: User = Depends(get_current_user), db: Session = Depends(get_v3_session)):
    rows = db.execute(
        select(Workspace, WorkspaceMembership.role)
        .join(WorkspaceMembership, WorkspaceMembership.workspace_id == Workspace.id)
        .where(WorkspaceMembership.user_id == user.id)
        .order_by(Workspace.id)
    ).all()
    return [{"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": role}
            for workspace, role in rows]


@app.post("/v3/workspaces", status_code=201)
def v3_create_workspace(
    request: WorkspaceCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_v3_session),
):
    workspace = Workspace(name=request.name.strip(), slug=_workspace_slug(db, request.name))
    db.add(workspace)
    db.flush()
    db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
    db.commit()
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": "owner"}


@app.get("/v3/workspaces/{workspace_id}")
def v3_get_workspace(
    workspace_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_v3_session),
):
    try:
        membership = require_workspace_role(db, user, workspace_id, "viewer")
    except AuthorizationError as exc:
        raise HTTPException(404, "Workspace not found") from exc
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        raise HTTPException(404, "Workspace not found")
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": membership.role}

def _require_workspace(db: Session, user: User, workspace_id: int, minimum_role: str = "viewer"):
    try:
        membership = require_workspace_role(db, user, workspace_id, minimum_role)
    except AuthorizationError as exc:
        raise HTTPException(404, "Workspace not found") from exc
    workspace = db.get(Workspace, workspace_id)
    if workspace is None:
        raise HTTPException(404, "Workspace not found")
    return workspace, membership


def _document_chunks(content: str, chunk_size: int = 1200, overlap: int = 150) -> list[str]:
    normalized = " ".join(content.split())
    if not normalized:
        raise HTTPException(422, "Document content must contain non-whitespace text")
    chunks = []
    start = 0
    while start < len(normalized):
        end = min(start + chunk_size, len(normalized))
        if end < len(normalized):
            boundary = normalized.rfind(" ", start + chunk_size // 2, end)
            if boundary > start:
                end = boundary
        chunks.append(normalized[start:end])
        if end >= len(normalized):
            break
        start = max(end - overlap, start + 1)
    return chunks


@app.post("/v3/workspaces/{workspace_id}/documents", status_code=201)
def v3_create_document(workspace_id: int, request: V3DocumentCreateRequest, user: User = Depends(get_current_user), db: Session = Depends(get_v3_session)):
    _require_workspace(db, user, workspace_id, "member")
    name, content = request.name.strip(), request.content.strip()
    if not name or not content:
        raise HTTPException(422, "Document name and content must not be blank")
    import hashlib
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    document = db.scalar(select(Document).where(Document.workspace_id == workspace_id, Document.name == name))
    if document is None:
        document = Document(workspace_id=workspace_id, name=name)
        db.add(document)
        db.flush()
    latest = db.scalar(select(func.max(DocumentVersion.version_number)).where(DocumentVersion.document_id == document.id)) or 0
    version = DocumentVersion(document_id=document.id, version_number=latest + 1, content_hash=digest, content=content)
    db.add(version)
    db.flush()
    chunks = _document_chunks(content)
    for index, chunk in enumerate(chunks):
        db.add(EvidenceChunk(document_version_id=version.id, chunk_index=index, content=chunk, content_hash=hashlib.sha256(chunk.encode("utf-8")).hexdigest()))
    db.flush()
    return {"document_id": document.id, "workspace_id": workspace_id, "name": document.name, "version_id": version.id, "version_number": version.version_number, "content_hash": digest, "chunk_count": len(chunks)}


@app.get("/v3/workspaces/{workspace_id}/documents")
def v3_list_documents(workspace_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_v3_session)):
    _require_workspace(db, user, workspace_id, "viewer")
    documents = db.scalars(select(Document).where(Document.workspace_id == workspace_id).order_by(Document.id)).all()
    result = []
    for document in documents:
        latest = db.scalar(select(func.max(DocumentVersion.version_number)).where(DocumentVersion.document_id == document.id)) or 0
        result.append({"id": document.id, "name": document.name, "latest_version": latest})
    return result


@app.get("/v3/workspaces/{workspace_id}/documents/{document_id}/versions")
def v3_document_versions(workspace_id: int, document_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_v3_session)):
    _require_workspace(db, user, workspace_id, "viewer")
    document = db.scalar(select(Document).where(Document.id == document_id, Document.workspace_id == workspace_id))
    if document is None:
        raise HTTPException(404, "Document not found")
    versions = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == document_id).order_by(DocumentVersion.version_number)).all()
    return [{"id": v.id, "version_number": v.version_number, "content_hash": v.content_hash, "created_at": v.created_at} for v in versions]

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
