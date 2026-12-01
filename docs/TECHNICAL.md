{% raw %}
# Technical notes

Moved here from the README on 2026-11-13 and checked against the code at
`a0dc8fc` (v0.3.1).

## Runtime skin config

The plugin reads an optional config at startup and again at each match start
(not every frame), `sd:/ultimate/mods/smash-gamepad-overlay/config.json`
(`src/config.rs`, `src/skin.rs`). The release SD zip ships:

```json
{
  "active_skin": "auto",
  "default_skins": {
    "gamecube": "default_simple_gamecube",
    "switch": "default_simple"
  }
}
```

If the file is missing, unreadable, has no `active_skin` string, or names an
unknown skin, the plugin falls back to `default_simple`.

With `active_skin` set to `auto`, the skin follows P1's controller: a GameCube
controller uses `default_skins.gamecube`, every other style (Pro Controller,
Joy-Con, handheld) `default_skins.switch`. The skin can change during a match
if P1's controller changes. To pin one skin, set `active_skin` to one built-in
name and start a new match.

Built-in skin names:

- `default_simple`: square-pane Switch/Pro/Joy-Con skin (`sgpo_pro_*` panes).
- `default_simple_gamecube`: the same panes with non-GameCube controls omitted.
- `minimal_debug`: an alias for `default_simple`.
- `switch_pro_alt_builtin`: a textured Switch-style pad (`sgpo_p10_*` panes at
  1080p output, `sgpo_p72_*` at 720p).
- `gamecube_tron_builtin`: a textured GameCube-style pad in neon outlines
  (`sgpo_g10_*` and `sgpo_g72_*` panes).

The two textured skins are built into the NRO and merged into the layout at
load ([Textured skins](#textured-skins-drawn-at-their-own-size)).

## Textured skins: drawn at their own size

Since 0.5.0 the two textured skins are drawn one texel per screen pixel, from
pictures made for exactly the size they are drawn at. The art is v0.4.0's,
kept as vector shapes. There are eight sets, one RGBA8 atlas each: two skins,
two HUD sizes (P1's part, and the smaller part the game uses with five to
eight players) and two output heights (1080p docked, 720p handheld). The
layout space is 1920 x 1080 units with its origin at the screen centre, so one
unit is one pixel docked and two thirds of a pixel handheld.

- **Why:** up to v0.4.0 each skin texture was 3 to 13 times larger than the
  area it was drawn in, with one mip level and a bilinear sampler. The Switch
  pad was a 1280 x 968 texture drawn at 0.231 of its size (296 x 223 pixels at
  1080p: 4.33 texels per pixel, 6.49 at 720p); a face button's 100 texels
  landed on 23 pixels. A bilinear sampler reads four texels per pixel, so most
  of each letter's texels were skipped and its edges broke up.
  `python3 tools/skin_scale_check.py` prints the ratio for every pane and
  fails unless each is 1.
- **Why vectors:** a picture resized to the drawn size is no longer broken
  up, but an edge or a letter stroke that falls between two pixels is still
  spread over both. The game's own HUD art has its edges on pixel boundaries.
  So the art is traced into shapes, and the shapes are moved onto the pixel
  grid of each size before they are drawn.
- **Sizes:** v0.4.0's. A set's scale is the HUD part's scale (0.55, or 0.5
  with five to eight players) times the skin's root scale (0.42 Switch, 0.62
  GameCube) times height / 1080. The Switch pad is 295.68 x 222.92 pixels at
  1080p; its sprite is the whole pixels that hold it plus a clear pixel on
  every side, 298 x 226 (272 x 206 with five to eight players), and the
  GameCube pad's is 304 x 108 (276 x 98). Handheld is two thirds of each.
  `tools/tests/test_faithful_skin.py` holds the sizes.
- **Source:** `assets/skins/switch_pro.vec.json` and `gamecube.vec.json`,
  traced from the original art by `tools/vec_trace.py`: flat shapes with
  outlines to a quarter of a pixel, circles as circles, the letters A, B, X
  and Y as strokes, and for the GameCube-style skin a base colour with shade
  bands and an even drift of colour. The full-resolution originals are not in
  the repository and are needed only to trace again (`SGPO_ORIGINAL_SKINS`).
- **Fitting:** `tools/vec_raster.py` places each picture for one set and fits
  it to that set's pixel grid. Circles that share a centre (a button's ring,
  disc and pressed rim) get whole diameters about one centre on the grid.
  Level and upright edges go to pixel boundaries, so a rim is a whole pixel
  wide. A letter whose strokes are under a pixel wide becomes a letter of
  whole pixels, and the letter in the pad's picture takes the same pixels as
  the letter in its button's sprite. Letters are drawn at full strength
  (`LETTERS_FULL_STRENGTH` in `tools/crisp_skin.py`; when off, a letter gets
  the opacity of its true stroke width, which is fainter).
- **Rendering:** `python3 tools/crisp_skin.py build` renders the atlases from
  the fitted shapes at build time (`tools/vec_program.py`), in linear light,
  and writes `assets/skins/<skin>[-compact]-<height>.png`, the skin blob
  `assets/skins/sgpo-skins.bin` (220 panes, 8 materials, 8 textures) and the
  element tables `src/skin_crisp.rs`. `crisp_skin.py check` fails when a
  committed file differs from what the vector files render. The plugin
  embeds the blob and draws the atlases; it does not draw vectors itself. A
  renderer inside the plugin was built and gave the same bytes, but drawing
  eight textures at every match load took about 1.5 s in Eden and 3.2 MB of
  work space (branch `review/vector-in-plugin`). To change a skin's look or
  add a size, change the vector file or the set table and run the build
  again. Details: `assets/skins/PROVENANCE.md`.
- **Released and pressed looks:** v0.4.0 drew a released button as its image
  at 70/255 over the pad and a pressed one at full opacity and 1.05 of its
  size, blended in linear light. Scaling a pane at draw time would resample
  it, so the looks are made at build time. The pad's sprite carries the
  released look of most buttons. A pressed button is a sprite of its own,
  shown only while pressed, computed so that over what is under it the result
  is the pressed picture; it is clear wherever it would change nothing
  (`tools/tests/test_pressed_sprites.py`). Where a pressed button would have
  to uncover a transparent part of the pad (the Switch shoulder buttons and
  L3, every GameCube button), the released look is a pane of its own instead,
  hidden while the button is pressed.
- **Analog triggers:** v0.4.0 grew and brightened a GameCube trigger with its
  travel. A trigger now has three sprites, for a light, a half and a full
  press; the plugin shows exactly one, changing at a quarter and at three
  quarters of the travel, and sets its opacity from the travel
  (`crates/sgpo-ui-cache-metadata/src/crisp.rs`,
  `tools/tests/test_analog_trigger.py`). The size therefore changes in three
  steps instead of smoothly. The size test checks the nominal scale, not the
  final pixels. `test_trigger_art.py`, run with `SGPO_ORIGINAL_SKINS` set,
  compares the embedded atlas pixels with the original PNGs: each trigger at
  half and full travel, and each set's pad with nothing pressed, both as the
  trace alone draws it and as it ships. Grid fitting changes edge coverage
  even at those two travels, so the test holds every view to the figure
  recorded for it in `tools/tests/fixtures/art_departure.json` and fails only
  when a view gets further from the art. The recorded figures are those of
  the vector design accepted for v0.5.0 (ruling of 2026-11-28, about 03:52Z):
  the trace alone leaves 4 to 6% of the Switch pad's pixels and 15 to 19% of
  the GameCube pad's more than 8/255 off, and the shipped pad 6 to 8% and 20
  to 31%. `python3 tools/tests/test_trigger_art.py record` rewrites them;
  do that only for a change that has been accepted.
- **Placement:** a skin marked `crisp` ignores the placement's scale. Each
  frame the plugin reads the global matrix of the skin root's parent and sets
  the root's scale to its inverse and its position to the nearest multiple of
  3 units on screen (`crates/sgpo-ui-cache-metadata/src/crisp.rs`), so every
  texel lands on one pixel wherever the game puts the HUD part. A parent that
  is rotated, mirrored or not yet computed gets the plain placement at scale
  1. Nothing is logged from this path.
- **Which set:** `nn::oe::GetOperationMode()` is asked at boot, at each match
  start and every 120 scene updates (`src/output.rs`); in handheld mode the
  `…@720` variant of the skin is active. The five-to-eight-player part
  (`p1_2`) gets the skin's `…@compact` variant. Both go through the ordinary
  skin swap.
- **Sticks:** a stick cap is a sprite at its v0.4.0 rest position and moves
  in whole output pixels.
- **Tests on the committed atlases:** every texture is drawn at its own size
  and every pane edge is a whole pixel (`tools/tests/test_crisp_skin.py`);
  straight edges start at full strength (`test_straight_edges.py`); a
  released button's letter is one letter (`test_letter_agreement.py`). No
  test measures how close the vector art is to the original pictures;
  `tools/vec_raster.py proof` does, against the originals.
- **Memory:** the eight atlases occupy 2,826,240 bytes of pixels in the
  layout the game loads; v0.4.0's 36 BC7 textures occupied 2,572,288.

## How it renders

The plugin captures the layout it draws into from the match HUD's
set-info-alpha hook (P1's HUD parts `p1` or `p1_2`, or the root `info_melee`
layout if the hook reports it; `src/hud/capture.rs`) and drives live updates
from the scene-update hook. It does not hook `Layout::Draw`. Cached panes are
tracked through a guarded `Pane::Finalize` observer, so a pane is forgotten
when the game frees it; a guarded `Layout::Finalize` observer only counts. The
skin root's place in each captured layout is the host-tested table in
`crates/sgpo-ui-cache-metadata/src/placement.rs`: beside P1's HUD in a match,
to the right of the CPU's HUD in Training and waiting-room practice. Each
frame it polls P1's controller through `nn::hid` and draws that state as it is: the
game's button mapping, taunts and right-stick mode are not looked at. Only while the CPU
pilot drives P1 (`src/pilot.rs`: its `ssbu_cpu_pilot_state_v1` export reports an armed
level, asked on every poll) it draws the game's final input for P1 instead
(`src/final_input.rs`, nine 64-byte windows checked at boot; the pad when they differ or no
player uses the polled controller). The rule is `drawn` in `crates/sgpo-final-input`.

Up to v0.3.0 this HUD path was chosen only when the plugin found Training
Modpack's NRO by file name; otherwise it hooked `Layout::Draw` and drew into
the root `info_melee` layout (bottom right, full size). The path choice was
removed on 2026-11-05 ([STATUS](STATUS.md)).

## Hooks use no heap

The plugin starts no thread: after boot, all of it runs inside game hooks, on
whichever game thread calls them. None of it uses the heap or std's file
calls (which build a C string on the heap for every path):

- A log line is formatted into a 640-byte stack buffer and appended only to
  `sd:/smash-gamepad-overlay.log` through `nn::fs`. It is not sent to the
  kernel debug stream or Skyline's TCP queue.
- HUD capture borrows a pane from the current layout's existing UI tree.
  It does not request an allocated pane handle from the game.
- The skin config is read into a 4,096-byte stack buffer and parsed in place
  at match start; the hide flag is checked through `nn::fs`.
- `tools/tests/test_hook_paths.py` fails on an allocating construct anywhere
  in `src/` outside its short list of boot-only lines.
- `hook_heap_allocations=` on UI cache diagnostic and reset lines counts
  allocations through the plugin's Rust allocator in the scoped HUD and
  finalize hooks (up to eight concurrent scopes). It cannot detect native
  allocations by the game or Skyline; the checks above cover those call sites.

The pane finalizer and the routines that use cached panes still share a flag
each side waits for (`pane_lifetime::acquire_flag`); that is unchanged here.

## Runtime log

`sd:/smash-gamepad-overlay.log` (in Eden, `<eden>/sdmc/smash-gamepad-overlay.log`)
records startup, the build ID, the Smash display version, the hook and guard
results, the HUD capture and update status and the render path. It is
rewritten at each boot.

If the log says `non-draw HUD path could not find skin '…' pane '…'`, the
layout the game loaded has no such pane; the `layout merge:` lines say what
the merge did at load (ARCropolis is required for it).

## Build ID and tests

Runtime logs include a build ID such as `c26-b3-1234abc`: `c26` is
`git rev-list --count HEAD`, `b3` a local build counter in
`target/sgpo-local-build-number` (reset by `cargo clean`), and a
`-dirty-<hash>` suffix marks a build from an uncommitted tree.
`SMASH_GAMEPAD_OVERLAY_BUILD_ID` overrides the whole ID (`build.rs`).

Host tests:

```sh
cargo test --manifest-path crates/sgpo-ui-cache-metadata/Cargo.toml
cargo test --manifest-path crates/sgpo-final-input/Cargo.toml
cargo test --manifest-path crates/sgpo-layout-merge/Cargo.toml
cargo test --manifest-path tools/sgpo_installer/Cargo.toml
python3 -m unittest discover -s tools/tests -t .
```

The merge crate's tests against the real 13.0.5 layout are skipped unless
`SGPO_STOCK_INFO_MELEE` names an extracted `layout.arc` (the file stays out of
the repository).

Host `cargo clippy` on the plugin crate itself fails on stable Rust because
`nnsdk` uses `#![feature]`; use `cargo skyline clippy`.

## Memory

The plugin is mapped into the game's memory for the whole session, so the
release profile favours size: `opt-level = "s"` with fat LTO and
`panic = "abort"` (`Cargo.toml`). Resident size of each release NRO
(`text`+`rodata`+`data`+`bss`, the playbook's `tools/build/nro_size.py`,
2026-11-13): v0.1.1–v0.1.3 116 KiB, v0.2.0 120 KiB, v0.3.0 124 KiB, v0.3.1
104 KiB.

The v0.1.1 memory pass, measured on the aarch64 ELF with the same fixed build
ID (`readelf -S`; NRO size from the file):

| build | `.text` | `.rodata` | `.data` | `.bss` | `.rela.dyn` | NRO |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| v0.1.0 (`opt-level = 3`) | 87744 | 22032 | 13296 | 4016 | 8544 | 143360 |
| v0.1.0 code, `opt-level = "s"` | 63952 | 21912 | 13304 | 4048 | 8496 | 118784 |
| v0.1.1 code, `opt-level = 3` | 89984 | 21592 | 10936 | 4016 | 7776 | 139264 |
| v0.1.1 (`opt-level = "s"`) | 64544 | 21496 | 10944 | 4048 | 7728 | 114688 |

Besides the profile, v0.1.1 dropped the two converter-only name fields from
every `SkinElement` (the tables lost 2360 bytes of `.data` and 32 dynamic
relocations, per the table), formatted `DebugText` lines into fixed 256-byte
stack buffers and passed text to `set_text_string` from a stack buffer. The
`DebugText` fallback itself was removed in v0.3.1.

## Layout generation options

With `.env` configured (copy `.env.example`), the installer reads
`SGPO_DATA_ARC` (or `SGPO_INFO_MELEE_LAYOUT_ARC`) and `SGPO_SD_ROOT`, generates
the layout, writes `config.json`, backs up any existing layout, config and NRO,
and stages the NRO from `target/` to the SD root:

```sh
cargo run --manifest-path tools/sgpo_installer/Cargo.toml -- --force
```

Explicit inputs, including the NRO to stage:

```sh
cargo run --manifest-path tools/sgpo_installer/Cargo.toml -- \
  --sd-root /path/to/sdmc \
  --data-arc /path/to/data.arc \
  --nro target/aarch64-skyline-switch/release/libsmash_gamepad_overlay.nro \
  --force
```

Add `--sd-zip <file> --no-sd-stage` to write an SD-root ZIP (NRO, layout and
config) instead of copying to an SD root.

The patcher adds a hidden `sgpo_root` with 24 square panes to the root
`info_melee` layout and to both player HUD parts layouts
(`info_melee_lct_player_00`/`_01`). The overlay draws in the player-parts copy;
the root copy served the `Layout::Draw` path removed on 2026-11-05 and is used
by the HUD path only if the HUD hook reports the root layout. The layout notes
in `docs/` were taken from a 13.0.4 dump; the 13.0.5 change was a code-offset
update.

The older Python scripts (`tools/patch_info_melee_layout.py`,
`tools/stage_arcropolis_layout.py`) remain as reference tooling. See
[release-bundle-strategy](release-bundle-strategy.md) for the bundle plan.

## RetroSpy skin conversion (legacy tooling)

```sh
cargo run --manifest-path tools/sgpo_installer/Cargo.toml -- --force --include-all-presets
```

This converts RetroSpy's `skins/switch-pro-alt` and `skins/gamecube-tron`
folders (`--switch-pro-alt-dir`, `--gamecube-tron-dir`) into `sgpo_alt_*` and
`sgpo_gct_*` panes in a patched layout. Up to v0.4.0 the two textured skins
were drawn from those panes. Since 0.5.0 the plugin no longer draws them; the
converter remains for layouts made with it, and `tools/skin_blob.py` extracts
a skin blob from such a layout for the merge crate's parity tests.

## Skin model

The renderer is skin-driven and does not create or decode PNGs at runtime.
Each skin is a Rust table of `SkinElement` entries that map a logical
`ControlId` to an existing named Smash UI pane, with base position, size,
released/pressed alpha and scale, and an optional stick movement range
(`src/skin.rs`; the textured skins' tables are generated into
`src/skin_crisp.rs`). Rasterising, texture packing and the skin blob are made
on the PC by `tools/crisp_skin.py`; the panes are added to the layout at
load. See [skin-converter-notes](skin-converter-notes.md) for the older
converter.

## Clips in the README

The Training clip (2026-11-27) and the before/after pictures at the top of
the README (v0.4.0 on 2026-11-27, v0.5.0 on 2026-11-28) were taken from Eden's
own window at the game's output size: the
render window fullscreen on a 1920 x 1080 display for docked mode, and reset
to 1280 x 720 after switching Eden to handheld mode, so one game pixel is one
captured pixel. The clip is the display recorded at 1920 x 1080 and encoded
to H.264 at 30 fps; the pictures are PNG window grabs, cropped and enlarged
by a whole factor without smoothing. `docs/media/gamepad-training.png` is an
unscaled crop of the same scene. What was tested is in [STATUS](STATUS.md).

Older note, moved here on 2026-11-13, about the two clips the README had
then: both clips were recorded with Eden's recorder at 12 fps and 640 pixels wide,
6 s each (73 frames), in Eden `9a5d704c9c` with Smash 13.0.5 and the
`switch_pro_alt_builtin` skin; a default install shows the square-pane
`default_simple` skin in the same place. The Training clip (2026-10-28, commit
`fa0a3fb`) ran the v0.1.3 release NRO with the Training Modpack build from the
tested Switch, with `libnro_hook.nro` and `libparam_hook.nro` in the plugin
folder, as on the Switch; in the v0.1.3 validation that Training Modpack
build had faulted at boot in Eden (`training_modpack+0x59c08`, v0.1.3
`manifest.json`). A cropped still of that match scene is in
`docs/media/gamepad-match.png` (the Training still was replaced on
2026-11-27, above).

## Agent files and constraints

- `AGENTS.md`: project instructions for coding agents; `CLAUDE.md`: the Claude
  Code entry point; `sgpo-handoff.mdc`: a portable Cursor rule (copy it to
  `.cursor/rules/sgpo-handoff.mdc`). Handoffs are kept outside this
  repository.
- Before using a build as a new baseline, run the
  [Alpha Validation Checklist](alpha-validation-checklist.md).
- Rust only. The overlay must render inside Smash so a capture card records
  it: no PC overlay, OBS/browser source, network streaming, RetroSpy hardware
  or external receiver. Do not commit or publish Nintendo assets: `data.arc`,
  extracted BFLYT/BFLAN/BNTX files, textures, or generated `layout.arc` files.

{% endraw %}
