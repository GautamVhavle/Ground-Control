# Ground Control brand assets

The Ground Control mark is a face built from the grounding symbol. Two beveled
Control-key eyes sit above a central grounding stem and rail. A straight lower
stroke ends in a matching right-pointing chevron, giving the mark a restrained
smile. The glass tile uses a graphite-to-indigo material with pale blue and
violet highlights so the same identity works on dark surfaces, light surfaces
and the macOS menu bar.

## Sources

| File | Purpose |
| --- | --- |
| `build_ground_control.py` | VectorCraft CLI source for the tile, light and dark marks, and monochrome tray template. |
| `ground-control-logo.vectorcraft` | Editable layered master for the app tile. |
| `ground-control-logo.svg` | Crisp vector export used by the app and website. |
| `ground-control-logo-{1024,512,256,128,64,32}.png` | Raster exports of the full tile. |
| `ground-control-mark-light.*` | Near-white beveled mark for dark backgrounds. |
| `ground-control-mark-dark.*` | Dark indigo beveled mark for light backgrounds. |
| `ground-control-tray-template.*` | Solid black alpha silhouette. macOS template rendering makes it pure white or pure dark to match the menu bar appearance. |
| `ground-control-logo-1024.png` | Canonical raster input for platform icon generation. |

## Motion

`build_ground_control_rive.py` imports the VectorCraft SVG through Rive CLI,
creates the `Alive` state machine and renders the preview and looping GIF.

| File | Purpose |
| --- | --- |
| `rive-ground-control/scene.rml` | Rive scene with breathing motion, eye blink, stem motion and an animated lower arrow. |
| `rive-ground-control/ground-control-logo-preview.png` | Still preview from Rive. |
| `rive-ground-control/ground-control-logo-alive.gif` | Lightweight 256 px looping export used by onboarding and documentation. |

Rive CLI verification is clean with zero errors and zero warnings. The local
CLI can render and verify the project without an account. Publishing a signed
`.riv` requires `rive login`.

## Build

Requirements are `vectorcraft-cli`, `rive`, `ffmpeg`, Python 3 with Pillow,
and macOS `iconutil` for the ICNS file.

```bash
.venv/bin/python assets/brand/build_ground_control.py
.venv/bin/python assets/brand/build_ground_control_rive.py
.venv/bin/python assets/brand/build_app_assets.py
```

`build_app_assets.py` generates the Tauri icon sets, Windows installer art,
desktop and landing assets, README image files and the Open Graph card.
