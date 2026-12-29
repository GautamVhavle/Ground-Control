#!/usr/bin/env python3
"""Build the Ground Control Rive motion project from the VectorCraft SVG."""

from __future__ import annotations

import re
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SVG = ROOT / "assets/brand/ground-control-logo.svg"
PROJECT = ROOT / "assets/brand/rive-ground-control"


def _object(object_id: str, properties: list[str]) -> str:
    return f'''            <KeyedObject objectId="{object_id}">
{chr(10).join(properties)}
            </KeyedObject>'''


def _double(prop: str, frames: list[tuple[int, float]]) -> str:
    rows = [
        f'                    <KeyFrameDouble value="{value}" frame="{frame}" '
        'interpolationType="cubic"><CubicEaseInterpolator x1="0.42" y1="0" '
        'x2="0.58" y2="1"/></KeyFrameDouble>'
        for frame, value in frames
    ]
    return (
        f'                <KeyedProperty property="{prop}">\n'
        + "\n".join(rows)
        + "\n                </KeyedProperty>"
    )


def _assign_ids(text: str) -> tuple[str, list[tuple[str, str]]]:
    """Give stable IDs to the Content node and the 18 visible face strokes."""
    content = '<Node x="3.53104" y="3.53104" scaleX="0.993103" scaleY="0.993103" name="Content">'
    if content not in text:
        raise SystemExit("Missing imported Rive Content node")
    text = text.replace(
        content,
        '<Node x="3.53104" y="3.53104" scaleX="0.993103" scaleY="0.993103" name="Content" id="0:1000">',
        1,
    )

    layer_start = text.index('<Node name="Layer_1">')
    layer_end = text.index('<Node name="Group">', layer_start)
    layer = text[layer_start:layer_end]
    openings = list(re.finditer(r'<Shape x="[^"]+" y="[^"]+" name="[^"]+">', layer))
    if len(openings) != 18:
        raise SystemExit(
            f"Expected 18 face stroke layers in Rive import, found {len(openings)}"
        )

    assigned: list[tuple[str, str]] = []
    cursor = 0
    output: list[str] = []
    for index, match in enumerate(openings, start=1):
        object_id = f"0:{1000 + index}"
        opening = match.group(0).replace(' name="', f' id="{object_id}" name="', 1)
        x = re.search(r'x="([^"]+)"', match.group(0))
        y = re.search(r'y="([^"]+)"', match.group(0))
        assigned.append(
            (object_id, f"{x.group(1) if x else ''},{y.group(1) if y else ''}")
        )
        output.append(layer[cursor : match.start()])
        output.append(opening)
        cursor = match.end()
    output.append(layer[cursor:])
    return text[:layer_start] + "".join(output) + text[layer_end:], assigned


def _objects() -> list[str]:
    """Animate the face as one breathing character with a blink and moving arrow."""
    objects = [
        _object(
            "0:1000",
            [
                _double("scaleX", [(0, 0.992), (60, 1.006), (120, 0.992)]),
                _double("scaleY", [(0, 0.992), (60, 1.006), (120, 0.992)]),
                _double("rotation", [(0, -0.006), (60, 0.006), (120, -0.006)]),
            ],
        )
    ]
    for layer_index in range(3):
        base = 1001 + layer_index * 6
        ids = [f"0:{base + offset}" for offset in range(6)]
        for object_id in (ids[2], ids[3]):
            objects.append(
                _object(
                    object_id,
                    [
                        _double(
                            "scaleY", [(0, 1), (80, 1), (86, 0.16), (94, 1), (120, 1)]
                        ),
                    ],
                )
            )
        objects.append(
            _object(
                ids[0],
                [
                    _double(
                        "scaleX",
                        [
                            (0, 0.86),
                            (24, 1.08),
                            (48, 0.94),
                            (78, 1.04),
                            (102, 0.9),
                            (120, 0.86),
                        ],
                    ),
                    _double(
                        "scaleY",
                        [
                            (0, 0.92),
                            (24, 1.04),
                            (48, 0.96),
                            (78, 1.02),
                            (102, 0.94),
                            (120, 0.92),
                        ],
                    ),
                ],
            )
        )
        objects.append(
            _object(
                ids[1],
                [
                    _double(
                        "scaleX",
                        [
                            (0, 0.92),
                            (24, 1.05),
                            (48, 0.96),
                            (78, 1.035),
                            (102, 0.95),
                            (120, 0.92),
                        ],
                    ),
                ],
            )
        )
        objects.append(
            _object(
                ids[4],
                [
                    _double("scaleX", [(0, 0.985), (60, 1.012), (120, 0.985)]),
                ],
            )
        )
        stem_y = 382 if layer_index == 0 else 389 if layer_index == 1 else 400
        objects.append(
            _object(
                ids[5],
                [
                    _double(
                        "y",
                        [
                            (0, stem_y),
                            (30, stem_y - 4),
                            (62, stem_y + 1),
                            (92, stem_y - 3),
                            (120, stem_y),
                        ],
                    ),
                ],
            )
        )
    return objects


def main() -> int:
    rive = shutil.which("rive") or "/opt/homebrew/bin/rive"
    PROJECT.mkdir(parents=True, exist_ok=True)
    (PROJECT / "build").mkdir(exist_ok=True)
    subprocess.run(
        [
            rive,
            "svg",
            str(SVG),
            f"--out={PROJECT / 'scene.rml'}",
            "--artboard=Ground Control",
            "--size=1024x1024",
            "--force",
        ],
        check=True,
    )
    text, assigned = _assign_ids((PROJECT / "scene.rml").read_text(encoding="utf-8"))
    objects = _objects()
    animation = f"""        <StateMachine name="Alive" id="0:2000">
            <StateMachineLayer name="Loop" id="0:2001">
                <AnyState x="200" y="-120"/>
                <ExitState x="400" y="-120"/>
                <EntryState x="60" y="-40"><StateTransition stateToId="0:2003"/></EntryState>
                <AnimationState x="200" y="40" animationId="0:2002" id="0:2003"/>
            </StateMachineLayer>
        </StateMachine>
        <LinearAnimation duration="120" loopValue="loop" name="Alive" id="0:2002" fps="60">
{chr(10).join(objects)}
        </LinearAnimation>
"""
    text = text.replace("    </Artboard>", animation + "    </Artboard>")
    text = text.replace(
        '<Artboard width="1024" height="1024" name="Ground Control" id="0:1">',
        '<Artboard defaultStateMachineId="0:2000" width="1024" height="1024" name="Ground Control" id="0:1">',
    )
    (PROJECT / "scene.rml").write_text(text, encoding="utf-8")
    (PROJECT / "rive.yaml").write_text(
        "name: ground-control-logo\nmain: Ground Control\nlogs:\n  file: build/rive.log\n  problems: build/problems.log\n",
        encoding="utf-8",
    )
    (PROJECT / ".gitignore").write_text("build/\n", encoding="utf-8")

    subprocess.run([rive, str(PROJECT), "--verify"], check=True)
    subprocess.run(
        [
            rive,
            str(PROJECT),
            f"--screenshot={PROJECT / 'ground-control-logo-preview.png'}",
            "--advance=36",
        ],
        check=True,
    )
    frames = PROJECT / "build/frames"
    shutil.rmtree(frames, ignore_errors=True)
    frames.mkdir(parents=True)
    for index in range(24):
        subprocess.run(
            [
                rive,
                str(PROJECT),
                f"--screenshot={frames / f'frame-{index:03d}.png'}",
                f"--advance={index * 5}",
            ],
            check=True,
            stdout=subprocess.DEVNULL,
        )
    ffmpeg = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
    subprocess.run(
        [
            ffmpeg,
            "-y",
            "-framerate",
            "24",
            "-i",
            str(frames / "frame-%03d.png"),
            "-vf",
            "scale=256:-1:flags=lanczos,split[a][b];[a]palettegen[p];[b][p]paletteuse",
            str(PROJECT / "ground-control-logo-alive.gif"),
        ],
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    print(f"Built Ground Control Rive motion project in {PROJECT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
