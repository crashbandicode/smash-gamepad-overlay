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
Since v0.4.0 it is a single NRO, with the RetroSpy skins built in: no patched
layout file is needed.

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/6a6e1f2f6c1f6d321b36510ab2e07db30ebec9f0" aria-label="v0.4.0 in Training with no layout.arc on the card: Mario jabs, throws a fireball and jumps, and the controller right of the CPU&#x27;s HUD lights each input; a HUD mod draws the damage decimals as solid blocks, and TrainingRooms&#x27; own bars run at the top" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-nro-only.mp4)

*Built-in overlay with TrainingRooms and a HUD mod in Eden.*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/ed0e6795989332a1c25c059bc9bc413f3e7bab6a" aria-label="Overlay in Training: Captain Falcon walks, attacks, jumps, shields and smashes, and the controller right of the CPU&#x27;s HUD lights each input" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-training.mp4)

*Controller inputs beside the CPU HUD in Training.*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/304064bed63fc5e48f4eca3ff0d3821765dc8abb" aria-label="Overlay in a match: Sheik against a CPU Wolf on Yoshi&#x27;s Story, from GO! on; the controller beside P1&#x27;s HUD shows the stick as it tilts and the buttons as they are pressed" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-match.mp4)

*A 1v1 stock match against a level 9 CPU in Eden, 2026-11-13, the v0.3.1 release NRO (`5ab98bdf…`) with the
`switch_pro_alt_builtin` skin config: the controller sits at the bottom centre, beside P1's HUD. 7.2 s from
the countdown's GO!, one cut, 10 fps (15 fps did not fit in 15 MB on this busy stage). Online Deluxe 0.10.5,
Legal Stages + Counterpick and the tile cursor were also loaded; none of them draws here.*

## Current release

smash-gamepad-overlay v0.4.0 (2026-11-18) shows P1’s controller in the HUD for players and capture-card recordings.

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

The NRO carries the default square skins and the two textured RetroSpy skins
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
`target/aarch64-skyline-switch/release/libsmash_gamepad_overlay.nro`. Release
builds embed the textured skins: `tools/skin_blob.py` extracts them from a
layout the installer patched with them, and `SGPO_SKIN_BLOB` points the build
at that file; without it the NRO has the default skins only. The installer
needs a checkout of
[Toolbox-Cli](https://github.com/crashbandicode/Toolbox-Cli) at
`local-checkouts/Toolbox-Cli`. Tests, build IDs and memory figures:
[docs/TECHNICAL.md](docs/TECHNICAL.md).

## License

MIT ([LICENSE](LICENSE)). The two textured skins (`switch_pro_alt_builtin`,
`gamecube_tron_builtin`) are RetroSpy-style skins drawn by crashbandicode,
the project's author, and are part of this project under the same licence.
