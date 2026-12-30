# Release history

## v0.5.1

v0.5.1 (2026-12-29). Maintenance release: rebuilt with a repaired Switch toolchain. It fixes a memory error that could cause crashes; nothing else changed. Everything listed for v0.5.0 still applies. Tested in Eden, not yet on a Switch.

[Downloads](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/tag/v0.5.1)

## v0.5.0

smash-gamepad-overlay v0.5.0 (2026-11-28) shows P1’s controller in the HUD for players and capture-card recordings.

**Changed on 2026-11-30, still v0.5.0:** the overlay draws what your controller sends. Your button mapping, taunts on the D-pad and the right-stick mode no longer change the picture: D-pad left or right no longer lights B, and the right stick no longer moves the drawn left stick or lights A. The game's final input is drawn only while the CPU pilot plays for you.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [23.5.0](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [1.12.2](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Download [libsmash_gamepad_overlay.nro](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.5.1/libsmash_gamepad_overlay.nro) and copy it to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace the NRO and keep your config. You may remove the old `sd:/ultimate/mods/smash-gamepad-overlay/ui/` folder.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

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

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Sharp Switch Pro skin, docked and handheld | no | yes |
| Sharp GameCube skin, docked and handheld | no | yes |
| GameCube triggers pressed or half pressed | no | no |
| No heap use inside hooks | no | yes |
| Matches and the five-to-eight-player HUD with the sharp skins | no | no |

### Known limits

- Waiting-room practice uses a different HUD and shows no overlay. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.5.0/docs/NRO-ONLY-DESIGN.md)
- The drawings preserve the pad layout, not every original pixel. The Switch skin omits a faint shoulder glow and dark edge fringe; the GameCube skin approximates the shading. [Compare the pictures](docs/media/v050-three-way-gamecube-docked.png)

## v0.4.0

smash-gamepad-overlay v0.4.0 (2026-11-18) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [23.5.0](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [1.12.2](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Download [libsmash_gamepad_overlay.nro](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.4.0/libsmash_gamepad_overlay.nro) and copy it to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace the NRO and keep your config. You may remove the old `sd:/ultimate/mods/smash-gamepad-overlay/ui/` folder.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Install the overlay and four controller skins with one file. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.4.0/docs/NRO-ONLY-DESIGN.md) |
| Keep compatible HUD mods that edit the same layout. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.4.0/docs/NRO-ONLY-DESIGN.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Switch Pro skin and repeat loads | yes | yes |
| GameCube skin | yes | no |
| Coexistence with another HUD mod | no | yes |

### Known limits

Waiting-room practice uses a different HUD and shows no overlay. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.4.0/docs/NRO-ONLY-DESIGN.md)

## v0.3.1

smash-gamepad-overlay v0.3.1 (2026-11-05) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [latest](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [latest](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Extract [smash-gamepad-overlay-v0.3.1-sd.zip](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.3.1/smash-gamepad-overlay-v0.3.1-sd.zip) to the SD card root. The plugin goes to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep the ZIP’s default config at `sd:/ultimate/mods/smash-gamepad-overlay/config.json`. Keep your own config if updating.
4. For a first install, follow the [tagged layout installer](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.1/README.md#install) with your own game dump. Put its generated layout at `sd:/ultimate/mods/smash-gamepad-overlay/ui/layout/info/info_melee/info_melee/layout.arc`.
5. The ZIP’s `sd:/SMASH-GAMEPAD-OVERLAY-README.txt` is for reference. The standalone NRO duplicates the ZIP’s plugin.
6. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace only the NRO. Keep your patched layout and config.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Place the overlay beside P1 in matches and beside the CPU in Training. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.1/README.md) |
| Use the same placement with TrainingRooms and Training Modpack. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.1/README.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| TrainingRooms placement in Training and matches | no | yes |

### Known limits

Waiting-room practice shows no overlay. Missing layout panes disable the overlay. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.1/README.md)

## v0.3.0

smash-gamepad-overlay v0.3.0 (2026-11-01) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [latest](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [latest](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Extract [smash-gamepad-overlay-v0.3.0-sd.zip](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.3.0/smash-gamepad-overlay-v0.3.0-sd.zip) to the SD card root. The plugin goes to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep the ZIP’s default config at `sd:/ultimate/mods/smash-gamepad-overlay/config.json`. Keep your own config if updating.
4. For a first install, follow the [tagged layout installer](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.0/README.md#install) with your own game dump. Put its generated layout at `sd:/ultimate/mods/smash-gamepad-overlay/ui/layout/info/info_melee/info_melee/layout.arc`.
5. The ZIP’s `sd:/SMASH-GAMEPAD-OVERLAY-README.txt` is for reference. The standalone NRO duplicates the ZIP’s plugin.
6. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace only the NRO. Keep your patched layout and config.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Show final inputs using P1’s button mapping, including CPU-pilot inputs. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.0/README.md) |
| Return to physical inputs when the player takes over. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.0/README.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Mapped inputs and CPU handoff | no | yes |

### Known limits

Training Modpack input playback was untested. Unmatched controllers show raw inputs. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.3.0/README.md)

## v0.2.0

smash-gamepad-overlay v0.2.0 (2026-10-31) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [latest](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [latest](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Extract [smash-gamepad-overlay-v0.2.0-sd.zip](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.2.0/smash-gamepad-overlay-v0.2.0-sd.zip) to the SD card root. The plugin goes to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep the ZIP’s default config at `sd:/ultimate/mods/smash-gamepad-overlay/config.json`. Keep your own config if updating.
4. For a first install, follow the [tagged layout installer](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.2.0/README.md#install) with your own game dump. Put its generated layout at `sd:/ultimate/mods/smash-gamepad-overlay/ui/layout/info/info_melee/info_melee/layout.arc`.
5. The ZIP’s `sd:/SMASH-GAMEPAD-OVERLAY-README.txt` is for reference. The standalone NRO duplicates the ZIP’s plugin.
6. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace only the NRO. Keep your patched layout and config.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Show CPU-controlled buttons and stick while CPU Pilot drives P1. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.2.0/README.md) |
| Return to the physical controller when the player takes over. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.2.0/README.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| CPU input and player handoff | no | yes |

### Known limits

CPU inputs use fixed button assignments in this version. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.2.0/README.md)

## v0.1.3

smash-gamepad-overlay v0.1.3 (2026-10-27) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [latest](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [latest](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Extract [smash-gamepad-overlay-v0.1.3-sd.zip](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.1.3/smash-gamepad-overlay-v0.1.3-sd.zip) to the SD card root. The plugin goes to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep the ZIP’s default config at `sd:/ultimate/mods/smash-gamepad-overlay/config.json`. Keep your own config if updating.
4. For a first install, follow the [tagged layout installer](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.3/README.md#install) with your own game dump. Put its generated layout at `sd:/ultimate/mods/smash-gamepad-overlay/ui/layout/info/info_melee/info_melee/layout.arc`.
5. The ZIP’s `sd:/SMASH-GAMEPAD-OVERLAY-README.txt` is for reference. The standalone NRO duplicates the ZIP’s plugin.
6. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace only the NRO. Keep your patched layout and config.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Move the Training overlay to the right of the CPU HUD. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.3/README.md) |
| Select the Training placement during lobby practice. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.3/README.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Training placement and ordinary matches | no | yes |
| Lobby placement | no | no |

### Known limits

Lobby placement and standalone drawing were unverified in this release. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.3/README.md)

## v0.1.2

smash-gamepad-overlay v0.1.2 (2026-10-19) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [latest](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [1.12.1](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Extract [smash-gamepad-overlay-v0.1.2-sd.zip](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.1.2/smash-gamepad-overlay-v0.1.2-sd.zip) to the SD card root. The plugin goes to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep the ZIP’s default config at `sd:/ultimate/mods/smash-gamepad-overlay/config.json`. Keep your own config if updating.
4. For a first install, follow the [tagged layout installer](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.2/README.md#install) with your own game dump. Put its generated layout at `sd:/ultimate/mods/smash-gamepad-overlay/ui/layout/info/info_melee/info_melee/layout.arc`.
5. The ZIP’s `sd:/SMASH-GAMEPAD-OVERLAY-README.txt` is for reference. The standalone NRO duplicates the ZIP’s plugin.
6. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace only the NRO. Keep your patched layout and config.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Point missing-layout hints and skin descriptions to the Rust installer. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.2/README.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Overlay loads in matches and Training | yes | no |
| Missing-layout hint appears | no | no |

### Known limits

The hardware check did not cover precise timing after pause or stock loss. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.2/README.md)

## v0.1.1

smash-gamepad-overlay v0.1.1 (2026-10-17) shows P1’s controller in the HUD for players and capture-card recordings.

### What you need

| Thing | Upstream | Our fork | What the fork changes |
| --- | --- | --- | --- |
| Switch firmware | [latest](https://en-americas-support.nintendo.com/app/answers/detail/a_id/22525) | — | — |
| Super Smash Bros. Ultimate | 13.0.5 | — | — |
| Atmosphère | [latest](https://github.com/Atmosphere-NX/Atmosphere/releases/latest) | [RO cleanup](https://git.syntaxbyexample.com/intpa/atmosphere-ro-cleanup-p1) | Cleans up after a plugin fails to load. |
| Skyline | [latest](https://github.com/skyline-dev/skyline/releases/latest) | [Skyline](https://git.syntaxbyexample.com/intpa/skyline) | Protects the log queue when multiple threads write at once. |
| ARCropolis | [latest](https://github.com/Raytwo/ARCropolis/releases/latest) | [ARCropolis](https://git.syntaxbyexample.com/intpa/ARCropolis) | Rebuilds damaged caches and refreshes shared-file tables when mods change. |

### Install

1. Fully close Smash. In Eden, use its `sdmc` folder for `sd:/`.
2. Extract [smash-gamepad-overlay-v0.1.1-sd.zip](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/releases/download/v0.1.1/smash-gamepad-overlay-v0.1.1-sd.zip) to the SD card root. The plugin goes to `sd:/atmosphere/contents/01006A800016E000/romfs/skyline/plugins/libsmash_gamepad_overlay.nro`.
3. Keep the ZIP’s default config at `sd:/ultimate/mods/smash-gamepad-overlay/config.json`. Keep your own config if updating.
4. For a first install, follow the [tagged layout installer](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.1/README.md#install) with your own game dump. Put its generated layout at `sd:/ultimate/mods/smash-gamepad-overlay/ui/layout/info/info_melee/info_melee/layout.arc`.
5. The ZIP’s `sd:/SMASH-GAMEPAD-OVERLAY-README.txt` is for reference. The standalone NRO duplicates the ZIP’s plugin.
6. Keep `manifest.json` and `SHA256SUMS.txt` on your computer if you want to verify the download.

**Update.** Replace only the NRO. Keep your patched layout and config.

**Uninstall.** Remove the NRO and the overlay’s `sd:/ultimate/mods/smash-gamepad-overlay/` folder. Back up custom skins or settings first.

### What changed

| Change | Guide |
| --- | --- |
| Reduce the plugin from 140 KiB to 112 KiB. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.1/README.md) |
| Reduce memory use when showing button inputs as text. | [Details](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.1/README.md) |

### Tested on

| Feature | Hardware | Eden |
| --- | --- | --- |
| Smaller overlay in gameplay | no | no |

### Known limits

Only build and host checks were recorded for this version. [Guide](https://git.syntaxbyexample.com/intpa/smash-gamepad-overlay/src/tag/v0.1.1/README.md)
