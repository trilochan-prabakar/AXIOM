"""Password hashing, opaque sessions and workspace role enforcement for V3."""
from __future__ import annotations
import hashlib, hmac, secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import select
from sqlalchemy.orm import Session
from .models import User, UserSession, WorkspaceMembership
PASSWORD_SCHEME = "scrypt"
SCRYPT_N, SCRYPT_R, SCRYPT_P = 1 << 14, 8, 1
SESSION_TTL = timedelta(hours=12)
ROLE_LEVEL = {"viewer": 1, "member": 1, "editor": 2, "admin": 3, "owner": 4}
class AuthenticationError(ValueError): pass
class AuthorizationError(PermissionError): pass
def hash_password(password: str) -> str:
    if len(password) < 12: raise ValueError("Password must contain at least 12 characters")
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P, dklen=32)
    return "$".join((PASSWORD_SCHEME, str(SCRYPT_N), str(SCRYPT_R), str(SCRYPT_P), salt.hex(), digest.hex()))
def verify_password(password: str, encoded: str) -> bool:
    try:
        scheme, n, r, p, salt_hex, digest_hex = encoded.split("$")
        if scheme != PASSWORD_SCHEME: return False
        expected = bytes.fromhex(digest_hex)
        actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=int(n), r=int(r), p=int(p), dklen=len(expected))
        return hmac.compare_digest(actual, expected)
    except (ValueError, TypeError, MemoryError): return False
def create_user(session: Session, email: str, password: str, *, platform_admin: bool = False) -> User:
    normalized = email.strip().lower()
    if not normalized or len(normalized) > 320 or "@" not in normalized: raise ValueError("A valid email address is required")
    user = User(email=normalized, password_hash=hash_password(password), is_active=True, is_platform_admin=platform_admin)
    session.add(user); session.flush(); return user
def authenticate(session: Session, email: str, password: str) -> User:
    user = session.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None or not user.is_active or not verify_password(password, user.password_hash): raise AuthenticationError("Invalid email or password")
    return user
def _token_digest(token: str) -> str: return hashlib.sha256(token.encode()).hexdigest()
def create_session(session: Session, user: User, *, ttl: timedelta = SESSION_TTL) -> tuple[str, UserSession]:
    if not user.is_active: raise AuthenticationError("Account is inactive")
    token = secrets.token_urlsafe(32)
    record = UserSession(user_id=user.id, token_hash=_token_digest(token), expires_at=datetime.now(timezone.utc) + ttl)
    session.add(record); session.flush(); return token, record
def resolve_session(session: Session, token: str) -> User | None:
    if not token or len(token) > 256: return None
    record = session.scalar(select(UserSession).where(UserSession.token_hash == _token_digest(token), UserSession.revoked_at.is_(None)))
    if record is None: return None
    expires = record.expires_at
    if expires.tzinfo is None: expires = expires.replace(tzinfo=timezone.utc)
    if expires <= datetime.now(timezone.utc): return None
    user = session.get(User, record.user_id)
    return user if user is not None and user.is_active else None
def revoke_session(session: Session, token: str) -> bool:
    record = session.scalar(select(UserSession).where(UserSession.token_hash == _token_digest(token), UserSession.revoked_at.is_(None)))
    if record is None: return False
    record.revoked_at = datetime.now(timezone.utc); session.flush(); return True
def require_workspace_role(session: Session, user: User, workspace_id: int, minimum_role: str = "viewer") -> WorkspaceMembership:
    if minimum_role not in ROLE_LEVEL: raise ValueError(f"Unknown workspace role: {minimum_role}")
    membership = session.scalar(select(WorkspaceMembership).where(WorkspaceMembership.workspace_id == workspace_id, WorkspaceMembership.user_id == user.id))
    if membership is None or ROLE_LEVEL.get(membership.role, 0) < ROLE_LEVEL[minimum_role]: raise AuthorizationError("Workspace access denied")
    return membership
