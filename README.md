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

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/fdeb8f20e2ada529c15b38fc601eb394b700f264" aria-label="The controller right of the CPU&#x27;s HUD in Training, 1080p: A, B, X and Y light up one after another with their letters, then the left stick moves right and left, the right stick flicks, and ZL, L, R and ZR light up, while Mario does each move" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-training.mp4)

*The unreleased 0.5.0 build in Training in Eden, 2026-11-27, docked (1080p): A, B, X, Y, both sticks, then ZL, L, R, ZR.*

### Crisp at any size (unreleased 0.5.0)

The textured skins are redrawn as the project's own vector art and each is
rasterised at exactly the size it is drawn, for 1080p (docked) and for 720p
(handheld), so every texel lands on one screen pixel. Up to v0.4.0 the pad was
a 1280 x 968 texture drawn 4.3 times smaller (6.5 times in handheld), which
broke up its edges and the button letters.

| | v0.4.0 | 0.5.0 (unreleased) |
| --- | --- | --- |
| Docked, 1080p (B, Y and the right stick held) | ![v0.4.0 at 1080p: the pad's edges are jagged and the letters on the buttons are faint smudges](docs/media/crisp-before-1080.png) | ![0.5.0 at 1080p: clean edges, and X, Y, A, B, plus, minus, the house and the capture square are readable; Y and B are lit white with dark letters](docs/media/crisp-after-1080.png) |
| Handheld, 720p (A, X and the left stick held) | ![v0.4.0 at 720p: the letters cannot be read](docs/media/crisp-before-720.png) | ![0.5.0 at 720p: every letter is readable; X and A are lit white with dark letters](docs/media/crisp-after-720.png) |

*The same Training scene in Eden on 2026-11-27. Each picture is a crop of an
unscaled frame, enlarged 2 times (1080p) or 3 times (720p) with no smoothing,
so one game pixel is one flat square.*

![The GameCube-style skin at 1080p: white trigger bars, a white and a yellow octagonal stick gate, a d-pad, a start button and the face buttons in neon outlines on a black panel; A is filled green, X is filled white and the main stick is pushed right](docs/media/gamepad-gamecube.png)

*The GameCube-style skin (`gamecube_tron_builtin`) in the same session, with
A, X and the main stick held; enlarged 2 times.*

### Earlier clips (v0.4.0 and v0.3.1, the previous art)

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/6a6e1f2f6c1f6d321b36510ab2e07db30ebec9f0" aria-label="v0.4.0 in Training with no layout.arc on the card: Mario jabs, throws a fireball and jumps, and the controller right of the CPU&#x27;s HUD lights each input; a HUD mod draws the damage decimals as solid blocks, and TrainingRooms&#x27; own bars run at the top" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-nro-only.mp4)

*Built-in overlay with TrainingRooms and a HUD mod in Eden (v0.4.0, the default square skin, which 0.5.0 does not change).*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/304064bed63fc5e48f4eca3ff0d3821765dc8abb" aria-label="Overlay in a match: Sheik against a CPU Wolf on Yoshi&#x27;s Story, from GO! on; the controller beside P1&#x27;s HUD shows the stick as it tilts and the buttons as they are pressed" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-match.mp4)

*Controller inputs beside P1's HUD in a match, with the art used up to v0.4.0; a match has not been recorded with the 0.5.0 art.*

## Current release

smash-gamepad-overlay v0.4.0 (2026-11-18) shows P1’s controller in the HUD for players and capture-card recordings.
The crisp gamepad above is not released yet (0.5.0); what was tested is in [docs/STATUS.md](docs/STATUS.md).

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
build embeds the textured skins from `assets/skins/sgpo-skins.bin`, which
`python3 tools/crisp_skin.py build` makes from the SVGs in `assets/skins/`
(it needs librsvg, cairo and Pillow). The older layout installer needs a
checkout of [Toolbox-Cli](https://github.com/crashbandicode/Toolbox-Cli) at
`local-checkouts/Toolbox-Cli`. Tests, build IDs and memory figures:
[docs/TECHNICAL.md](docs/TECHNICAL.md).

## License

MIT ([LICENSE](LICENSE)). The two textured skins (`switch_pro_alt_builtin`,
`gamecube_tron_builtin`) are this project's own drawings, under the same
licence: no third-party artwork or font is used
([assets/skins/PROVENANCE.md](assets/skins/PROVENANCE.md)).
