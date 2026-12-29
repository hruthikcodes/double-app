"""Uploads lose hidden data (where a photo was taken, on which phone) but still look the same."""

import struct
import zlib

import pytest

from app.core.images import DamagedImage, strip_metadata
from tests.factories import PNG_BYTES

SECRET = b"17.4933N 78.3222E"


def _tiff(orientation: int | None, order: str = ">") -> bytes:
    """EXIF data with a (made-up) camera tag holding SECRET and, optionally, an orientation."""
    entries = [struct.pack(f"{order}HHII", 0x0110, 2, len(SECRET), 200)]
    if orientation is not None:
        entries.append(struct.pack(f"{order}HHIHH", 0x0112, 3, 1, orientation, 0))
    mark = b"MM" if order == ">" else b"II"
    head = mark + struct.pack(f"{order}HIH", 42, 8, len(entries)) + b"".join(entries)
    return head.ljust(200, b"\x00") + SECRET


def _segment(marker: int, body: bytes) -> bytes:
    return struct.pack(">BBH", 0xFF, marker, len(body) + 2) + body


def _jpeg(*extra: bytes, tail: bytes = b"") -> bytes:
    """The structure of a JPEG: header, extra segments, frame, compressed data, end."""
    jfif = b"JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x01\x01" + b"abc"  # with a 1-pixel thumbnail
    scan = b"\x01\x02\xff\x00\x03\xff\xd0\x04\x05"  # an escaped 0xFF and a restart marker
    return (
        b"\xff\xd8"
        + _segment(0xE0, jfif)
        + b"".join(extra)
        + _segment(0xC0, b"\x08\x00\x01\x00\x01\x01\x01\x11\x00")
        + _segment(0xDA, b"\x01\x01\x00\x00\x3f\x00")
        + scan
        + _segment(0xC4, b"\x00table")  # progressive photos have more tables and scans
        + _segment(0xDA, b"\x01\x01\x00\x01\x3f\x00")
        + b"\x06\x07"
        + b"\xff\xd9"
        + tail
    )


def _chunk(kind: bytes, body: bytes) -> bytes:
    crc = zlib.crc32(kind + body)
    return struct.pack(">I", len(body)) + kind + body + struct.pack(">I", crc)


def _webp(*chunks: tuple[bytes, bytes], tail: bytes = b"") -> bytes:
    body = b"WEBP"
    for kind, data in chunks:
        body += kind + struct.pack("<I", len(data)) + data + b"\x00" * (len(data) % 2)
    return b"RIFF" + struct.pack("<I", len(body)) + body + tail


@pytest.mark.parametrize("order", [">", "<"])
def test_jpeg_keeps_only_what_draws_the_picture(order: str) -> None:
    icc = _segment(0xE2, b"ICC_PROFILE\x00\x01\x01colours")
    adobe = _segment(0xEE, b"Adobe\x00\x64\x00\x00\x00\x00\x01")
    photo = _jpeg(
        _segment(0xE1, b"Exif\x00\x00" + _tiff(6, order)),
        _segment(0xE1, b"http://ns.adobe.com/xap/1.0/\x00<x:xmpmeta>" + SECRET),
        icc,
        _segment(0xE2, b"MPF\x00" + SECRET),
        _segment(0xED, b"Photoshop 3.0\x00" + SECRET),
        adobe,
        _segment(0xFE, SECRET),
        tail=b"\xff\xd8 a second picture " + SECRET,
    )
    clean = strip_metadata(photo, "jpeg")
    assert SECRET not in clean and b"abc" not in clean and b"MPF" not in clean
    assert icc in clean and adobe in clean
    # Still turned the right way: the orientation is the only EXIF entry left.
    assert (
        _segment(
            0xE1,
            b"Exif\x00\x00MM\x00\x2a"
            + bytes.fromhex("00000008000101120003000000010006000000000000"),
        )
        in clean
    )
    plain = _jpeg(icc, adobe)
    assert clean.endswith(plain[plain.index(b"\xff\xc0") :])
    assert strip_metadata(clean, "jpeg") == clean


def test_upright_photos_lose_all_exif() -> None:
    for tiff in (_tiff(1), _tiff(None), _tiff(99), b"MM", b"", b"nonsense" * 10):
        clean = strip_metadata(_jpeg(_segment(0xE1, b"Exif\x00\x00" + tiff)), "jpeg")
        assert b"Exif" not in clean and SECRET not in clean


def test_jpeg_cut_short() -> None:
    whole = _jpeg()
    almost = strip_metadata(whole[:-2], "jpeg")  # browsers show these, so keep them
    assert almost == strip_metadata(whole, "jpeg")
    with pytest.raises(DamagedImage):
        strip_metadata(whole[:20], "jpeg")
    with pytest.raises(DamagedImage):
        strip_metadata(b"\xff\xd8\xff", "jpeg")


def test_png() -> None:
    assert strip_metadata(PNG_BYTES, "png") == PNG_BYTES
    header, rest = PNG_BYTES[:33], PNG_BYTES[33:]
    noisy = (
        header
        + _chunk(b"tEXt", b"Comment\x00" + SECRET)
        + _chunk(b"iTXt", b"XML:com.adobe.xmp\x00\x00\x00\x00\x00" + SECRET)
        + _chunk(b"tIME", b"\x07\xea\x0c\x1d\x0a\x00\x00")
        + rest
        + SECRET
    )
    assert strip_metadata(noisy, "png") == PNG_BYTES
    turned = strip_metadata(header + _chunk(b"eXIf", _tiff(8)) + rest, "png")
    assert SECRET not in turned and len(turned) == len(PNG_BYTES) + 12 + 26
    assert strip_metadata(header + _chunk(b"eXIf", _tiff(1)) + rest, "png") == PNG_BYTES
    for broken in (PNG_BYTES[:-1], PNG_BYTES[:8] + b"\x00" * 64, header + _chunk(b"IEND", b"")):
        with pytest.raises(DamagedImage):
            strip_metadata(broken, "png")


def test_webp() -> None:
    size = b"\x00\x00\x00" + b"\x07\x00\x00\x07\x00\x00"
    picture = (b"VP8 ", b"pixel")
    noisy = _webp(
        (b"VP8X", b"\x2c" + size),  # colour profile, EXIF and XMP
        (b"ICCP", b"colours"),
        picture,
        (b"EXIF", b"Exif\x00\x00" + _tiff(1)),
        (b"XMP ", SECRET),
        tail=SECRET,
    )
    clean = _webp((b"VP8X", b"\x20" + size), (b"ICCP", b"colours"), picture)
    assert strip_metadata(noisy, "webp") == clean
    turned = strip_metadata(
        _webp((b"VP8X", b"\x0c" + size), picture, (b"EXIF", _tiff(3)), (b"XMP ", SECRET)), "webp"
    )
    assert SECRET not in turned and b"VP8X\x0a\x00\x00\x00\x08" in turned and b"EXIF" in turned
    assert strip_metadata(_webp(picture), "webp") == _webp(picture)
    for broken in (_webp((b"XMP ", SECRET)), _webp(picture)[:-4], b"RIFF\x00\x00\x00\x00WEBP"):
        with pytest.raises(DamagedImage):
            strip_metadata(broken, "webp")
