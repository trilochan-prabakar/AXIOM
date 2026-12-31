from io import BytesIO
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from answerpatch import api
from answerpatch.auth import create_session, create_user
from answerpatch.database import make_engine, make_session_factory
from answerpatch.models import Base, Workspace, WorkspaceMembership


def test_v3_upload_ingests_txt_and_docx_with_safe_filename_handling(tmp_path, monkeypatch):
    engine = make_engine(f"sqlite:///{tmp_path / 'v3-upload.db'}")
    Base.metadata.create_all(engine)
    factory = make_session_factory(engine)
    with factory() as db:
        user = create_user(db, "upload-owner@example.test", "upload-password-long-enough")
        token, _ = create_session(db, user)
        workspace = Workspace(name="Uploads", slug="uploads-v3")
        db.add(workspace)
        db.flush()
        db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="owner"))
        workspace_id = workspace.id
        db.commit()

    def override_session():
        with factory() as session:
            try:
                yield session
                session.commit()
            except BaseException:
                session.rollback()
                raise

    monkeypatch.setattr(api, "v3_session_factory", factory)
    monkeypatch.setenv("ANSWERPATCH_UPLOAD_DIR", str(tmp_path / "uploads"))
    api.app.dependency_overrides[api.get_v3_session] = override_session
    client = TestClient(api.app)
    headers = {"Authorization": "Bearer " + token}
    try:
        monkeypatch.setenv("ANSWERPATCH_UPLOAD_STORAGE_LIMIT_BYTES", "1")
        over_budget = client.post(
            f"/v3/workspaces/{workspace_id}/documents/upload",
            headers=headers,
            files={"file": ("over-budget.txt", b"Not staged.", "text/plain")},
        )
        assert over_budget.status_code == 507
        monkeypatch.setenv("ANSWERPATCH_UPLOAD_STORAGE_LIMIT_BYTES", str(1024 * 1024 * 1024))
        txt = client.post(
            f"/v3/workspaces/{workspace_id}/documents/upload",
            headers=headers,
            files={"file": ("../../policy.txt", b"Retention is 30 days.", "text/plain")},
        )
        assert txt.status_code == 202, txt.text
        assert txt.json()["status"] == "QUEUED"
        from answerpatch.worker import process_one, cleanup_terminal_ingest_files
        with factory() as db:
            outcome = process_one(db)
            db.commit()
            assert outcome["status"] == "completed"
            assert outcome["result"]["name"] == "policy"
            cleanup_terminal_ingest_files(db)
            db.commit()

        doc = DocxDocument()
        doc.add_paragraph("Backups run every night.")
        stream = BytesIO()
        doc.save(stream)
        docx = client.post(
            f"/v3/workspaces/{workspace_id}/documents/upload",
            headers=headers,
            files={"file": ("backup-policy.docx", stream.getvalue(), "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
        )
        assert docx.status_code == 202, docx.text
        with factory() as db:
            outcome = process_one(db)
            db.commit()
            assert outcome["status"] == "completed"
            assert outcome["result"]["name"] == "backup-policy"
            cleanup_terminal_ingest_files(db)
            db.commit()

        invalid_pdf = client.post(
            f"/v3/workspaces/{workspace_id}/documents/upload",
            headers=headers,
            files={"file": ("fake.pdf", b"not-a-pdf", "application/pdf")},
        )
        assert invalid_pdf.status_code == 415
        unsupported = client.post(
            f"/v3/workspaces/{workspace_id}/documents/upload",
            headers=headers,
            files={"file": ("payload.exe", b"binary", "application/octet-stream")},
        )
        assert unsupported.status_code == 415
    finally:
        api.app.dependency_overrides.pop(api.get_v3_session, None)
        engine.dispose()

from pypdf import PdfWriter
from answerpatch.ingestion import read_document


def test_pdf_page_limit_is_enforced_before_parsing(tmp_path):
    writer = PdfWriter()
    for _ in range(101):
        writer.add_blank_page(width=72, height=72)
    path = tmp_path / "too-many-pages.pdf"
    with path.open("wb") as handle:
        writer.write(handle)
    try:
        read_document(path)
        assert False, "expected page limit rejection"
    except ValueError as exc:
        assert "100-page" in str(exc)
