from __future__ import annotations

import hashlib
import hmac
import secrets
from uuid import uuid4

_PBKDF2_PREFIX = "pbkdf2_sha256"


def hash_password(password: str, salt: str | None = None, iterations: int = 120_000) -> str:
    salt = salt or secrets.token_hex(16)
    derived = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), iterations
    )
    return f"{_PBKDF2_PREFIX}${salt}${iterations}${derived.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        prefix, salt, iterations, digest = stored.split("$")
        if prefix != _PBKDF2_PREFIX:
            return False
        candidate = hash_password(password, salt, int(iterations)).split("$")[-1]
        return hmac.compare_digest(candidate, digest)
    except Exception:
        return False


def generate_token() -> str:
    return secrets.token_urlsafe(32)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_guest_tag() -> str:
    return str(uuid4())


def sha256_hex(value: str, length: int | None = None) -> str:
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()
    return digest[:length] if length else digest
