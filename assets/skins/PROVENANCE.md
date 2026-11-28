# Skin assets: provenance

The two textured skins are the project's own art, by crashbandicode, under the project's licence (MIT). They are
the art v0.4.0 drew, traced into vector shapes: the same shapes, colours and sizes, with edges and letters put on
whole pixels at each size the overlay draws it at. The vector files are the source; the atlases are rendered from
them at build time.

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
| `sgpo-skins.bin` | The skin blob the plugin embeds: panes, materials, texture headers, zlib pixels | `tools/crisp_skin.py build` from the atlases |

## How the atlases are made

1. **Trace, once per skin.** `tools/vec_trace.py` turns each original image at full resolution (the Switch pad is
   1280 x 968) into flat shapes: outlines to a quarter of a pixel, circles as circles, and for the GameCube-style
   skin a base colour with shade bands and an even drift of colour. `tools/vec_glyphs.py` replaces the traced
   letters A, B, X and Y with stroke letters. The results are the two `.vec.json` files.
2. **Fit, per set.** For each HUD size and output height, `tools/vec_raster.py` lays every picture into the
   rectangle v0.4.0 drew it in and moves its edges onto that size's pixel grid: circles that share a centre get
   whole diameters about one centre, level and upright edges go to pixel boundaries, and a letter whose strokes
   are under a pixel wide becomes a letter of whole pixels.
3. **Render.** `tools/vec_program.py` draws each set's atlas from the fitted shapes, in linear light. The pad's
   picture carries the released look of most buttons (their image at 70/255, as v0.4.0 blended it); a pressed
   button's sprite is computed so that, drawn over the pad, it gives the pressed look (the image at full opacity
   and 1.05 of its size).

`python3 tools/crisp_skin.py build` runs steps 2 and 3 and needs only the files here; `crisp_skin.py check` fails
when a committed atlas differs from what they render. The full-resolution originals are not in the repository, as
the skin blob built from them never was up to v0.4.0. `SGPO_ORIGINAL_SKINS` names their folder
(`<source>/<image>.png`); step 1 needs it, and nothing else does.

Rendered with Pillow 12.1.1.
