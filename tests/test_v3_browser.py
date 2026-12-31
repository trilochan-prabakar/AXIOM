from __future__ import annotations

import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.request

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from answerpatch.auth import create_user
from answerpatch.models import Base, Workspace, WorkspaceMembership


def _free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def _wait_http(url: str, process: subprocess.Popen, timeout: float = 30) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Service exited before becoming ready: {process.args}")
        try:
            with urllib.request.urlopen(url, timeout=0.5):
                return
        except Exception:
            time.sleep(0.2)
    raise TimeoutError(f"Service did not become ready: {url}")


def _login(page, email: str, password: str) -> None:
    page.get_by_role("textbox", name="Email address", exact=True).fill(email)
    page.get_by_role("textbox", name="Password", exact=True).fill(password)
    page.get_by_role("button", name="Sign in").click()
    page.get_by_text(f"Signed in as {email}").wait_for(timeout=15_000)


def test_real_browser_owner_and_viewer_ui_sessions_are_isolated(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    database_path = tmp_path / "browser-ui.db"
    engine = create_engine(f"sqlite:///{database_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    owner_password = "owner-password-long-enough"
    viewer_password = "viewer-password-long-enough"
    with factory() as db:
        owner = create_user(db, "browser-owner@example.test", owner_password)
        viewer = create_user(db, "browser-viewer@example.test", viewer_password)
        workspace = Workspace(name="Browser workspace", slug="browser-workspace")
        db.add(workspace)
        db.flush()
        db.add_all([
            WorkspaceMembership(workspace_id=workspace.id, user_id=owner.id, role="owner"),
            WorkspaceMembership(workspace_id=workspace.id, user_id=viewer.id, role="viewer"),
        ])
        db.commit()
    engine.dispose()

    api_port, ui_port = _free_port(), _free_port()
    env = os.environ.copy()
    env.update({
        "ANSWERPATCH_DATABASE_URL": f"sqlite:///{database_path}",
        "ANSWERPATCH_DB": str(tmp_path / "legacy.db"),
        "ANSWERPATCH_V3_ONLY": "true",
        "ANSWERPATCH_UPLOAD_DIR": str(tmp_path / "uploads"),
        "ANSWERPATCH_V3_API_URL": f"http://127.0.0.1:{api_port}",
        "ANSWERPATCH_AUTH_RATE_LIMIT": "30",
    })
    api_process = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "answerpatch.api:app", "--host", "127.0.0.1", "--port", str(api_port)],
        env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
    )
    ui_process = None
    try:
        _wait_http(f"http://127.0.0.1:{api_port}/ready", api_process)
        script = Path(__file__).resolve().parents[1] / "src" / "answerpatch" / "ui_v3.py"
        ui_process = subprocess.Popen(
            [
                sys.executable, "-m", "streamlit", "run", str(script),
                "--server.address=127.0.0.1", f"--server.port={ui_port}",
                "--server.headless=true", "--browser.gatherUsageStats=false",
            ],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT,
        )
        _wait_http(f"http://127.0.0.1:{ui_port}", ui_process)
        try:
            browser_runtime = playwright.sync_playwright().start()
            browser = browser_runtime.chromium.launch(headless=True)
        except Exception as exc:
            pytest.skip(f"Chromium is unavailable in this environment: {exc}")
        try:
            owner_page = browser.new_page()
            owner_page.goto(f"http://127.0.0.1:{ui_port}", wait_until="domcontentloaded")
            _login(owner_page, "browser-owner@example.test", owner_password)
            owner_page.get_by_role("tab", name="Documents").click()
            owner_page.get_by_text("Upload TXT, Markdown, PDF or DOCX").wait_for(timeout=10_000)
            assert owner_page.get_by_role("button", name="Ingest document").count() == 1

            viewer_page = browser.new_page()
            viewer_page.goto(f"http://127.0.0.1:{ui_port}", wait_until="domcontentloaded")
            _login(viewer_page, "browser-viewer@example.test", viewer_password)
            viewer_page.get_by_role("tab", name="Documents").click()
            assert viewer_page.get_by_text("Upload TXT, Markdown, PDF or DOCX").count() == 0
            assert viewer_page.get_by_role("button", name="Ingest document").count() == 0
        finally:
            browser.close()
            browser_runtime.stop()
    finally:
        if ui_process is not None:
            ui_process.terminate()
            try:
                ui_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                ui_process.kill()
        api_process.terminate()
        try:
            api_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            api_process.kill()
