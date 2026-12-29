"""Private file storage for uploads (outside the web root; never served by Nginx directly)."""

import contextlib
import uuid
from pathlib import Path

from app.core.config import get_settings
from app.core.errors import AppError
from app.core.images import DamagedImage, strip_metadata

IMAGE_TYPES: dict[str, tuple[str, str]] = {
    # magic-number detector -> (extension, media type)
    "jpeg": ("jpg", "image/jpeg"),
    "png": ("png", "image/png"),
    "webp": ("webp", "image/webp"),
}
MEDIA_TYPES = dict(IMAGE_TYPES.values())


def detect_image(head: bytes) -> str | None:
    """Identify JPEG/PNG/WebP from file contents (the client's content-type is not trusted)."""
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(head) >= 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    return None


def upload_root() -> Path:
    root = Path(get_settings().upload_dir).resolve()
    root.mkdir(parents=True, exist_ok=True, mode=0o750)
    return root


def save_image(data: bytes, folder: str) -> str:
    """Check an image, remove hidden data such as its GPS position, and store it.
    Returns its path relative to the upload root."""
    limit = get_settings().max_upload_bytes
    if len(data) > limit:
        raise AppError(
            413, "file_too_large", f"Images must be {limit // (1024 * 1024)} MB or less."
        )
    if not data:
        raise AppError(422, "empty_file", "The file is empty.")
    kind = detect_image(data[:16])
    if kind is None:
        raise AppError(415, "unsupported_file", "Upload a JPEG, PNG or WebP image.")
    try:
        data = strip_metadata(data, kind)
    except DamagedImage as exc:
        raise AppError(
            422,
            "damaged_image",
            "That image looks damaged. Save it again, or upload a screenshot of it.",
        ) from exc
    ext, _ = IMAGE_TYPES[kind]
    rel = Path(folder) / f"{uuid.uuid4().hex}.{ext}"
    target = upload_root() / rel
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o750)
    target.write_bytes(data)
    target.chmod(0o640)
    return rel.as_posix()


def resolve(rel_path: str) -> Path:
    root = upload_root()
    path = (root / rel_path).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise AppError(404, "not_found", "File not found.")
    return path


def delete(rel_path: str | None) -> None:
    if not rel_path:
        return
    with contextlib.suppress(AppError):
        resolve(rel_path).unlink(missing_ok=True)
