# smash-gamepad-overlay

> **Disclaimer:** this project was developed with the assistance of AI
> (Claude, Codex and other coding agents) under the operator's direction and
> review. Every claim that it works on Switch and Eden rests on the dated tests
> cited in [docs/STATUS.md](docs/STATUS.md); nothing is claimed beyond those
> records.

A Skyline plugin for Super Smash Bros. Ultimate 13.0.5 that draws Player 1's
controller inside the game's HUD, so a capture card records it with the match.
It shows the buttons and sticks your controller sends, regardless of your
in-game mappings. Only while the CPU pilot drives P1 does it show the game's
final input.
Since v0.4.0 it is a single NRO, with two textured controller skins built in:
no patched layout file is needed. Since v0.5.0 those skins are sharp.

![v0.5.0 in Training at 1080p: Mario and Link on Final Destination, and the controller right of the CPU's HUD with A, B and ZR lit and the left stick pushed down](docs/media/v050-training.png)

*v0.5.0 in Training in Eden, 2026-11-28, docked (1080p), an unscaled frame: A, B and ZR held, left stick down.*

### The same gamepad, sharp (v0.5.0)

The pad is redrawn from the same art, in the same place at the same size, with
its edges on whole pixels and readable letters. It keeps the pad's layout, not
every original pixel. Up to v0.4.0 the pad was a 1280 x 968 texture that the
game drew 4.3 times smaller (6.5 times in handheld), which broke up its edges
and the button letters. Now the art is kept as vector shapes, fitted to the
pixel grid of each size it is drawn at (1080p docked, 720p handheld), and
drawn one texel per pixel.

| A, B and ZR held, left stick down | v0.4.0 | v0.5.0 |
| --- | --- | --- |
| Docked, 1080p | ![v0.4.0 at 1080p: the pad's edges are jagged, the letters on the buttons are broken up and the lit B reads as an R](docs/media/v050-switch-1080-before.png) | ![v0.5.0 at 1080p: the same pad with clean edges; X, Y, A and B are readable, A and B are lit](docs/media/v050-switch-1080-after.png) |
| Handheld, 720p | ![v0.4.0 at 720p: the letters are a few stray pixels](docs/media/v050-switch-720-before.png) | ![v0.5.0 at 720p: the same pad with clean edges and A and B readable on the lit buttons](docs/media/v050-switch-720-after.png) |
| The letters, docked | ![v0.4.0 at 1080p, enlarged: X and Y are smudges, the lit A is broken and the lit B reads as an R](docs/media/v050-letters-1080-before.png) | ![v0.5.0 at 1080p, enlarged: X, Y, A and B in clean strokes](docs/media/v050-letters-1080-after.png) |
| The letters, handheld | ![v0.4.0 at 720p, enlarged: each letter is a few stray pixels](docs/media/v050-letters-720-before.png) | ![v0.5.0 at 720p, enlarged: X, Y, A and B as small pixel letters](docs/media/v050-letters-720-after.png) |

*The same Training scene in Eden, one session per build (v0.4.0 on 2026-11-27,
v0.5.0 on 2026-11-28). Each picture is a crop of an unscaled frame, enlarged
by a whole factor with no smoothing (2 and 3 times for the pad, 8 and 12 times
for the letters), so one game pixel is one flat square. The stage behind the
pad moves, so the backdrop differs.*

| B, Y and the C-stick held | v0.4.0 | v0.5.0 |
| --- | --- | --- |
| Docked, 1080p | ![The GameCube-style skin in v0.4.0 at 1080p: neon outlines on a black panel with soft edges; Y is filled white and the C-stick is pushed left](docs/media/v050-gamecube-1080-before.png) | ![The same in v0.5.0: the same shapes and colours with clean edges](docs/media/v050-gamecube-1080-after.png) |
| Handheld, 720p | ![The GameCube-style skin in v0.4.0 at 720p](docs/media/v050-gamecube-720-before.png) | ![The same in v0.5.0 at 720p, with clean edges](docs/media/v050-gamecube-720-after.png) |

*The GameCube-style skin (`gamecube_tron_builtin`) in the same sessions,
enlarged 2 and 3 times.*

Larger comparisons, with the game's own HUD beside the pad: Switch-style
[docked](docs/media/v050-three-way-switch-docked.png) and
[handheld](docs/media/v050-three-way-switch-handheld.png), GameCube-style
[docked](docs/media/v050-three-way-gamecube-docked.png) and
[handheld](docs/media/v050-three-way-gamecube-handheld.png). The middle picture
in each is a first attempt that only resized the old art; it was never
released.

### Earlier clips (v0.4.0 and v0.3.1)

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/6a6e1f2f6c1f6d321b36510ab2e07db30ebec9f0" aria-label="v0.4.0 in Training with no layout.arc on the card: Mario jabs, throws a fireball and jumps, and the controller right of the CPU&#x27;s HUD lights each input; a HUD mod draws the damage decimals as solid blocks, and TrainingRooms&#x27; own bars run at the top" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-nro-only.mp4)

*Built-in overlay with TrainingRooms and a HUD mod in Eden (v0.4.0, the default square skin, which v0.5.0 does not change).*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/ed0e6795989332a1c25c059bc9bc413f3e7bab6a" aria-label="Overlay in Training: Captain Falcon walks, attacks, jumps, shields and smashes, and the controller right of the CPU&#x27;s HUD lights each input" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-training.mp4)

*Controller inputs beside the CPU HUD in Training (v0.4.0).*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/304064bed63fc5e48f4eca3ff0d3821765dc8abb" aria-label="Overlay in a match: Sheik against a CPU Wolf on Yoshi&#x27;s Story, from GO! on; the controller beside P1&#x27;s HUD shows the stick as it tilts and the buttons as they are pressed" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-match.mp4)

*Controller inputs beside P1's HUD in a match (v0.3.1). No clip has been recorded with v0.5.0 yet; it draws the same art, sharper.*

## Current release

**v0.5.1** (2026-12-29) is the current release. Maintenance release: rebuilt with a repaired Switch toolchain. It fixes a memory error that could cause crashes; nothing else changed. It behaves as v0.5.0, described below. Tested in Eden, not yet on a Switch. [Download](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/tag/v0.5.1)

smash-gamepad-overlay v0.5.0 (2026-11-28) shows P1’s controller in the HUD for players and capture-card recordings.

**Changed on 2026-11-30, still v0.5.0:** the overlay draws what your controller sends. Your button mapping, taunts on the D-pad and the right-stick mode no longer change the picture: D-pad left or right no longer lights B, and the right stick no longer moves the drawn left stick or lights A. The game's final input is drawn only while the CPU pilot plays for you.

## What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [23.5.0](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [1.12.2](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

## Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Download [libsmash_gamepad_overlay.nro](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.5.1/libsmash_gamepad_overlay.nro) and copy it to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace the NRO and keep your config. You may remove the old `sd:/ultimate/mods/smash-gamepad-overlay/ui/` folder.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

## What changed

| Change | Guide |
| --- | --- |
| Redrawn pad edges snap to whole pixels; A, B, X and Y use full-strength strokes. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.5.0/docs/TECHNICAL.md#textured-skins-drawn-at-their-own-size) |
| A GameCube trigger brightens with your squeeze; only its size changes in three steps. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.5.0/docs/TECHNICAL.md#textured-skins-drawn-at-their-own-size) |
| The overlay uses no heap memory inside the game's hooks. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.5.0/docs/TECHNICAL.md#hooks-use-no-heap) |
| The overlay's log goes only to `sd:/smash-gamepad-overlay.log`. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.5.0/docs/TECHNICAL.md#hooks-use-no-heap) |

| A, B and ZR held, left stick down | v0.4.0 | v0.5.0 |
| --- | --- | --- |
| Docked, 1080p | ![v0.4.0 at 1080p: jagged edges, broken letters, the lit B reads as an R](docs/media/v050-switch-1080-before.png) | ![v0.5.0 at 1080p: clean edges; X, Y, A and B are readable](docs/media/v050-switch-1080-after.png) |
| Handheld, 720p | ![v0.4.0 at 720p: the letters are a few stray pixels](docs/media/v050-switch-720-before.png) | ![v0.5.0 at 720p: clean edges and readable letters](docs/media/v050-switch-720-after.png) |

Larger, with a resized-art attempt that was never released and the game's own HUD beside the pad: Switch-style [docked](docs/media/v050-three-way-switch-docked.png) and [handheld](docs/media/v050-three-way-switch-handheld.png), GameCube-style [docked](docs/media/v050-three-way-gamecube-docked.png) and [handheld](docs/media/v050-three-way-gamecube-handheld.png).

| Size | v0.4.0 | v0.5.0 |
| --- | ---: | ---: |
| The NRO | 454,656 bytes | 401,408 bytes |
| Its `.bss` | 4,096 bytes | 4,096 bytes |
| Skin pixels added to the HUD layout at load | 2,572,288 bytes | 2,826,240 bytes |

## Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Sharp Switch Pro skin, docked and handheld | no | yes |
| Sharp GameCube skin, docked and handheld | no | yes |
| GameCube triggers pressed or half pressed | no | no |
| No heap use inside hooks | no | yes |
| Matches and the five-to-eight-player HUD with the sharp skins | no | no |

## Known limits

- Waiting-room practice uses a different HUD and shows no overlay. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.5.0/docs/NRO-ONLY-DESIGN.md)
- The drawings preserve the pad layout, not every original pixel. The Switch skin omits a faint shoulder glow and dark edge fringe; the GameCube skin approximates the shading. [Compare the pictures](docs/media/v050-three-way-gamecube-docked.png)

[Earlier releases](CHANGELOG.md)

## Skins

The NRO carries the default square skins and the two textured skins
(`switch_pro_alt_builtin`, `gamecube_tron_builtin`). With
`"active_skin": "auto"` in
`sd:/ultimate/mods/smash-gamepad-overlay/config.json`, a Pro Controller gets
the Switch skin and a GameCube controller the GameCube one; the config is
described in [docs/TECHNICAL.md](docs/TECHNICAL.md).

## Hiding it in Training

The overlay shows in Training and in normal matches. To hide it only in
Training, create this empty file:

```text
sd:/ultimate/mods/smash-gamepad-overlay/HIDE_TRAINING_GAMEPAD
```

Skins, the config file and the log are described in
[docs/TECHNICAL.md](docs/TECHNICAL.md).

## Limits

- Smash 13.0.5 only.
- It does not show in a lobby's waiting-room practice (Local Wireless or
  online rooms): the game draws a different HUD there.
- The default square skins are simple programmer art.

## Build

```sh
cargo skyline build --release
```

The NRO is written to
`target/aarch64-skyline-switch/release/libsmash_gamepad_overlay.nro`. Every
build embeds the textured skins from `assets/skins/sgpo-skins.bin`.
`python3 tools/crisp_skin.py build` makes that file and the draw-size atlases
from the skins' full-resolution originals, which are not in the repository
(`SGPO_ORIGINAL_SKINS` names their folder; it needs Pillow). The older layout installer needs a
checkout of [Toolbox-Cli](https://github.com/crashbandicode/Toolbox-Cli) at
`local-checkouts/Toolbox-Cli`. Tests, build IDs and memory figures:
[docs/TECHNICAL.md](docs/TECHNICAL.md).

## License

MIT ([LICENSE](LICENSE)). The two textured skins (`switch_pro_alt_builtin`,
`gamecube_tron_builtin`) are this project's own drawings, under the same
licence: no third-party artwork or font is used
([assets/skins/PROVENANCE.md](assets/skins/PROVENANCE.md)).
