"""Password hashing (argon2), JWT access tokens, opaque tokens and HMAC hashing."""

import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core import clock
from app.core.config import get_settings

JWT_ALGORITHM = "HS256"


@lru_cache
def _hasher() -> PasswordHasher:
    s = get_settings()
    return PasswordHasher(
        time_cost=s.argon2_time_cost, memory_cost=s.argon2_memory_kib, parallelism=1
    )


@lru_cache
def _dummy_hash() -> str:
    return _hasher().hash(secrets.token_urlsafe(16))


def hash_password(password: str) -> str:
    return _hasher().hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-ish time: hashes against a dummy when the user doesn't exist."""
    try:
        return _hasher().verify(password_hash or _dummy_hash(), password) and bool(password_hash)
    except (VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    return _hasher().check_needs_rehash(password_hash)


def create_access_token(user_id: uuid.UUID, role: str) -> tuple[str, datetime]:
    s = get_settings()
    issued = clock.now()
    expires = issued + timedelta(minutes=s.access_token_minutes)
    payload = {
        "sub": str(user_id),
        "role": role,
        "typ": "access",
        "iat": int(issued.timestamp()),
        "exp": int(expires.timestamp()),
    }
    return jwt.encode(payload, s.secret_key, algorithm=JWT_ALGORITHM), expires


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Return the claims if the signature is valid and the token hasn't expired (per `clock`)."""
    try:
        payload: dict[str, Any] = jwt.decode(
            token,
            get_settings().secret_key,
            algorithms=[JWT_ALGORITHM],
            # Time claims are checked against `clock` below (tests move the clock).
            options={
                "verify_exp": False,
                "verify_iat": False,
                "verify_nbf": False,
                "require": ["sub", "exp", "typ"],
            },
        )
    except jwt.PyJWTError:
        return None
    if payload.get("typ") != "access" or payload["exp"] <= clock.now().timestamp():
        return None
    return payload


def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def hmac_hash(value: str, purpose: str) -> str:
    """Keyed hash for personal data we only need to compare (phones, IPs, user agents)."""
    key = get_settings().hash_secret.encode()
    return hmac.new(key, f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()
