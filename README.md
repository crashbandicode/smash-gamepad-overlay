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

*Training in Eden, 2026-11-27, the unreleased 0.5.0 build `08eeca2a` with the
`switch_pro_alt_builtin` skin, docked (1080p), beside TrainingRooms
(`dc5302f1`) and the rest of the card's plugins: A, B, X, Y, both sticks, then
ZL, L, R, ZR. 11.6 s, recorded at the game's own 1920 x 1080.*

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

*The same Training scene in Eden on 2026-11-27, the v0.4.0 release NRO and
build `08eeca2a`. Each picture is a crop of an unscaled frame, enlarged 2
times (1080p) or 3 times (720p) with no smoothing, so one game pixel is one
flat square. In the 0.5.0 frames every pixel of the released pad compared
equals the committed atlas to within 1 of 255: 23,344 pixels at 1080p and
9,886 at 720p.*

![The GameCube-style skin at 1080p: white trigger bars, a white and a yellow octagonal stick gate, a d-pad, a start button and the face buttons in neon outlines on a black panel; A is filled green, X is filled white and the main stick is pushed right](docs/media/gamepad-gamecube.png)

*The GameCube-style skin (`gamecube_tron_builtin`) in the same boot, pinned in
`config.json`, with A, X and the main stick held; enlarged 2 times. All
13,682 pixels compared at 1080p and 5,676 at 720p equal its atlas exactly.*

### Earlier clips (v0.4.0 and v0.3.1, the previous art)

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/6a6e1f2f6c1f6d321b36510ab2e07db30ebec9f0" aria-label="v0.4.0 in Training with no layout.arc on the card: Mario jabs, throws a fireball and jumps, and the controller right of the CPU&#x27;s HUD lights each input; a HUD mod draws the damage decimals as solid blocks, and TrainingRooms&#x27; own bars run at the top" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-nro-only.mp4)

*Training in Eden, 2026-11-17, a v0.4.0 pre-release build (`305ca4e7…`, default skin) alone with
no `layout.arc`, beside TrainingRooms (`458c0636`) and a test HUD mod that
changes the same `info_melee` layout (its damage decimals are solid blocks):
both changes show. 6.6 s. The default square skin is unchanged in 0.5.0.*

<video src="https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/media/blob/304064bed63fc5e48f4eca3ff0d3821765dc8abb" aria-label="Overlay in a match: Sheik against a CPU Wolf on Yoshi&#x27;s Story, from GO! on; the controller beside P1&#x27;s HUD shows the stick as it tilts and the buttons as they are pressed" autoplay muted loop playsinline controls></video> [Open the clip](docs/media/gamepad-match.mp4)

*A 1v1 stock match against a level 9 CPU in Eden, 2026-11-13, the v0.3.1 release NRO (`5ab98bdf…`) with the
`switch_pro_alt_builtin` skin config: the controller sits at the bottom centre, beside P1's HUD. 7.2 s from
the countdown's GO!, one cut, 10 fps (15 fps did not fit in 15 MB on this busy stage). Online Deluxe 0.10.5,
Legal Stages + Counterpick and the tile cursor were also loaded; none of them draws here. This clip shows the
pad's place in a match with the art used up to v0.4.0; a match has not been recorded with the 0.5.0 art.*

## Status

- **Latest release:** v0.4.0 (2026-11-18): only the NRO, no `layout.arc`, the
  textured skins built in. Tested in Eden on 2026-11-17 and 18, alone, with
  TrainingRooms and a HUD mod, and with an old patched layout still installed;
  with the same config it draws as the v0.3.1 patched-layout setup did.
  **Not yet tested on a Switch.**
  How it works: [docs/NRO-ONLY-DESIGN.md](docs/NRO-ONLY-DESIGN.md).
- **Unreleased, 0.5.0:** the crisp gamepad above. Tested in Eden on
  2026-11-27 in Training, docked and handheld, both textured skins; not in a
  match, not with five or more players, and not on a Switch
  ([docs/STATUS.md](docs/STATUS.md)).
- **On the operator's Switch:** v0.3.1 since 2026-11-05; no console log of it
  has been read back yet. The last release with a recorded console test is
  v0.1.2 (2026-10-18).
- Details and the history of every release: [docs/STATUS.md](docs/STATUS.md).

## Install

Tested on: Super Smash Bros. Ultimate 13.0.5 · Switch firmware 23.5.0 · Atmosphère 1.12.2

You need a Switch with Atmosphère (or Eden), Skyline, ARCropolis and Smash
13.0.5 (title ID `01006A800016E000`).

### 1. Install just the NRO

Download `libsmash_gamepad_overlay.nro` from the
[latest release](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases)
and copy it to:

```text
sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro
```

That is all: **no `layout.arc` is needed** since v0.4.0. When the game loads
its match HUD layout, the plugin adds its own panes, and the textured skins'
textures, to that layout through ARCropolis, so a HUD mod that changes the
same layout keeps working with it. For Eden, use the same path under Eden's
`sdmc` folder.

**Upgrading from v0.3.x:** replace the NRO. You may delete the old
`ultimate/mods/smash-gamepad-overlay/ui/` folder (the patched layout); if you
keep it, the plugin sees its panes already there and leaves it as it is. Your
`config.json` keeps working.

### 2. Skins

The NRO carries the default square skins and the two textured skins
(`switch_pro_alt_builtin`, `gamecube_tron_builtin`). With
`"active_skin": "auto"` in
`sd:/ultimate/mods/smash-gamepad-overlay/config.json`, a Pro Controller gets
the Switch skin and a GameCube controller the GameCube one; the config is
described in [docs/TECHNICAL.md](docs/TECHNICAL.md).

### 3. Hiding it in Training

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
- A results-to-character-select crash seen once on a Switch on 2026-10-06 has
  no known cause.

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
