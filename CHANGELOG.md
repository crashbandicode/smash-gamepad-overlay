# Release history

## Unreleased (0.5.0)

- **The same gamepad, sharp.** The two textured skins look exactly as they did in v0.4.0: the same art, shapes,
  colours, labels and sizes, the same faint released buttons and the same pressed look. Only the blur is gone.
  Up to v0.4.0 the pad was a 1280 x 968 texture that the game drew 4.3 times smaller (6.5 times in handheld)
  through a bilinear sampler, which smeared it and broke up the button letters (the B read as an R). Now the
  original art is scaled once, offline, with a high-quality filter to the exact pixels it is drawn at, for
  docked (1080p) and handheld (720p), for the normal HUD and the five-to-eight-player HUD, and the plugin draws
  it one texel per pixel.
- The skin names in `config.json` are unchanged (`switch_pro_alt_builtin`, `gamecube_tron_builtin`), and the pad
  is where it was, to the pixel in Training and within a pixel and a half elsewhere.
- An old patched `layout.arc` that is still installed keeps working: the plugin adds the new skins to it.
- No log line is formatted on the heap in the pad's placement path.
- The skins are built into every build from `assets/skins/sgpo-skins.bin`; `tools/crisp_skin.py` makes it and the
  eight draw-size atlases from the full-resolution originals, which stay out of the repository.
- **No heap use inside hooks.** The log, the skin config read at match start and the hide-flag check no longer
  allocate or go through std's file calls. Capture borrows panes without allocating game handles. Overlay
  lines go only to `sd:/smash-gamepad-overlay.log`, not to Skyline's TCP log. The Rust
  allocator diagnostic reports `hook_heap_allocations=`, which must stay 0.
- Nothing changes on screen. Log lines longer than 640 bytes are cut, and only the first 4,096 bytes of
  `config.json` are read.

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
