#!/usr/bin/env python3
"""Build the Ground Control identity with VectorCraft CLI.

The mark evolves the grounding symbol from the supplied reference into a face:
two Control-key style eyes, a central grounding stem, the ground rail and one
straight lower stroke ending in a right-pointing chevron. Dark glass, bevel
highlights and offset shadows give it depth while keeping the silhouette clear
at Dock and menu-bar sizes.

Requires ``vectorcraft-cli`` from Homebrew.
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import tempfile
from pathlib import Path

OUT_DIR = Path(__file__).resolve().parent
PNG_SIZES = (1024, 512, 256, 128, 64, 32)

PATHS = {
    "stem": "M 512 174 L 512 604",
    "ground": "M 160 636 L 864 636",
    "eye_left": "M 194 442 L 278 324 L 362 442",
    "eye_right": "M 662 442 L 746 324 L 830 442",
    "smile": "M 246 842 L 786 842",
    "smile_head": "M 712 768 L 788 842 L 712 916",
}


def _add(cmds: list[dict], command: str, **params: object) -> None:
    cmds.append({"command": command, "params": params})


def _gradient(stops: list[tuple[float, str]], start: list[int], end: list[int]) -> dict:
    return {
        "kind": "linear",
        "stops": [{"offset": offset, "color": color} for offset, color in stops],
        "start": start,
        "end": end,
    }


def _commands(variant: str) -> list[dict]:
    """Return VectorCraft commands for tile, dark-mark, light-mark or tray mark."""
    cmds: list[dict] = []
    _add(
        cmds,
        "file.new",
        name="Ground Control",
        width=1024,
        height=1024,
        units="Pixels",
        colorMode="rgb",
        artboards=1,
    )
    _add(cmds, "artboard.setProps", artboards=[{"index": 0, "name": "Ground Control"}])
    next_id = 2

    if variant == "tile":
        # Deep graphite glass tile with a restrained indigo lift.
        _add(cmds, "shape.rectangle", x=48, y=48, width=928, height=928, radius=224)
        _add(cmds, "paint.setStroke", ids=[next_id], none=True)
        _add(
            cmds,
            "paint.setFill",
            ids=[next_id],
            gradient=_gradient(
                [(0, "#252B3D"), (0.42, "#131824"), (0.76, "#0B0E16"), (1, "#16102A")],
                [120, 64],
                [880, 980],
            ),
        )
        next_id += 1

        # Frosted upper-left light and lower-right violet bounce.
        _add(cmds, "shape.ellipse", x=112, y=74, width=650, height=560)
        _add(cmds, "paint.setStroke", ids=[next_id], none=True)
        _add(
            cmds,
            "paint.setFill",
            ids=[next_id],
            gradient={
                "kind": "radial",
                "stops": [
                    {"offset": 0, "color": "#D8E6FF", "opacity": 0.15},
                    {"offset": 0.58, "color": "#8CB4FF", "opacity": 0.04},
                    {"offset": 1, "color": "#8CB4FF", "opacity": 0},
                ],
                "start": [370, 260],
                "end": [720, 500],
            },
        )
        next_id += 1
        _add(cmds, "shape.ellipse", x=438, y=468, width=502, height=470)
        _add(cmds, "paint.setStroke", ids=[next_id], none=True)
        _add(
            cmds,
            "paint.setFill",
            ids=[next_id],
            gradient={
                "kind": "radial",
                "stops": [
                    {"offset": 0, "color": "#8B6CFF", "opacity": 0.14},
                    {"offset": 0.62, "color": "#6D5BFF", "opacity": 0.035},
                    {"offset": 1, "color": "#6D5BFF", "opacity": 0},
                ],
                "start": [720, 700],
                "end": [950, 940],
            },
        )
        next_id += 1

        # Glass rim and top specular stroke.
        _add(cmds, "shape.rectangle", x=57, y=57, width=910, height=910, radius=215)
        _add(cmds, "paint.setFill", ids=[next_id], none=True)
        _add(
            cmds,
            "paint.setStroke",
            ids=[next_id],
            gradient=_gradient(
                [(0, "#FFFFFF"), (0.43, "#AEC8FF"), (1, "#FFFFFF")],
                [140, 70],
                [900, 970],
            ),
        )
        _add(cmds, "stroke.set", ids=[next_id], weight=5, align="inside")
        next_id += 1

    if variant == "tray":
        # Simpler solid silhouette for 16-18 pt macOS template rendering.
        stroke = 76
        main_stops = [(0, "#000000"), (1, "#000000")]
        shadow_stops = main_stops
        offsets = (0, 0)
        highlight_weight = 0
    elif variant == "mark-dark":
        stroke = 64
        main_stops = [(0, "#172035"), (0.48, "#344769"), (1, "#433A86")]
        shadow_stops = [(0, "#02040A"), (1, "#090B16")]
        offsets = (8, 12)
        highlight_weight = 13
    elif variant == "mark-light":
        stroke = 64
        main_stops = [
            (0, "#FFFFFF"),
            (0.44, "#E6EEFF"),
            (0.74, "#B9CDFF"),
            (1, "#B39AFF"),
        ]
        shadow_stops = [(0, "#03050B"), (1, "#111024")]
        offsets = (8, 12)
        highlight_weight = 16
    else:
        stroke = 62
        main_stops = [
            (0, "#FFFFFF"),
            (0.38, "#EBF2FF"),
            (0.72, "#B9CFFF"),
            (1, "#B39AFF"),
        ]
        shadow_stops = [(0, "#02040A"), (1, "#111024")]
        offsets = (7, 11)
        highlight_weight = 17

    selected = list(PATHS)

    # Offset depth layer first so every face stroke sits above its shadow.
    if offsets != (0, 0):
        for name in selected:
            d = PATHS[name]
            shifted = _shift_path(d, *offsets)
            _add(cmds, "path.create", d=shifted, closed=False)
            _add(cmds, "paint.setFill", ids=[next_id], none=True)
            _add(
                cmds,
                "paint.setStroke",
                ids=[next_id],
                gradient=_gradient(shadow_stops, [180, 180], [860, 900]),
            )
            _add(
                cmds,
                "stroke.set",
                ids=[next_id],
                weight=stroke + 12,
                cap="round",
                join="round",
                align="center",
            )
            next_id += 1

    # Main beveled face.
    for name in selected:
        _add(cmds, "path.create", d=PATHS[name], closed=False)
        _add(cmds, "paint.setFill", ids=[next_id], none=True)
        _add(
            cmds,
            "paint.setStroke",
            ids=[next_id],
            gradient=_gradient(main_stops, [160, 180], [860, 900]),
        )
        _add(
            cmds,
            "stroke.set",
            ids=[next_id],
            weight=stroke,
            cap="round",
            join="round",
            align="center",
        )
        next_id += 1

    # Thin upper-left specular pass gives the tubes a rounded glass edge.
    if highlight_weight:
        for name in selected:
            d = _shift_path(PATHS[name], -5, -7)
            _add(cmds, "path.create", d=d, closed=False)
            _add(cmds, "paint.setFill", ids=[next_id], none=True)
            _add(
                cmds,
                "paint.setStroke",
                ids=[next_id],
                gradient=_gradient(
                    [(0, "#FFFFFF"), (1, "#FFFFFF")], [180, 150], [820, 880]
                ),
            )
            _add(
                cmds,
                "stroke.set",
                ids=[next_id],
                weight=highlight_weight,
                cap="round",
                join="round",
                align="center",
            )
            next_id += 1

    return cmds


def _shift_path(path: str, dx: int, dy: int) -> str:
    """Shift the absolute M/L/Q coordinates used by the Ground Control paths."""
    import re

    def repl(match: re.Match[str]) -> str:
        return f"{match.group(1)} {int(match.group(2)) + dx} {int(match.group(3)) + dy}"

    return re.sub(r"([MLQ])\s+(-?\d+)\s+(-?\d+)", repl, path)


def _find_vc(explicit: str | None) -> str:
    candidates = [
        explicit,
        shutil.which("vectorcraft-cli"),
        "/opt/homebrew/bin/vectorcraft-cli",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return candidate
    raise SystemExit(
        "vectorcraft-cli not found. Install it with `brew install vectorcraft-cli`."
    )


def _run(vc: str, cmds: list[dict], exports: list[Path], width: int | None) -> None:
    with tempfile.TemporaryDirectory() as tmp:
        commands_file = Path(tmp) / "commands.json"
        commands_file.write_text(json.dumps(cmds), encoding="utf-8")
        argv = [vc, "run", "--commands", str(commands_file)]
        for export in exports:
            argv += ["--export", str(export)]
        if width is not None:
            argv += ["--width", str(width)]
        argv += ["--background", "transparent"]
        result = subprocess.run(argv, capture_output=True, text=True)
        if result.returncode != 0:
            raise SystemExit(
                f"VectorCraft failed:\n{result.stdout[-2000:]}\n{result.stderr[-2000:]}"
            )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--vc", default=None)
    args = parser.parse_args()
    vc = _find_vc(args.vc)

    tile = _commands("tile")
    _run(
        vc,
        tile,
        [
            OUT_DIR / "ground-control-logo.vectorcraft",
            OUT_DIR / "ground-control-logo.svg",
        ],
        None,
    )
    for size in PNG_SIZES:
        _run(vc, tile, [OUT_DIR / f"ground-control-logo-{size}.png"], size)

    for variant, stem in (
        ("mark-dark", "ground-control-mark-dark"),
        ("mark-light", "ground-control-mark-light"),
    ):
        cmds = _commands(variant)
        _run(
            vc,
            cmds,
            [
                OUT_DIR / f"{stem}.vectorcraft",
                OUT_DIR / f"{stem}.svg",
                OUT_DIR / f"{stem}-1024.png",
            ],
            None,
        )

    tray = _commands("tray")
    _run(
        vc,
        tray,
        [
            OUT_DIR / "ground-control-tray-template.vectorcraft",
            OUT_DIR / "ground-control-tray-template.svg",
            OUT_DIR / "ground-control-tray-template.png",
        ],
        64,
    )
    print(f"Built Ground Control brand assets in {OUT_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
