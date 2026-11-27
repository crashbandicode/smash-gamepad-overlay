# Overlay status

The [v0.4.0 install guide](../README.md#current-release) covers the current one-file release. Switch Pro and GameCube skins were checked on hardware on November 18, 2026. The Switch Pro skin and repeated loads were also checked in Eden.

For earlier downloads, see the [release history](../CHANGELOG.md). Before the first published download listed there, the v0.1.0 overlay ran in matches and Training on Switch and in Eden on October 14, 2026.

## Unreleased 0.5.0: the same gamepad, sharp; tested in Eden on November 27, 2026

Both textured skins are v0.4.0's art, scaled offline to the pixels they are drawn at and drawn one texel per pixel ([how](TECHNICAL.md#textured-skins-drawn-at-their-own-size)). The Eden sessions below tested `e76f1d63`.

- **Where:** Eden at 1x on one computer, Smash 13.0.5, with the plugins of the operator's card, TrainingRooms and its hardware bridge; Training with Mario and Link on Final Destination. One session with this build and one with v0.4.0 right after, for the before and after frames; the two differ only in the overlay's NRO.
- **What was seen:** the Switch-style pad and, pinned in `config.json`, the GameCube-style pad, docked (1920 x 1080 frames) and handheld (1280 x 720 frames, switched during the match), with nothing held and with buttons, shoulder buttons, triggers and sticks held. The pad looks as in v0.4.0, with clean edges and readable letters.
- **Pixel check:** in each unscaled frame the pad was composed from the committed atlas the way the plugin draws it and compared pixel by pixel wherever the pad is opaque and no stick cap can be. Every pixel was within 2 of 255, and the pad's root was on the pixel v0.4.0 used (1110, 930 docked; 740, 620 handheld). Switch-style: 34,068 pixels docked and 14,412 handheld with nothing held; 34,190 and 14,477 with A, B and ZR held. GameCube-style: 18,549 and 7,912.
- **Against the original art:** `python3 tools/crisp_skin.py report` compares every state (nothing pressed, each button pressed) of every set with v0.4.0's picture composed from the full-resolution art: the largest difference is 6.3 of 255, in a few faint edge pixels.
- **Frame rate:** Eden's `game_fps` over 20 s was 60.0, 59.95 and 60.0 with the overlay shown and 59.95 and 59.95 with it hidden by `HIDE_TRAINING_GAMEPAD`; no sample was below 58.9. No cost shows from drawing the overlay.
- **Sizes against v0.4.0:** NRO 454,656 → 532,480 bytes (+77,824: eight draw-size RGBA8 atlases take more room than the old BC7 textures); `.bss` 4,096 → 4,096; texture bytes added to the HUD layout at load 2,572,288 → 2,572,288.
- **Not tested in Eden:** matches, including the five-to-eight-player HUD and its smaller sets; a real GameCube controller choosing its skin; a Switch.
- **Known difference from v0.4.0:** when the pad has to be drawn in a match's root layout (P1's HUD part not found), it is the size it has beside P1's HUD (296 pixels wide at 1080p); v0.4.0 drew it 538 wide there.
