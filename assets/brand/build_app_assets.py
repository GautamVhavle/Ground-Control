#!/usr/bin/env python3
"""Derive Ground Control app, installer and web assets from the VectorCraft master.

Reads `assets/brand/ground-control-logo-1024.png` (built by `build_ground_control.py`) and
writes the Tauri icon set (PNG/ICO/ICNS/tiles), Windows installer banners,
desktop/landing/README logos and the Open Graph card. Requires Pillow.

Usage:
    python3 assets/brand/build_app_assets.py
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
BRAND = ROOT / "assets" / "brand"
MASTER = BRAND / "ground-control-logo-1024.png"
RIVE_ANIMATION = BRAND / "rive-ground-control" / "ground-control-logo-alive.gif"

TAURI_ICONS = ROOT / "apps" / "desktop" / "src-tauri" / "icons"
DESKTOP_PUBLIC = ROOT / "apps" / "desktop" / "public"
LANDING_PUBLIC = ROOT / "landing-page" / "public"
README_ASSETS = ROOT / "assets" / "readme"
APP_SCREENSHOT = README_ASSETS / "ground-control-macos-window.png"

# Palette used on generated banners/OG cards.
BG_TOP = (16, 25, 45)
BG_BOTTOM = (4, 6, 12)
TEXT_PRIMARY = (248, 250, 252)
TEXT_MUTED = (148, 163, 184)
ACCENT_BLUE = (59, 130, 246)
ACCENT_CYAN = (46, 230, 200)

FONT_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "C:/Windows/Fonts/arialbd.ttf",
)
FONT_REGULAR_CANDIDATES = (
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "/System/Library/Fonts/HelveticaNeue.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/arial.ttf",
)


def _load_font(
    size: int, bold: bool = True
) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    for candidate in FONT_CANDIDATES if bold else FONT_REGULAR_CANDIDATES:
        if Path(candidate).exists():
            try:
                return ImageFont.truetype(candidate, size)
            except OSError:
                continue
    return ImageFont.load_default()


def _display_font(size: int, weight: str = "Semibold") -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    """Load San Francisco with an explicit optical weight when available."""
    sf_path = Path("/System/Library/Fonts/SFNS.ttf")
    if sf_path.is_file():
        try:
            font = ImageFont.truetype(str(sf_path), size)
            font.set_variation_by_name(weight)
            return font
        except (OSError, ValueError):
            pass
    return _load_font(size, bold=weight not in {"Regular", "Medium"})


def _vertical_gradient(
    size: tuple[int, int], top: tuple[int, int, int], bottom: tuple[int, int, int]
) -> Image.Image:
    width, height = size
    image = Image.new("RGB", size, top)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        t = y / max(1, height - 1)
        color = tuple(round(top[i] + (bottom[i] - top[i]) * t) for i in range(3))
        draw.line([(0, y), (width, y)], fill=color)
    return image


def _add_glow(
    image: Image.Image,
    center: tuple[int, int],
    radius: int,
    color: tuple[int, int, int],
    strength: int = 110,
) -> None:
    glow = Image.new("RGBA", image.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    cx, cy = center
    for step in range(8, 0, -1):
        r = int(radius * step / 8)
        alpha = int(strength * (1 - step / 9) ** 1.6)
        gd.ellipse((cx - r, cy - r * 0.85, cx + r, cy + r * 0.85), fill=(*color, alpha))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=max(6, radius // 4)))
    image.alpha_composite(glow) if image.mode == "RGBA" else image.paste(
        Image.alpha_composite(image.convert("RGBA"), glow).convert("RGB")
    )


def _gradient_text_mask(size: tuple[int, int]) -> Image.Image:
    return Image.new("L", size, 0)


def _tracked_text(
    draw: ImageDraw.ImageDraw,
    xy: tuple[float, float],
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int] | tuple[int, int, int],
    tracking: float = 0.0,
    anchor: str = "lm",
) -> float:
    """Draw text with letter spacing; anchor 'lm' (left-middle) or 'mm' (centre-middle)."""
    widths = [draw.textlength(ch, font=font) for ch in text]
    total = sum(widths) + tracking * max(0, len(text) - 1)
    x, y = xy
    if anchor == "mm":
        x -= total / 2
    for ch, width in zip(text, widths):
        draw.text((x, y), ch, font=font, fill=fill, anchor="lm")
        x += width + tracking
    return total


def _branded_background(size: tuple[int, int]) -> Image.Image:
    image = _vertical_gradient(size, BG_TOP, BG_BOTTOM).convert("RGBA")
    _add_glow(
        image,
        (size[0] // 2, int(size[1] * 0.42)),
        int(max(size) * 0.55),
        ACCENT_BLUE,
        95,
    )
    return image


def _paste_logo(canvas: Image.Image, logo: Image.Image, size: int) -> Image.Image:
    tile = logo.resize((size, size), Image.LANCZOS)
    canvas.alpha_composite(tile)
    return tile


def _accent_bar(draw: ImageDraw.ImageDraw, box: tuple[int, int, int, int]) -> None:
    x0, y0, x1, y1 = box
    width = max(1, x1 - x0)
    for x in range(x0, x1):
        t = (x - x0) / width
        color = tuple(
            round(ACCENT_BLUE[i] + (ACCENT_CYAN[i] - ACCENT_BLUE[i]) * t)
            for i in range(3)
        )
        draw.line([(x, y0), (x, y1)], fill=color)


def _save_banner(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.convert("RGB").save(path, format="BMP")


def build_installer_banners(logo: Image.Image) -> None:
    # MSI top banner (493 x 58)
    banner = _vertical_gradient((493, 58), (14, 22, 40), (5, 7, 13)).convert("RGBA")
    _add_glow(banner, (44, 29), 90, ACCENT_BLUE, 120)
    draw = ImageDraw.Draw(banner)
    _paste_logo(banner, logo, 46)
    _tracked_text(
        draw, (70, 27), "Ground Control", _load_font(21), TEXT_PRIMARY, tracking=1.6
    )
    _tracked_text(
        draw,
        (252, 30),
        "LOCAL-FIRST AI DICTATION",
        _load_font(10, bold=False),
        TEXT_MUTED,
        tracking=1.4,
    )
    _accent_bar(draw, (0, 55, 493, 58))
    _save_banner(banner, TAURI_ICONS / "msi-banner.bmp")

    # MSI welcome/finish dialog banner (493 x 312)
    dialog = _branded_background((493, 312))
    dialog = _vertical_gradient((493, 312), (14, 22, 40), (5, 7, 13)).convert("RGBA")
    _add_glow(dialog, (250, 120), 270, ACCENT_BLUE, 105)
    draw = ImageDraw.Draw(dialog)
    _paste_logo(dialog, logo, 104)
    _tracked_text(
        draw, (151, 42), "Ground Control", _load_font(33), TEXT_PRIMARY, tracking=2.2
    )
    _tracked_text(
        draw,
        (152, 84),
        "Local-first AI dictation & voice assistant",
        _load_font(12, bold=False),
        TEXT_MUTED,
        tracking=0.2,
    )
    for i, line in enumerate(
        (
            "Speech recognition, voice and history stay on your PC.",
            "No telemetry. No account. Works offline.",
            "Open source under the MIT license.",
        )
    ):
        y = 142 + i * 22
        ImageDraw.Draw(dialog).ellipse(
            (40, y - 3, 46, y + 3), fill=ACCENT_CYAN if i == 2 else ACCENT_BLUE
        )
        _tracked_text(
            ImageDraw.Draw(dialog),
            (58, y),
            line,
            _load_font(12, bold=False),
            TEXT_PRIMARY if i == 0 else TEXT_MUTED,
            tracking=0.1,
        )
    _accent_bar(ImageDraw.Draw(dialog), (0, 309, 493, 312))
    _save_banner(dialog, TAURI_ICONS / "msi-dialog.bmp")

    # Legacy NSIS header (150 x 57)
    header = _vertical_gradient((150, 57), (14, 22, 40), (5, 7, 13)).convert("RGBA")
    _add_glow(header, (28, 28), 60, ACCENT_BLUE, 115)
    draw = ImageDraw.Draw(header)
    _paste_logo(header, logo, 40)
    _tracked_text(
        draw, (48, 22), "Ground Control", _load_font(13), TEXT_PRIMARY, tracking=0.8
    )
    _tracked_text(
        draw,
        (48, 37),
        "AI DICTATION",
        _load_font(7, bold=False),
        TEXT_MUTED,
        tracking=1.2,
    )
    _accent_bar(draw, (0, 54, 150, 57))
    _save_banner(header, TAURI_ICONS / "nsis-header.bmp")

    # Legacy NSIS sidebar (164 x 314)
    sidebar = _vertical_gradient((164, 314), (12, 19, 35), (4, 6, 12)).convert("RGBA")
    _add_glow(sidebar, (82, 110), 150, ACCENT_BLUE, 120)
    draw = ImageDraw.Draw(sidebar)
    _paste_logo(sidebar, logo, 104)
    _tracked_text(
        draw,
        (82, 190),
        "Ground Control",
        _load_font(18),
        TEXT_PRIMARY,
        tracking=1.6,
        anchor="mm",
    )
    _tracked_text(
        draw,
        (82, 214),
        "LOCAL-FIRST AI",
        _load_font(9, bold=False),
        TEXT_MUTED,
        tracking=1.6,
        anchor="mm",
    )
    _tracked_text(
        draw,
        (82, 228),
        "DICTATION & VOICE",
        _load_font(9, bold=False),
        TEXT_MUTED,
        tracking=1.2,
        anchor="mm",
    )
    _accent_bar(draw, (0, 311, 164, 314))
    _save_banner(sidebar, TAURI_ICONS / "nsis-sidebar.bmp")


def build_og_image(logo: Image.Image) -> None:
    width, height = 1200, 630
    image = _vertical_gradient((width, height), (12, 14, 23), (4, 5, 9)).convert("RGBA")
    _add_glow(image, (600, 496), 560, (43, 110, 255), 108)
    _add_glow(image, (930, 520), 350, (111, 72, 238), 76)
    _add_glow(image, (248, 500), 300, (28, 185, 215), 34)

    vignette = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    vd = ImageDraw.Draw(vignette)
    for y in range(height):
        alpha = int(105 * abs((y / (height - 1)) - 0.42) ** 1.55)
        vd.line([(0, y), (width, y)], fill=(0, 0, 0, alpha))
    image = Image.alpha_composite(image, vignette)

    draw = ImageDraw.Draw(image)
    wordmark_font = _display_font(43, "Semibold")
    wordmark = "Ground Control"
    wordmark_width = draw.textlength(wordmark, font=wordmark_font)
    lockup_width = 96 + 20 + wordmark_width
    lockup_x = round((width - lockup_width) / 2)
    tile = logo.resize((96, 96), Image.LANCZOS)
    image.alpha_composite(tile, (lockup_x, 46))
    draw = ImageDraw.Draw(image)
    draw.text((lockup_x + 116, 93), wordmark, font=wordmark_font, fill=TEXT_PRIMARY, anchor="lm")

    eyebrow = "MACOS 12+   ·   APPLE SILICON"
    eyebrow_font = _display_font(12, "Semibold")
    eyebrow_width = sum(draw.textlength(ch, font=eyebrow_font) for ch in eyebrow) + 1.7 * (len(eyebrow) - 1)
    _tracked_text(draw, ((width - eyebrow_width) / 2, 166), eyebrow, eyebrow_font, (111, 205, 255), tracking=1.7)

    headline = _display_font(54, "Bold")
    headline_text = "Speak. It types. Ask. It answers."
    headline_width = draw.textlength(headline_text, font=headline)
    headline_x = round((width - headline_width) / 2)
    mask = Image.new("L", (width, 82), 0)
    ImageDraw.Draw(mask).text((headline_x, 0), headline_text, font=headline, fill=255, anchor="la")
    gradient = Image.new("RGBA", (width, 82), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gradient)
    for x in range(headline_x, min(width, headline_x + int(headline_width) + 8)):
        t = max(0.0, min(1.0, (x - headline_x) / max(1, headline_width)))
        gd.line([(x, 0), (x, 82)], fill=(round(248 - 15 * t), round(250 - 9 * t), 255, 255))
    image.paste(gradient, (0, 204), mask)
    draw = ImageDraw.Draw(image)

    subtitle = "Private, local-first AI for Apple silicon. Windows support is coming soon."
    subtitle_font = _display_font(19, "Regular")
    subtitle_width = draw.textlength(subtitle, font=subtitle_font)
    draw.text(((width - subtitle_width) / 2, 286), subtitle, font=subtitle_font, fill=(169, 178, 200), anchor="la")

    if APP_SCREENSHOT.is_file():
        app = Image.open(APP_SCREENSHOT).convert("RGBA")
        bbox = app.getbbox()
        if bbox:
            app = app.crop(bbox)
        app_width = 760
        app = app.resize((app_width, round(app_width * app.height / app.width)), Image.LANCZOS)
        app_x, app_y = round((width - app_width) / 2), 344
        halo = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        ImageDraw.Draw(halo).rounded_rectangle(
            (app_x + 30, app_y + 30, app_x + app_width - 30, height + 40),
            radius=42,
            fill=(42, 112, 255, 115),
        )
        halo = halo.filter(ImageFilter.GaussianBlur(48))
        image = Image.alpha_composite(image, halo)
        layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
        layer.paste(app, (app_x, app_y), app)
        image = Image.alpha_composite(image, layer)

    out = LANDING_PUBLIC / "og-image.png"
    image.convert("RGB").save(out, "PNG", optimize=True)
    brand_copy = BRAND / "og-image.png"
    shutil.copyfile(out, brand_copy)


def build_icns(logo: Image.Image) -> None:
    if not shutil.which("iconutil"):
        print("iconutil not available; skipping icon.icns")
        return
    with tempfile.TemporaryDirectory() as tmp:
        iconset = Path(tmp) / "groundcontrol.iconset"
        iconset.mkdir()
        for size, scale in (
            (16, 1),
            (16, 2),
            (32, 1),
            (32, 2),
            (128, 1),
            (128, 2),
            (256, 1),
            (256, 2),
            (512, 1),
            (512, 2),
        ):
            pixel = size * scale
            suffix = "@2x" if scale == 2 else ""
            logo.resize((pixel, pixel), Image.LANCZOS).save(
                iconset / f"icon_{size}x{size}{suffix}.png"
            )
        subprocess.run(
            [
                "iconutil",
                "-c",
                "icns",
                str(iconset),
                "-o",
                str(TAURI_ICONS / "icon.icns"),
            ],
            check=True,
        )


def main() -> int:
    if not MASTER.exists():
        raise SystemExit(
            f"Missing master logo {MASTER}. Run build_ground_control.py first."
        )
    logo = Image.open(MASTER).convert("RGBA")

    # README / docs
    README_ASSETS.mkdir(parents=True, exist_ok=True)
    logo.resize((256, 256), Image.LANCZOS).save(
        README_ASSETS / "logo.png", optimize=True
    )
    logo.resize((1000, 1000), Image.LANCZOS).save(
        ROOT / "assets" / "groundcontrol.png", optimize=True
    )

    # Desktop public assets (vector source + 256 px WebP for the 120 px overlay at 2x DPI)
    DESKTOP_PUBLIC.mkdir(parents=True, exist_ok=True)
    logo.resize((256, 256), Image.LANCZOS).save(
        DESKTOP_PUBLIC / "ground-control-logo-256.webp", "WEBP", quality=94, method=6
    )
    logo.save(DESKTOP_PUBLIC / "ground-control-logo-256.png", optimize=True)
    shutil.copyfile(
        BRAND / "ground-control-logo.svg", DESKTOP_PUBLIC / "ground-control-logo.svg"
    )
    shutil.copyfile(
        BRAND / "ground-control-mark-light.svg",
        DESKTOP_PUBLIC / "ground-control-mark.svg",
    )
    if RIVE_ANIMATION.is_file():
        LANDING_PUBLIC.mkdir(parents=True, exist_ok=True)
        README_ASSETS.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(
            RIVE_ANIMATION, DESKTOP_PUBLIC / "ground-control-logo-alive.gif"
        )
        shutil.copyfile(
            RIVE_ANIMATION, LANDING_PUBLIC / "ground-control-logo-alive.gif"
        )
        shutil.copyfile(RIVE_ANIMATION, README_ASSETS / "logo-animation.gif")

    # Landing page
    LANDING_PUBLIC.mkdir(parents=True, exist_ok=True)
    logo.resize((1024, 1024), Image.LANCZOS).save(
        LANDING_PUBLIC / "logo.png", optimize=True
    )
    shutil.copyfile(BRAND / "ground-control-logo.svg", LANDING_PUBLIC / "favicon.svg")
    shutil.copyfile(BRAND / "ground-control-logo.svg", LANDING_PUBLIC / "logo.svg")
    build_og_image(logo)

    # Tauri icon set
    TAURI_ICONS.mkdir(parents=True, exist_ok=True)
    shutil.copy2(
        BRAND / "ground-control-tray-template.png",
        TAURI_ICONS / "tray-template.png",
    )
    for size in (32, 64, 128, 256, 512):
        logo.resize((size, size), Image.LANCZOS).save(
            TAURI_ICONS / f"{size}x{size}.png", optimize=True
        )
    logo.resize((256, 256), Image.LANCZOS).save(
        TAURI_ICONS / "128x128@2x.png", optimize=True
    )
    logo.resize((512, 512), Image.LANCZOS).save(TAURI_ICONS / "icon.png", optimize=True)
    logo.save(
        TAURI_ICONS / "icon.ico",
        format="ICO",
        sizes=[
            (16, 16),
            (24, 24),
            (32, 32),
            (48, 48),
            (64, 64),
            (128, 128),
            (256, 256),
        ],
    )
    build_icns(logo)
    for name, size in (
        ("Square30x30Logo.png", 30),
        ("Square44x44Logo.png", 44),
        ("Square71x71Logo.png", 71),
        ("Square89x89Logo.png", 89),
        ("Square107x107Logo.png", 107),
        ("Square142x142Logo.png", 142),
        ("Square150x150Logo.png", 150),
        ("Square284x284Logo.png", 284),
        ("Square310x310Logo.png", 310),
        ("StoreLogo.png", 50),
    ):
        logo.resize((size, size), Image.LANCZOS).save(TAURI_ICONS / name, optimize=True)

    build_installer_banners(logo)
    print("Built Ground Control app assets.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
