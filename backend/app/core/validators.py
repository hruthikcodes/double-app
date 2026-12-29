"""Small reusable validators for Indian phone numbers, slugs and similar inputs."""

import re
import unicodedata

_PHONE_RE = re.compile(r"^[6-9]\d{9}$")


def normalize_indian_phone(raw: str) -> str:
    """Accept '98765 43210', '+91 98765-43210', '098765 43210' → '9876543210'."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if not _PHONE_RE.match(digits):
        raise ValueError("Enter a valid 10-digit Indian mobile number.")
    return digits


def slugify(value: str, max_length: int = 40) -> str:
    text = unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:max_length].strip("-") or "x"


_UPI_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{1,255}@[a-z][a-z0-9]{1,63}$")


def normalize_upi(raw: str | None) -> str | None:
    """'Raj.Memes@OKAXIS ' → 'raj.memes@okaxis'. Blank → None (UPI IDs are case-insensitive)."""
    if raw is None or not raw.strip():
        return None
    upi = raw.strip().lower()
    if not _UPI_RE.match(upi):
        raise ValueError("Enter a UPI ID like name@okaxis.")
    return upi


HANDLE_RE = re.compile(r"^[a-z0-9_][a-z0-9._]{1,28}[a-z0-9_]$")  # as on Instagram


def normalize_handle(raw: str) -> str:
    handle = raw.strip().lstrip("@").lower()
    if not HANDLE_RE.match(handle):
        raise ValueError(
            "Handle must be 3–30 characters: letters, numbers, underscores or dots "
            "(no dot at the start or end)."
        )
    return handle
