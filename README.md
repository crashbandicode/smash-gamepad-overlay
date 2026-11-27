# smash-gamepad-overlay

> **Disclaimer:** this project was developed with the assistance of AI
> (Claude, Codex and other coding agents) under the operator's direction and
> review. Every claim that it works on Switch and Eden rests on the dated tests
> cited in [docs/STATUS.md](docs/STATUS.md); nothing is claimed beyond those
> records.

A Skyline plugin for Super Smash Bros. Ultimate 13.0.5 that draws Player 1's
controller inside the game's HUD, so a capture card records it with the match.
It shows the buttons and sticks the game received for P1, on that player's own
button layout, so inputs another plugin writes for P1 (a CPU pilot) show too.
Since v0.4.0 it is a single NRO, with two textured controller skins built in:
no patched layout file is needed.

![The unreleased 0.5.0 build in Training at 1080p: Mario and Link on Final Destination, and the controller right of the CPU's HUD with A, B and ZR lit and the left stick pushed down](docs/media/gamepad-crisp-training.png)

*The unreleased 0.5.0 build in Training in Eden, 2026-11-27, docked (1080p), an unscaled frame: A, B and ZR held, left stick down.*

### The same gamepad, sharp (unreleased 0.5.0)

The pad looks as it did in v0.4.0: the same art, size, place and pressed look.
Only the blur is gone. Up to v0.4.0 the pad was a 1280 x 968 texture that the
game drew 4.3 times smaller (6.5 times in handheld), which broke up its edges
and the button letters. Now the same art is scaled once, offline, to the exact
pixels it is drawn at, for 1080p (docked) and 720p (handheld), and drawn one
texel per pixel.

| A, B and ZR held, left stick down | v0.4.0 | 0.5.0 (unreleased) |
| --- | --- | --- |
| Docked, 1080p | ![v0.4.0 at 1080p: the pad's edges are jagged, the letters on the buttons are broken up and the lit B reads as an R](docs/media/crisp-before-1080.png) | ![0.5.0 at 1080p: the same pad with clean edges; X, Y, A and B are readable, A and B are lit](docs/media/crisp-after-1080.png) |
| Handheld, 720p | ![v0.4.0 at 720p: the letters are a few stray pixels](docs/media/crisp-before-720.png) | ![0.5.0 at 720p: the same pad with clean edges and A and B readable on the lit buttons](docs/media/crisp-after-720.png) |

*The same Training scene in two Eden sessions on 2026-11-27, one with each
build. Each picture is a crop of an unscaled frame, enlarged 2 times (1080p) or
3 times (720p) with no smoothing, so one game pixel is one flat square. The
stage behind the pad moves, so the backdrop differs.*

![The GameCube-style skin at 1080p: white trigger bars, a white and a yellow octagonal stick gate, a d-pad, a start button and the face buttons in neon outlines on a black panel; A is filled green, X is filled white and the main stick is pushed right](docs/media/gamepad-gamecube.png)

*The GameCube-style skin (`gamecube_tron_builtin`) in the 0.5.0 session, with
A, X and the main stick held; enlarged 2 times.*

### Earlier clips (v0.4.0 and v0.3.1)

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/6a6e1f2f6c1f6d321b36510ab2e07db30ebec9f0" aria-label="v0.4.0 in Training with no layout.arc on the card: Mario jabs, throws a fireball and jumps, and the controller right of the CPU&#x27;s HUD lights each input; a HUD mod draws the damage decimals as solid blocks, and TrainingRooms&#x27; own bars run at the top" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-nro-only.mp4)

*Built-in overlay with TrainingRooms and a HUD mod in Eden (v0.4.0, the default square skin, which 0.5.0 does not change).*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/ed0e6795989332a1c25c059bc9bc413f3e7bab6a" aria-label="Overlay in Training: Captain Falcon walks, attacks, jumps, shields and smashes, and the controller right of the CPU&#x27;s HUD lights each input" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-training.mp4)

*Controller inputs beside the CPU HUD in Training (v0.4.0).*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/304064bed63fc5e48f4eca3ff0d3821765dc8abb" aria-label="Overlay in a match: Sheik against a CPU Wolf on Yoshi&#x27;s Story, from GO! on; the controller beside P1&#x27;s HUD shows the stick as it tilts and the buttons as they are pressed" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-match.mp4)

*Controller inputs beside P1's HUD in a match (v0.3.1). No clip has been recorded with the 0.5.0 build yet; it draws the same art, sharper.*

## Current release

smash-gamepad-overlay v0.4.0 (2026-11-18) shows P1’s controller in the HUD for players and capture-card recordings.
The sharp gamepad above is not released yet (0.5.0); what was tested is in [docs/STATUS.md](docs/STATUS.md).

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
2. Download [libsmash_gamepad_overlay.nro](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.4.0/libsmash_gamepad_overlay.nro) and copy it to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace the NRO and keep your config. You may remove the old `sd:/ultimate/mods/smash-gamepad-overlay/ui/` folder.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

## What changed

| Change | Guide |
| --- | --- |
| Install the overlay and four controller skins with one file. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.4.0/docs/NRO-ONLY-DESIGN.md) |
| Keep compatible HUD mods that edit the same layout. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.4.0/docs/NRO-ONLY-DESIGN.md) |

## Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Switch Pro skin and repeat loads | yes | yes |
| GameCube skin | yes | no |
| Coexistence with another HUD mod | no | yes |

## Known limits

Waiting-room practice uses a different HUD and shows no overlay. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.4.0/docs/NRO-ONLY-DESIGN.md)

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
