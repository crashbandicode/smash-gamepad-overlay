# Skin assets: provenance

The two textured skins are the project's own art, by crashbandicode, under the project's licence (MIT). They are
the art v0.4.0 drew. Nothing was redrawn: each atlas here is that art scaled once, offline, to the pixels the
overlay draws it at.

| File | What it is | Made by |
| --- | --- | --- |
| `switch_pro.json` | The Switch-style skin's v0.4.0 geometry: each control's image, centre, size and stick travel in the skin's own units, its root scale, a released button's opacity and a pressed one's scale; which buttons keep a released pane of their own | from the v0.4.0 element table (`tools/tests/fixtures/skin_pre_0_5.rs`) |
| `switch_pro.vec.json` | The Switch-style skin as flat vector shapes in each original picture's own pixels: fills, exact circles and the letters A, B, X, Y as centre-line strokes | `tools/vec_trace.py` and `tools/vec_glyphs.py` from the original images |
| `gamecube.vec.json` | The GameCube-style skin as vector shapes: fills, and for its lit tubes and buttons a base colour with shade bands and an even drift | `tools/vec_trace.py` (`VEC_CLUSTER=60 VEC_SHADE=1`) from the original images |
| `gamecube.json` | The same for the GameCube-style skin | from the v0.4.0 element table |
| `switch_pro-1080.png`, `switch_pro-720.png` | Switch-style atlas for P1's HUD part, 1080p and 720p output | `tools/crisp_skin.py build` |
| `switch_pro-compact-1080.png`, `switch_pro-compact-720.png` | Switch-style atlas for the five-to-eight-player HUD part | `tools/crisp_skin.py build` |
| `gamecube-1080.png`, `gamecube-720.png` | GameCube-style atlas for P1's HUD part | `tools/crisp_skin.py build` |
| `gamecube-compact-1080.png`, `gamecube-compact-720.png` | GameCube-style atlas for the five-to-eight-player HUD part | `tools/crisp_skin.py build` |
| `switch_pro-1080.atlas.json`, `switch_pro-720.atlas.json`, `switch_pro-compact-1080.atlas.json`, `switch_pro-compact-720.atlas.json` | Each pane's rectangle in its atlas | `tools/crisp_skin.py build` |
| `gamecube-1080.atlas.json`, `gamecube-720.atlas.json`, `gamecube-compact-1080.atlas.json`, `gamecube-compact-720.atlas.json` | Each pane's rectangle in its atlas | `tools/crisp_skin.py build` |
| `sgpo-skins.bin` | The skin blob with its pixels: panes, materials, texture headers, zlib pixels. The tests compare what the plugin draws with it; it is not embedded | `tools/crisp_skin.py build` from the atlases |
| `sgpo-skins-vec.bin` | The same blob without pixel data: what the plugin embeds | `tools/crisp_skin.py build` |
| `sgpo-skins.vec` | What the plugin draws the pixels from: every set's outlines placed on its pixel grid, with colours, shade and the pane list (`tools/vec_program.py`) | `tools/crisp_skin.py build` from the `.vec.json` files |

## How the atlases are made

`tools/crisp_skin.py` takes each original image at full resolution (the Switch pad is 1280 x 968) and resamples
it with a Lanczos filter, in linear light with premultiplied alpha, straight into the rectangle v0.4.0 drew it
in, for each HUD size and output height. The pad's picture carries the released look of most buttons (their
image at 70/255, as v0.4.0 blended it); a pressed button's sprite is computed so that, drawn over the pad, it
gives v0.4.0's pressed look (the image at full opacity and 1.05 of its size). `python3 tools/crisp_skin.py
report` prints how far each state is from that look.

The full-resolution originals are not in the repository, as the skin blob built from them never was up to
v0.4.0. `SGPO_ORIGINAL_SKINS` names their folder (`<source>/<image>.png`); with it, `crisp_skin.py check` and
`tools/tests/test_faithful_skin.py` compare the committed atlases with a fresh resampling.

Rendered with Pillow 12.1.1.
