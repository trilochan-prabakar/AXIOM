from datetime import timedelta
import pytest
from sqlalchemy import select
from answerpatch.auth import AuthenticationError, AuthorizationError, authenticate, create_session, create_user, hash_password, require_workspace_role, resolve_session, revoke_session, verify_password
from answerpatch.database import make_engine, make_session_factory, session_scope
from answerpatch.models import Base, Workspace, WorkspaceMembership, User
def _factory(tmp_path):
    engine = make_engine(f"sqlite:///{tmp_path / 'auth.db'}"); Base.metadata.create_all(engine); return engine, make_session_factory(engine)
def test_scrypt_password_hashing_and_invalid_passwords():
    encoded = hash_password("a-long-password-123")
    assert encoded.startswith("scrypt$") and verify_password("a-long-password-123", encoded)
    assert not verify_password("wrong-password", encoded) and not verify_password("x", "malformed")
    with pytest.raises(ValueError): hash_password("short")
def test_authentication_session_expiry_and_revocation(tmp_path):
    engine, factory = _factory(tmp_path)
    with session_scope(factory) as db:
        user = create_user(db, "OWNER@EXAMPLE.TEST", "a-long-password-123")
        assert authenticate(db, "owner@example.test", "a-long-password-123").id == user.id
        token, record = create_session(db, user); session_id = record.id
    with factory() as db:
        assert resolve_session(db, token).email == "owner@example.test"
        assert revoke_session(db, token) and resolve_session(db, token) is None
        from answerpatch.models import UserSession
        assert db.get(UserSession, session_id).revoked_at is not None
    engine.dispose()
def test_expired_sessions_are_not_accepted(tmp_path):
    engine, factory = _factory(tmp_path)
    with session_scope(factory) as db:
        user = create_user(db, "user@example.test", "another-long-password"); token, _ = create_session(db, user, ttl=timedelta(seconds=-1))
    with factory() as db: assert resolve_session(db, token) is None
    engine.dispose()
def test_workspace_role_enforcement_is_server_side(tmp_path):
    engine, factory = _factory(tmp_path)
    with session_scope(factory) as db:
        user = create_user(db, "reader@example.test", "secure-password-123"); workspace = Workspace(name="Private", slug="private")
        db.add(workspace); db.flush(); db.add(WorkspaceMembership(workspace_id=workspace.id, user_id=user.id, role="viewer")); workspace_id = workspace.id
    with factory() as db:
        user = db.scalar(select(User).where(User.email == "reader@example.test"))
        assert require_workspace_role(db, user, workspace_id, "viewer").role == "viewer"
        with pytest.raises(AuthorizationError): require_workspace_role(db, user, workspace_id, "member")
        with pytest.raises(AuthorizationError): require_workspace_role(db, user, workspace_id, "editor")
        with pytest.raises(AuthorizationError): require_workspace_role(db, user, workspace_id + 100, "viewer")
    engine.dispose()
def test_bad_credentials_fail_closed(tmp_path):
    engine, factory = _factory(tmp_path)
    with session_scope(factory) as db: create_user(db, "login@example.test", "a-secure-password")
    with factory() as db:
        with pytest.raises(AuthenticationError): authenticate(db, "login@example.test", "incorrect")
        with pytest.raises(AuthenticationError): authenticate(db, "missing@example.test", "a-secure-password")
    engine.dispose()
