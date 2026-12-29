"""Password hashing (argon2), JWT access tokens, opaque tokens, HMAC hashing and encryption."""

import base64
import hashlib
import hmac
import math
import secrets
import threading
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from app.core import clock
from app.core.config import get_settings
from app.core.errors import AppError

JWT_ALGORITHM = "HS256"

# Checking a password takes 19 MB and about a tenth of a second, on purpose. Only a few run at a
# time, so a flood of logins can't use up a 1 GB server; the rest wait a moment.
MAX_HASHING = 3
HASHING_WAIT_SECONDS = 5.0
_hashing = threading.BoundedSemaphore(MAX_HASHING)


@lru_cache
def _hasher() -> PasswordHasher:
    s = get_settings()
    return PasswordHasher(
        time_cost=s.argon2_time_cost, memory_cost=s.argon2_memory_kib, parallelism=1
    )


@lru_cache
def _dummy_hash() -> str:
    return _hasher().hash(secrets.token_urlsafe(16))


@contextmanager
def _hashing_turn() -> Iterator[None]:
    if not _hashing.acquire(timeout=HASHING_WAIT_SECONDS):
        raise AppError(
            503, "busy", "Many people are logging in right now. Try again in a few seconds."
        )
    try:
        yield
    finally:
        _hashing.release()


def hash_password(password: str) -> str:
    with _hashing_turn():
        return _hasher().hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-ish time: hashes against a dummy when the user doesn't exist."""
    with _hashing_turn():
        try:
            return _hasher().verify(password_hash or _dummy_hash(), password) and bool(
                password_hash
            )
        except (VerificationError, InvalidHashError):
            return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher().check_needs_rehash(password_hash)


def create_access_token(
    user_id: uuid.UUID,
    role: str,
    *,
    opened_by: uuid.UUID | None = None,
    lifetime: timedelta | None = None,
) -> tuple[str, datetime]:
    """`opened_by`: the admin who will be using this account."""
    s = get_settings()
    issued = clock.now()
    expires = issued + (lifetime or timedelta(minutes=s.access_token_minutes))
    payload = {
        "sub": str(user_id),
        "role": role,
        "typ": "access",
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
    }
    if opened_by is not None:
        payload["act"] = str(opened_by)
    return jwt.encode(payload, s.secret_key, algorithm=JWT_ALGORITHM), expires


def _decode(token: str, *, require: list[str]) -> dict[str, Any] | None:
    """The claims, if the signature is ours. Callers check the times against `clock`, because
    tests move it."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=[JWT_ALGORITHM],
            options={
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "require": require,
            },
        )
    except jwt.PyJWTError:
        return None
    return payload


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Return the claims if the signature is valid and the token hasn't expired (per `clock`)."""
    payload = _decode(token, require=["sub", "exp", "typ"])
    if payload is None or payload["typ"] != "access":
        return None
    return payload if payload["exp"] > clock.now().timestamp() else None


def create_link_token(purpose: str, subject: str, lifetime: timedelta | None = None) -> str:
    """A signed token for a link in an email. `purpose` keeps it from working anywhere else."""
    payload: dict[str, Any] = {"sub": subject, "typ": purpose}
    if lifetime is not None:
        payload["exp"] = int((clock.now() + lifetime).timestamp())
    return jwt.encode(payload, get_settings().secret_key, algorithm=JWT_ALGORITHM)


def read_link_token(token: str, purpose: str) -> str | None:
    """The token's subject, if we signed it for this purpose and it hasn't expired."""
    payload = _decode(token, require=["sub", "typ"])
    if payload is None or payload["typ"] != purpose:
        return None
    if payload.get("exp", math.inf) <= clock.now().timestamp():
        return None
    return str(payload["sub"])


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hmac_hash(value: str, purpose: str) -> str:
    """Keyed hash for personal data we only need to compare (phones, IPs, user agents)."""
    key = get_settings().hash_secret.encode()
    return hmac.new(key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


@lru_cache
def _vault(secret: str) -> Fernet:
    key = hmac.new(secret.encode(), b"stored-tokens", hashlib.sha256).digest()
    return Fernet(base64.urlsafe_b64encode(key))


def seal(value: str) -> str:
    """Encrypts a secret we have to keep, so a copy of the database alone doesn't give it away."""
    return _vault(get_settings().secret_key).encrypt(value.encode()).decode()


def unseal(sealed: str) -> str | None:
    """None when it was sealed with another SECRET_KEY."""
    try:
        return _vault(get_settings().secret_key).decrypt(sealed.encode()).decode()
    except InvalidToken:
        return None
