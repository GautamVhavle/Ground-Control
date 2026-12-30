"""Build the wide README hero used at the top of the Ground Control repository."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
LOGO = ROOT / "assets" / "brand" / "ground-control-logo-1024.png"
OUTPUT = ROOT / "assets" / "readme" / "hero.png"
SYSTEM_FONT = Path("/System/Library/Fonts/SFNS.ttf")


def font(size: int, weight: int) -> ImageFont.FreeTypeFont:
    face = ImageFont.truetype(str(SYSTEM_FONT), size)
    face.set_variation_by_axes([100, min(96, size), 0, weight])
    return face


def glow(mask: Image.Image, color: tuple[int, int, int], strength: float) -> Image.Image:
    alpha = mask.filter(ImageFilter.GaussianBlur(110))
    layer = Image.new("RGBA", mask.size, (*color, 0))
    layer.putalpha(alpha.point(lambda value: int(value * strength)))
    return layer


def build() -> Path:
    width, height = 1600, 520
    y = np.linspace(0.0, 1.0, height)[:, None]
    top = np.array([7, 8, 14], dtype=np.float32)
    bottom = np.array([14, 13, 27], dtype=np.float32)
    rows = (top + (bottom - top) * y).astype(np.uint8)
    background = np.repeat(rows[:, None, :], width, axis=1)
    canvas = Image.fromarray(background, "RGB").convert("RGBA")

    glow_mask = Image.new("L", (width, height), 0)
    draw_mask = ImageDraw.Draw(glow_mask)
    draw_mask.ellipse((1030, -220, 1740, 420), fill=255)
    canvas = Image.alpha_composite(canvas, glow(glow_mask, (116, 82, 255), 0.34))
    glow_mask = Image.new("L", (width, height), 0)
    draw_mask = ImageDraw.Draw(glow_mask)
    draw_mask.ellipse((40, 250, 760, 900), fill=255)
    canvas = Image.alpha_composite(canvas, glow(glow_mask, (42, 128, 255), 0.24))

    glass = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    gdraw = ImageDraw.Draw(glass)

    # Soft glass stage behind the mark. Draw translucent fills on their own layer so
    # ImageDraw alpha-composites them instead of replacing the dark background.
    gdraw.rounded_rectangle((88, 104, 408, 424), radius=76, fill=(255, 255, 255, 13))
    gdraw.rounded_rectangle(
        (88, 104, 408, 424),
        radius=76,
        outline=(255, 255, 255, 34),
        width=2,
    )

    x = 462
    eyebrow = "LOCAL-FIRST VOICE FOR MAC"
    chips = [
        ("HOLD OPTION TO DICTATE", (155, 233, 129)),
        ("PHONON 2.5 ENGLISH", (133, 164, 255)),
        ("PRIVATE ON-DEVICE AI", (198, 159, 255)),
    ]
    chip_x = x
    chip_font = font(20, 620)
    chip_y = 345
    chip_layout: list[tuple[int, int, str, tuple[int, int, int]]] = []
    for label, dot in chips:
        box = chip_font.getbbox(label)
        text_width = box[2] - box[0]
        chip_width = text_width + 62
        gdraw.rounded_rectangle(
            (chip_x, chip_y, chip_x + chip_width, chip_y + 52),
            radius=26,
            fill=(255, 255, 255, 14),
            outline=(255, 255, 255, 36),
            width=1,
        )
        chip_layout.append((chip_x, chip_width, label, dot))
        chip_x += chip_width + 14

    # Five-bar voice meter, still at rest, as a quiet product cue on the right.
    meter = (1398, 128, 1536, 244)
    gdraw.rounded_rectangle(
        meter,
        radius=38,
        fill=(255, 255, 255, 14),
        outline=(255, 255, 255, 34),
        width=2,
    )

    canvas = Image.alpha_composite(canvas, glass)
    draw = ImageDraw.Draw(canvas)
    logo = Image.open(LOGO).convert("RGBA").resize((292, 292), Image.Resampling.LANCZOS)
    canvas.alpha_composite(logo, (102, 118))

    draw.text((x + 2, 95), eyebrow, font=font(23, 620), fill=(160, 171, 255, 255))
    draw.text((x + 1, 136), "Ground Control", font=font(108, 730), fill=(249, 249, 252, 255))
    draw.text(
        (x + 2, 259),
        "Speak naturally. It types, corrects, and answers.",
        font=font(36, 480),
        fill=(181, 184, 205, 255),
    )
    for chip_x, _chip_width, label, dot in chip_layout:
        draw.ellipse((chip_x + 20, chip_y + 20, chip_x + 32, chip_y + 32), fill=dot)
        draw.text(
            (chip_x + 44, chip_y + 14),
            label,
            font=chip_font,
            fill=(228, 230, 241, 255),
        )

    heights = [30, 62, 44, 76, 34]
    colors = [
        (190, 188, 255, 210),
        (143, 154, 255, 245),
        (116, 157, 255, 245),
        (143, 132, 255, 245),
        (194, 170, 255, 210),
    ]
    center_y = 186
    for index, (bar_height, color) in enumerate(zip(heights, colors, strict=True)):
        bar_x = 1424 + index * 19
        draw.rounded_rectangle(
            (bar_x, center_y - bar_height // 2, bar_x + 9, center_y + bar_height // 2),
            radius=5,
            fill=color,
        )

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    canvas.convert("RGB").save(OUTPUT, format="PNG", optimize=True)
    return OUTPUT


if __name__ == "__main__":
    print(build())
