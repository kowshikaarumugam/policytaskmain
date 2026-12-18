from __future__ import annotations

import base64
import hashlib
import hmac
import json
import secrets
from typing import Any

from app import repo
from app.domain import Forbidden, Unauthorized, User

SESSION_COOKIE_NAME = "policydesk_session"
MAX_FAILED_LOGIN_ATTEMPTS = 5
LOCKOUT_SECONDS = 300.0
LEGACY_SEED_SALT = b"policydesk-seed-v1"


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    derived = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
    return f"scrypt${salt.hex()}${derived.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    if not password or not stored_hash:
        return False
    if stored_hash.startswith("scrypt$"):
        parts = stored_hash.split("$")
        if len(parts) != 3:
            return False
        _, salt_hex, expected_hex = parts
        try:
            salt = bytes.fromhex(salt_hex)
            expected = bytes.fromhex(expected_hex)
        except ValueError:
            return False
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=16384, r=8, p=1)
        return hmac.compare_digest(candidate, expected)

    # Support seeded accounts hashed with legacy fixed dev salt
    try:
        expected = bytes.fromhex(stored_hash)
    except ValueError:
        return False
    candidate = hashlib.scrypt(password.encode("utf-8"), salt=LEGACY_SEED_SALT, n=16384, r=8, p=1)
    return hmac.compare_digest(candidate, expected)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes | None:
    if not encoded:
        return None
    padding = "=" * ((4 - len(encoded) % 4) % 4)
    try:
        return base64.urlsafe_b64decode(encoded + padding)
    except Exception:
        return None


def _sign(payload_b64: str, secret_key: str) -> str:
    digest = hmac.new(
        secret_key.encode("utf-8"),
        payload_b64.encode("ascii"),
        hashlib.sha256,
    ).digest()
    return _b64url_encode(digest)


def issue_session_token(
    user: User,
    secret_key: str,
    session_minutes: int,
    now: float,
    jti: str | None = None,
) -> tuple[str, str, float]:
    token_id = jti or secrets.token_hex(16)
    expires_at = float(now) + max(60, int(session_minutes) * 60)
    payload = {
        "sub": user.id,
        "tid": user.tenant_id,
        "jti": token_id,
        "exp": int(expires_at),
    }
    payload_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    payload_b64 = _b64url_encode(payload_bytes)
    sig_b64 = _sign(payload_b64, secret_key)
    return f"{payload_b64}.{sig_b64}", token_id, expires_at


def verify_session_token(token: str, secret_key: str, now: float) -> dict[str, Any] | None:
    if not token or "." not in token:
        return None
    parts = token.split(".", 1)
    if len(parts) != 2:
        return None
    payload_b64, sig_b64 = parts
    expected_sig = _sign(payload_b64, secret_key)
    if not hmac.compare_digest(sig_b64, expected_sig):
        return None
    decoded = _b64url_decode(payload_b64)
    if decoded is None:
        return None
    try:
        payload = json.loads(decoded.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None
    exp = payload.get("exp")
    sub = payload.get("sub")
    tid = payload.get("tid")
    jti = payload.get("jti")
    if not isinstance(exp, int) or not isinstance(sub, str) or not isinstance(tid, str) or not isinstance(jti, str):
        return None
    if exp <= int(now):
        return None
    return payload


def extract_token_from_request(request: Any) -> str | None:
    auth_header = request.headers.get("authorization", "").strip()
    if auth_header:
        parts = auth_header.split(None, 1)
        if len(parts) == 2 and parts[0].lower() == "bearer" and parts[1].strip():
            return parts[1].strip()
        return None
    cookie_val = request.cookies.get(SESSION_COOKIE_NAME)
    if cookie_val:
        return cookie_val.strip()
    return None


def authenticate_user(request: Any, services: Any) -> tuple[User, str]:
    """Resolve and validate the signed-in User and session JTI, or raise Unauthorized."""
    token = extract_token_from_request(request)
    if not token:
        services.metrics.inc("auth_failures_total")
        raise Unauthorized("Sign in required.", code="not_signed_in")

    now = services.clock()
    claims = verify_session_token(token, services.settings.secret_key, now)
    if claims is None:
        services.metrics.inc("auth_failures_total")
        raise Unauthorized("Invalid or expired session.", code="not_signed_in")

    jti = claims["jti"]
    sub = claims["sub"]
    tid = claims["tid"]
    with services.db.session() as conn:
        if not repo.is_session_active(conn, jti, now):
            services.metrics.inc("auth_failures_total")
            raise Unauthorized("Session is expired or signed out.", code="not_signed_in")
        user = repo.get_user(conn, sub)

    if user is None or user.tenant_id != tid:
        services.metrics.inc("auth_failures_total")
        raise Unauthorized("User account unavailable.", code="not_signed_in")

    return user, jti


def require_user(request: Any) -> User:
    services = request.app.state.services
    user, _ = authenticate_user(request, services)
    return user


def require_admin(request: Any) -> User:
    user = require_user(request)
    if user.role != "admin":
        raise Forbidden("Administrator access is required.", code="forbidden")
    return user


def sign_in_with_password(
    services: Any,
    email: str,
    password: str,
) -> tuple[User, str, float]:
    normalized_email = email.strip().lower()
    now = services.clock()
    if not normalized_email or not password:
        services.metrics.inc("auth_failures_total")
        raise Unauthorized("Invalid email or password.", code="invalid_credentials")

    error_to_raise: Unauthorized | None = None
    result: tuple[User, str, float] | None = None

    with services.db.session(write=True) as conn:
        found = repo.get_login_row(conn, normalized_email)
        if found is None:
            services.metrics.inc("auth_failures_total")
            error_to_raise = Unauthorized("Invalid email or password.", code="invalid_credentials")
        else:
            user, row = found
            locked_until = float(row["locked_until"])
            if locked_until > now:
                services.metrics.inc("auth_failures_total")
                error_to_raise = Unauthorized(
                    "Account temporarily locked due to failed sign-in attempts.",
                    code="account_locked",
                )
            elif not verify_password(password, row["password_hash"]):
                failed = int(row["failed_attempts"]) + 1
                new_lock = now + LOCKOUT_SECONDS if failed >= MAX_FAILED_LOGIN_ATTEMPTS else 0.0
                repo.set_login_state(conn, user.id, failed=failed, locked_until=new_lock)
                repo.add_audit(conn, user.tenant_id, user.id, "login_failed", normalized_email, now)
                services.metrics.inc("auth_failures_total")
                error_to_raise = Unauthorized("Invalid email or password.", code="invalid_credentials")
            else:
                repo.set_login_state(conn, user.id, failed=0, locked_until=0.0)
                token, jti, expires_at = issue_session_token(
                    user=user,
                    secret_key=services.settings.secret_key,
                    session_minutes=services.settings.session_minutes,
                    now=now,
                )
                repo.add_session(conn, jti, user.id, user.tenant_id, expires_at, now)
                repo.add_audit(conn, user.tenant_id, user.id, "login_succeeded", normalized_email, now)
                result = (user, token, expires_at)

    if error_to_raise is not None:
        raise error_to_raise
    assert result is not None
    return result
