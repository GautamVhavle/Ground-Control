"""Unit tests for clipboard/file image preprocessing (all in memory)."""

from __future__ import annotations

import io
import os
import struct
import sys

import pytest
from PIL import Image

from groundcontrol.context import ContextError, _images
from groundcontrol.context._images import MAX_IMAGE_EDGE_PX, dib_to_bmp, prepare_image

pytestmark = pytest.mark.unit


def _encode(image: Image.Image, fmt: str, **kwargs: object) -> bytes:
    buffer = io.BytesIO()
    image.save(buffer, format=fmt, **kwargs)
    return buffer.getvalue()


def _decode(data: bytes) -> Image.Image:
    image = Image.open(io.BytesIO(data))
    image.load()
    return image


def _dib_from(image: Image.Image) -> bytes:
    """Return a clipboard-style DIB: a BMP file without its 14-byte file header."""
    return _encode(image, "BMP")[14:]


def _bomb_dib() -> bytes:
    """Return a tiny DIB whose header claims 20000x20000 pixels (beyond Pillow's bomb limit)."""
    return struct.pack("<IiiHHIIiiII", 40, 20000, 20000, 1, 24, 0, 0, 0, 0, 0, 0) + bytes(64)


class TestPrepareImage:
    def test_small_png_kept_as_png(self) -> None:
        raw = _encode(Image.new("RGB", (40, 20), (255, 0, 0)), "PNG")
        attachment = prepare_image(raw, "screenshot")
        assert attachment.mime == "image/png"
        assert (attachment.width, attachment.height) == (40, 20)
        assert attachment.source == "screenshot"
        decoded = _decode(attachment.data)
        assert decoded.format == "PNG"
        assert decoded.getpixel((0, 0)) == (255, 0, 0)

    def test_jpeg_input_reencoded(self) -> None:
        raw = _encode(Image.new("RGB", (30, 30), (0, 128, 0)), "JPEG")
        attachment = prepare_image(raw, "photo.jpg")
        assert attachment.mime == "image/png"
        assert (attachment.width, attachment.height) == (30, 30)

    def test_gif_with_transparency_keeps_alpha(self) -> None:
        image = Image.new("P", (8, 8), 0)
        image.putpalette([0, 0, 0, 255, 255, 255] + [0] * 762)
        raw = _encode(image, "GIF", transparency=0)
        attachment = prepare_image(raw, "anim.gif")
        assert attachment.mime == "image/png"
        assert _decode(attachment.data).mode == "RGBA"

    def test_animated_gif_uses_first_frame(self) -> None:
        frames = [Image.new("RGB", (10, 10), c) for c in ((255, 0, 0), (0, 0, 255))]
        buffer = io.BytesIO()
        frames[0].save(buffer, format="GIF", save_all=True, append_images=frames[1:])
        attachment = prepare_image(buffer.getvalue(), "anim.gif")
        assert _decode(attachment.data).convert("RGB").getpixel((5, 5)) == (255, 0, 0)

    def test_downscales_preserving_aspect(self) -> None:
        raw = _encode(Image.new("RGB", (3136, 1000), (10, 20, 30)), "PNG")
        attachment = prepare_image(raw, "wide.png")
        assert attachment.width == MAX_IMAGE_EDGE_PX
        assert attachment.height == 500
        decoded = _decode(attachment.data)
        assert decoded.size == (MAX_IMAGE_EDGE_PX, 500)

    def test_downscales_tall_image(self) -> None:
        raw = _encode(Image.new("RGB", (800, 3200), (1, 2, 3)), "PNG")
        attachment = prepare_image(raw, "tall.png")
        assert (attachment.width, attachment.height) == (392, MAX_IMAGE_EDGE_PX)

    def test_large_noisy_rgb_becomes_jpeg(self) -> None:
        image = Image.frombytes("RGB", (1200, 800), os.urandom(1200 * 800 * 3))
        attachment = prepare_image(_encode(image, "PNG"), "noise.png")
        assert attachment.mime == "image/jpeg"
        assert _decode(attachment.data).format == "JPEG"
        assert (attachment.width, attachment.height) == (1200, 800)

    def test_large_noisy_rgba_stays_png(self) -> None:
        image = Image.frombytes("RGBA", (1000, 700), os.urandom(1000 * 700 * 4))
        attachment = prepare_image(_encode(image, "PNG"), "noise.png")
        assert attachment.mime == "image/png"
        assert len(attachment.data) > _images.JPEG_THRESHOLD_BYTES
        assert _decode(attachment.data).mode == "RGBA"

    def test_la_mode_keeps_alpha(self) -> None:
        raw = _encode(Image.new("LA", (4, 4), (100, 50)), "PNG")
        assert _decode(prepare_image(raw, "gray.png").data).mode == "RGBA"

    def test_garbage_bytes_raise(self) -> None:
        with pytest.raises(ContextError, match="could not be decoded"):
            prepare_image(b"definitely not an image", "junk.png")

    def test_truncated_png_raises(self) -> None:
        raw = _encode(Image.frombytes("RGB", (64, 64), os.urandom(64 * 64 * 3)), "PNG")
        with pytest.raises(ContextError):
            prepare_image(raw[: len(raw) // 2], "cut.png")

    def test_missing_pillow_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setitem(sys.modules, "PIL", None)
        with pytest.raises(ContextError, match="not installed"):
            prepare_image(b"anything", "screenshot")

    def test_oversize_input_raises(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(_images, "MAX_INPUT_BYTES", 10)
        with pytest.raises(ContextError, match="too large"):
            prepare_image(b"x" * 11, "huge.png")


class TestDib:
    def test_rgb_dib_decodes(self) -> None:
        image = Image.new("RGB", (37, 21), (12, 200, 99))
        attachment = prepare_image(_dib_from(image), "screenshot", is_dib=True)
        assert (attachment.width, attachment.height) == (37, 21)
        decoded = _decode(attachment.data)
        assert decoded.mode == "RGB"
        assert decoded.getpixel((3, 3)) == (12, 200, 99)

    def test_rgba_dib_flattened_to_rgb(self) -> None:
        image = Image.new("RGBA", (5, 5), (1, 2, 3, 0))
        attachment = prepare_image(_dib_from(image), "screenshot", is_dib=True)
        assert _decode(attachment.data).mode == "RGB"

    def test_dib_to_bmp_header(self) -> None:
        dib = _dib_from(Image.new("RGB", (4, 4)))
        bmp = dib_to_bmp(dib)
        magic, size, _r1, _r2, offset = struct.unpack_from("<2sIHHI", bmp, 0)
        assert magic == b"BM"
        assert size == len(bmp) == len(dib) + 14
        assert offset == 14 + 40
        assert bmp[14:] == dib

    def test_palette_dib_offset(self) -> None:
        image = Image.new("P", (6, 3), 1)
        image.putpalette([0, 0, 0, 250, 10, 20] + [0] * 762)
        dib = _dib_from(image)
        bit_count = struct.unpack_from("<H", dib, 14)[0]
        assert bit_count == 8
        colors_used = struct.unpack_from("<I", dib, 32)[0]
        _magic, _size, _a, _b, offset = struct.unpack_from("<2sIHHI", dib_to_bmp(dib), 0)
        assert offset == 14 + 40 + (colors_used or 256) * 4
        attachment = prepare_image(dib, "screenshot", is_dib=True)
        assert _decode(attachment.data).getpixel((2, 1)) == (250, 10, 20)

    def test_palette_dib_with_zero_colors_used(self) -> None:
        image = Image.new("P", (4, 2), 1)
        image.putpalette([0, 0, 0, 7, 8, 9] + [0] * 762)
        dib = bytearray(_dib_from(image))
        if struct.unpack_from("<I", dib, 32)[0] not in (0, 256):
            pytest.skip("Pillow wrote a reduced palette")
        struct.pack_into("<I", dib, 32, 0)
        _magic, _size, _a, _b, offset = struct.unpack_from("<2sIHHI", dib_to_bmp(bytes(dib)), 0)
        assert offset == 14 + 40 + 256 * 4
        attachment = prepare_image(bytes(dib), "screenshot", is_dib=True)
        assert _decode(attachment.data).getpixel((0, 0)) == (7, 8, 9)

    def test_bitfields_dib_offset_includes_masks(self) -> None:
        width, height = 2, 1
        header = struct.pack(
            "<IiiHHIIiiII", 40, width, height, 1, 32, 3, width * height * 4, 0, 0, 0, 0
        )
        masks = struct.pack("<III", 0x00FF0000, 0x0000FF00, 0x000000FF)
        pixels = struct.pack("<II", 0x00FF0000, 0x000000FF)
        dib = header + masks + pixels
        _magic, _size, _a, _b, offset = struct.unpack_from("<2sIHHI", dib_to_bmp(dib), 0)
        assert offset == 14 + 40 + 12
        decoded = _decode(prepare_image(dib, "screenshot", is_dib=True).data)
        assert decoded.getpixel((0, 0)) == (255, 0, 0)
        assert decoded.getpixel((1, 0)) == (0, 0, 255)

    def test_truncated_header_raises(self) -> None:
        with pytest.raises(ContextError, match="truncated"):
            dib_to_bmp(b"\x28\x00\x00\x00")
        with pytest.raises(ContextError):
            prepare_image(b"\x28" * 10, "screenshot", is_dib=True)

    def test_decompression_bomb_dib_raises_context_error(self) -> None:
        with pytest.raises(ContextError, match="could not be decoded"):
            prepare_image(_bomb_dib(), "screenshot", is_dib=True)

    def test_truncated_pixels_raise(self) -> None:
        dib = _dib_from(Image.frombytes("RGB", (50, 50), os.urandom(50 * 50 * 3)))
        with pytest.raises(ContextError):
            prepare_image(dib[:200], "screenshot", is_dib=True)
