"""Decode, downscale and re-encode images for vision models (in memory only)."""

from __future__ import annotations

import io
import struct
from typing import TYPE_CHECKING, Final

from groundcontrol.context._types import ContextError
from groundcontrol.llm import ImageAttachment

if TYPE_CHECKING:
    from PIL.Image import Image as PILImage

MAX_IMAGE_EDGE_PX: Final = 1568
MAX_IMAGES: Final = 4
JPEG_THRESHOLD_BYTES: Final = 1_500_000
JPEG_QUALITY: Final = 85
MAX_INPUT_BYTES: Final = 40 * 1024 * 1024

_BMP_FILE_HEADER = struct.Struct("<2sIHHI")
_DIB_INFO = struct.Struct("<IiiHHIIiiI")
_BI_BITFIELDS: Final = 3
_INFO_HEADER_SIZE: Final = 40
_ALPHA_MODES: Final = frozenset({"RGBA", "LA", "PA"})


def dib_to_bmp(dib: bytes) -> bytes:
    """Prepend a ``BITMAPFILEHEADER`` so a clipboard DIB can be decoded as a BMP file.

    Raises:
        ContextError: If the DIB header is truncated.
    """
    if len(dib) < _INFO_HEADER_SIZE:
        raise ContextError("bitmap data is truncated")
    header_size, _w, _h, _planes, bit_count, compression, _size, _xr, _yr, colors_used = (
        _DIB_INFO.unpack_from(dib, 0)
    )
    palette = (colors_used or (1 << bit_count)) * 4 if bit_count <= 8 else 0
    masks = 12 if compression == _BI_BITFIELDS and header_size == _INFO_HEADER_SIZE else 0
    offset = _BMP_FILE_HEADER.size + header_size + masks + palette
    return _BMP_FILE_HEADER.pack(b"BM", _BMP_FILE_HEADER.size + len(dib), 0, 0, offset) + dib


def _has_alpha(image: PILImage) -> bool:
    return image.mode in _ALPHA_MODES or (image.mode == "P" and "transparency" in image.info)


def prepare_image(raw: bytes, source: str, *, is_dib: bool = False) -> ImageAttachment:
    """Decode *raw* image bytes and return a model-ready, downscaled attachment.

    Clipboard bitmaps often carry an all-zero alpha channel, so DIB data is always flattened
    to RGB. Large opaque images are re-encoded as JPEG to keep requests small.

    Raises:
        ContextError: If the data is too large or cannot be decoded as an image.
    """
    if len(raw) > MAX_INPUT_BYTES:
        raise ContextError(f"{source} is too large")
    try:
        from PIL import Image, UnidentifiedImageError
    except ImportError as exc:
        raise ContextError("image support is not installed") from exc

    data = dib_to_bmp(raw) if is_dib else raw
    try:
        with Image.open(io.BytesIO(data)) as opened:
            opened.seek(0)
            keep_alpha = _has_alpha(opened) and not is_dib
            image = opened.convert("RGBA" if keep_alpha else "RGB")
    except (
        UnidentifiedImageError,
        Image.DecompressionBombError,
        OSError,
        ValueError,
        SyntaxError,
        struct.error,
    ) as exc:
        raise ContextError(f"{source} could not be decoded as an image") from exc

    image.thumbnail((MAX_IMAGE_EDGE_PX, MAX_IMAGE_EDGE_PX), Image.Resampling.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, format="PNG", optimize=True)
    if buffer.tell() > JPEG_THRESHOLD_BYTES and image.mode == "RGB":
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=JPEG_QUALITY)
        return ImageAttachment("image/jpeg", buffer.getvalue(), image.width, image.height, source)
    return ImageAttachment("image/png", buffer.getvalue(), image.width, image.height, source)
