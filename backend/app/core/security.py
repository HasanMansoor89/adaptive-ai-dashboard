import base64
import hashlib
import hmac
import json
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

from cryptography.fernet import Fernet, InvalidToken


def utc_now() -> datetime:
    """Return timezone-aware UTC datetime."""
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    """Hash a password using PBKDF2-HMAC-SHA256 with a random 16-byte salt."""
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 210_000)
    return f"pbkdf2_sha256${base64.b64encode(salt).decode()}${base64.b64encode(digest).decode()}"


def verify_password(password: str, encoded: str) -> bool:
    """Verify a plaintext password against a stored PBKDF2 hash."""
    try:
        algorithm, salt_b64, digest_b64 = encoded.split("$", 2)
        if algorithm != "pbkdf2_sha256":
            return False
        salt = base64.b64decode(salt_b64.encode())
        expected = base64.b64decode(digest_b64.encode())
    except Exception:
        return False
    actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, 210_000)
    return hmac.compare_digest(actual, expected)


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode((encoded + padding).encode("ascii"))


def create_signed_token(payload: dict[str, Any], secret_key: str, ttl_seconds: int) -> str:
    """Create a compact HMAC-SHA256 signed token with UTC expiration."""
    exp = int((utc_now() + timedelta(seconds=ttl_seconds)).timestamp())
    body = {**payload, "exp": exp}
    body_b64 = _b64url_encode(
        json.dumps(body, separators=(",", ":"), sort_keys=True).encode("utf-8")
    )
    sig = hmac.new(secret_key.encode("utf-8"), body_b64.encode("ascii"), hashlib.sha256).digest()
    return f"{body_b64}.{_b64url_encode(sig)}"


def verify_signed_token(
    token: str, secret_key: str, expected_purpose: str | None = None
) -> dict[str, Any] | None:
    """Verify an HMAC-SHA256 signed token, returning payload or None if invalid/expired."""
    try:
        body_b64, sig_b64 = token.split(".", 1)
        expected_sig = hmac.new(
            secret_key.encode("utf-8"), body_b64.encode("ascii"), hashlib.sha256
        ).digest()
        actual_sig = _b64url_decode(sig_b64)
        if not hmac.compare_digest(actual_sig, expected_sig):
            return None
        payload: dict[str, Any] = json.loads(_b64url_decode(body_b64).decode("utf-8"))
    except Exception:
        return None

    exp = payload.get("exp")
    if not isinstance(exp, int) or exp < int(utc_now().timestamp()):
        return None
    if expected_purpose is not None and payload.get("purpose") != expected_purpose:
        return None
    return payload


def _derive_fernet(secret_material: str) -> Fernet:
    key_bytes = hashlib.sha256(secret_material.encode("utf-8")).digest()
    return Fernet(base64.urlsafe_b64encode(key_bytes))


def encrypt_secret(plaintext: str, secret_material: str) -> str:
    """Encrypt sensitive credentials (e.g. OAuth tokens) for server-side storage."""
    return _derive_fernet(secret_material).encrypt(plaintext.encode("utf-8")).decode("ascii")


def decrypt_secret(ciphertext: str, secret_material: str) -> str | None:
    """Decrypt server-side stored credentials, returning None if invalid."""
    try:
        return _derive_fernet(secret_material).decrypt(ciphertext.encode("ascii")).decode("utf-8")
    except InvalidToken:
        return None
