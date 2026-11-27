# Skin art: provenance

2026-11-27. Everything in this folder is this project's own work, under the project's licence (MIT, `LICENSE`).
No third-party artwork, path data or font was used: the pads and every glyph (letters, arrows, plus, minus, the
house, the capture square) are paths written for these files. There are no logos or brand names in them.

| File | What it is | Made by |
| --- | --- | --- |
| `switch_pro.svg` | The Switch-style pad: released pad, each control lit, stick caps | Drawn as SVG for this project, 2026-11-27 |
| `gamecube.svg` | The GameCube-style pad, neon outlines on a black panel | Drawn as SVG for this project, 2026-11-27 |
| `switch_pro.json` | Each control's box, `ControlId` and stick travel for `switch_pro.svg` | Written with the SVG |
| `gamecube.json` | The same for `gamecube.svg` | Written with the SVG |
| `switch_pro-1080.png` | Atlas for 1080p output | `tools/crisp_skin.py build` from the SVG |
| `switch_pro-720.png` | Atlas for 720p output | `tools/crisp_skin.py build` from the SVG |
| `gamecube-1080.png` | Atlas for 1080p output | `tools/crisp_skin.py build` from the SVG |
| `gamecube-720.png` | Atlas for 720p output | `tools/crisp_skin.py build` from the SVG |
| `switch_pro-1080.atlas.json` | Each pane's rectangle in the atlas | `tools/crisp_skin.py build` |
| `switch_pro-720.atlas.json` | Each pane's rectangle in the atlas | `tools/crisp_skin.py build` |
| `gamecube-1080.atlas.json` | Each pane's rectangle in the atlas | `tools/crisp_skin.py build` |
| `gamecube-720.atlas.json` | Each pane's rectangle in the atlas | `tools/crisp_skin.py build` |
| `switch_pro-compact-1080.png`, `switch_pro-compact-720.png` | Native compact HUD rasters of our original Switch SVG | `tools/crisp_skin.py build` |
| `switch_pro-compact-1080.atlas.json`, `switch_pro-compact-720.atlas.json` | Compact pane rectangles | `tools/crisp_skin.py build` |
| `sgpo-skins.bin` | The skin blob the plugin embeds: panes, materials, texture headers, zlib pixels | `tools/crisp_skin.py build` from the atlases |

The layouts follow the arrangement of controls on the physical pads, which is functional. The earlier skins
(`sgpo_alt_*`, `sgpo_gct_*` panes, v0.3.x to v0.4.0) are not in this folder and are no longer drawn.

Rasterised with librsvg 2.61.3 and cairo 1.18.4 (through `ctypes`) and Pillow 12.1.1 on Ubuntu 26.04.
`python3 tools/crisp_skin.py check` re-renders the SVGs and compares them with the committed atlases; another
librsvg or cairo version may differ in anti-aliased pixels, and the committed atlases are then the reference.
