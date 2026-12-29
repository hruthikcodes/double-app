"""Removes hidden data (GPS position, camera and editing details) from uploaded images.

A photo straight from a phone usually records where it was taken. Brands see the drafts pages send
them, and everyone can see a verified designer's portfolio, so only what's needed to show the
picture is kept: its pixels, its colour profile and which way up it goes. This reads the file's
structure and never decodes pixels, so it's quick and needs no image library.
"""

import re
import struct
import zlib

EXIF_PREFIX = b"Exif\x00\x00"
ORIENTATION_TAG = 0x0112
UPRIGHT = 1

PNG_KEEP = frozenset(
    # What draws the picture, its colours and its size; then the animation chunks.
    b"IHDR PLTE IDAT IEND tRNS gAMA cHRM sRGB iCCP cICP mDCV cLLI sBIT bKGD pHYs"
    b" acTL fcTL fdAT".split()
)
WEBP_KEEP = frozenset((b"VP8 ", b"VP8L", b"ALPH", b"ANIM", b"ANMF", b"ICCP"))
WEBP_DRAWS = frozenset((b"VP8 ", b"VP8L", b"ANMF"))
WEBP_FLAG_EXIF, WEBP_FLAG_XMP = 0x08, 0x04

# The first marker after a JPEG's compressed data (0xFF00 and 0xFFD0-D7 belong to the data).
_JPEG_SCAN_END = re.compile(rb"\xff[^\x00\xd0-\xd7\xff]")


class DamagedImage(ValueError):
    """The file begins like an image, but its structure is broken."""


def strip_metadata(data: bytes, kind: str) -> bytes:
    """`kind` is what `storage.detect_image` found: jpeg, png or webp."""
    return {"jpeg": _jpeg, "png": _png, "webp": _webp}[kind](data)


def _orientation(tiff: bytes) -> int:
    """The EXIF orientation, 1 to 8. Anything missing or unreadable counts as upright."""
    try:
        order = {b"II": "<", b"MM": ">"}[tiff[:2]]
        (ifd,) = struct.unpack_from(f"{order}I", tiff, 4)
        (entries,) = struct.unpack_from(f"{order}H", tiff, ifd)
        for i in range(entries):
            tag, _type, _count, value = struct.unpack_from(f"{order}HHIH", tiff, ifd + 2 + 12 * i)
            if tag == ORIENTATION_TAG:
                return value if 1 <= value <= 8 else UPRIGHT
    except (KeyError, struct.error):
        pass
    return UPRIGHT


def _orientation_only(tiff: bytes) -> bytes:
    """EXIF data with nothing in it but the orientation; empty when the picture is upright."""
    value = _orientation(tiff)
    if value == UPRIGHT:
        return b""
    return b"MM\x00\x2a" + struct.pack(">IHHHIHHI", 8, 1, ORIENTATION_TAG, 3, 1, value, 0, 0)


def _jpeg_segment(marker: int, body: bytes) -> bytes:
    """The segment as it should be stored; empty when it's metadata."""
    if marker == 0xE0 and body.startswith(b"JFIF\x00") and len(body) >= 14:
        body = body[:12] + b"\x00\x00"  # without the thumbnail, which may show a cropped-out part
    elif marker == 0xE1 and body.startswith(EXIF_PREFIX):
        tiff = _orientation_only(body.removeprefix(EXIF_PREFIX))
        if not tiff:
            return b""
        body = EXIF_PREFIX + tiff
    elif not (
        0xC0 <= marker <= 0xDF
        or (marker == 0xE2 and body.startswith(b"ICC_PROFILE\x00"))
        or (marker == 0xEE and body.startswith(b"Adobe"))  # says how the colours are stored
    ):
        return b""
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def _jpeg(data: bytes) -> bytes:
    out = bytearray(b"\xff\xd8")
    pos, drawn = 2, False
    while pos + 1 < len(data) and data[pos] == 0xFF:
        marker = data[pos + 1]
        if marker == 0xFF:  # padding
            pos += 1
            continue
        pos += 2
        if marker == 0xD9:  # the end; phones add extra pictures and video clips after it
            break
        if marker == 0x01 or 0xD0 <= marker <= 0xD7:
            continue
        length = int.from_bytes(data[pos : pos + 2])
        if length < 2 or pos + length > len(data):
            break
        out += _jpeg_segment(marker, data[pos + 2 : pos + length])
        pos += length
        if marker == 0xDA:
            end = _JPEG_SCAN_END.search(data, pos)
            stop = end.start() if end else len(data)
            out += data[pos:stop]
            pos, drawn = stop, True
    if not drawn:
        raise DamagedImage("no picture data")
    return bytes(out + b"\xff\xd9")


def _png(data: bytes) -> bytes:
    out = bytearray(data[:8])
    pos, kinds = 8, []
    while not kinds or kinds[-1] != b"IEND":
        if pos + 12 > len(data):
            raise DamagedImage("cut short")
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 12 + length
        if end > len(data):
            raise DamagedImage("cut short")
        if kind in PNG_KEEP:
            out += data[pos:end]
        elif kind == b"eXIf" and (tiff := _orientation_only(data[pos + 8 : end - 4])):
            out += struct.pack(">I", len(tiff)) + kind + tiff
            out += struct.pack(">I", zlib.crc32(kind + tiff))
        kinds.append(kind)
        pos = end
    if kinds[0] != b"IHDR" or b"IDAT" not in kinds:
        raise DamagedImage("no picture data")
    return bytes(out)


def _riff(kind: bytes, body: bytes) -> bytes:
    return kind + struct.pack("<I", len(body)) + body + b"\x00" * (len(body) % 2)


def _webp(data: bytes) -> bytes:
    end = min(len(data), 8 + int.from_bytes(data[4:8], "little"))
    chunks: list[tuple[bytes, bytes]] = []
    pos = 12
    while pos + 8 <= end:
        kind, size = struct.unpack_from("<4sI", data, pos)
        body = data[pos + 8 : pos + 8 + size]
        if pos + 8 + size > end:
            raise DamagedImage("cut short")
        if kind == b"EXIF":
            body = _orientation_only(body.removeprefix(EXIF_PREFIX))
        if kind in WEBP_KEEP or (kind in (b"VP8X", b"EXIF") and body):
            chunks.append((kind, body))
        pos += 8 + size + size % 2
    kinds = {kind for kind, _ in chunks}
    if not kinds & WEBP_DRAWS:
        raise DamagedImage("no picture data")
    out = bytearray(b"WEBP")
    for kind, body in chunks:
        if kind == b"VP8X":  # its first byte lists which optional parts follow
            flags = body[0] & ~(WEBP_FLAG_EXIF | WEBP_FLAG_XMP)
            body = bytes([flags | (WEBP_FLAG_EXIF if b"EXIF" in kinds else 0)]) + body[1:]
        out += _riff(kind, body)
    return b"RIFF" + struct.pack("<I", len(out)) + bytes(out)
