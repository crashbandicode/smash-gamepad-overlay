# Overlay status

The [v0.4.0 install guide](../README.md#current-release) covers the current one-file release. Switch Pro and GameCube skins were checked on hardware on November 18, 2026. The Switch Pro skin and repeated loads were also checked in Eden.

For earlier downloads, see the [release history](../CHANGELOG.md). Before the first published download listed there, the v0.1.0 overlay ran in matches and Training on Switch and in Eden on October 14, 2026.

## Unreleased 0.5.0: the crisp gamepad, tested in Eden on November 27, 2026

Both textured skins were redrawn and are now drawn at exactly their textures' size ([how](TECHNICAL.md#textured-skins-drawn-at-their-own-size)). The build tested is `08eeca2a`; the commits after it change documents and pictures only.

- **Where:** Eden, Smash 13.0.5, with the plugins of the operator's card, TrainingRooms and its hardware bridge; Training with Mario and Link on Final Destination. One session with v0.4.0 for the "before" frames and one with this build.
- **What was seen:** the Switch-style pad and, pinned in `config.json`, the GameCube-style pad, docked (1920 x 1080 frames) and handheld (1280 x 720 frames, switched during the match). Buttons, shoulder buttons, triggers and both sticks light and move.
- **Pixel check:** in an unscaled frame, every pixel of the released pad that no other pane can cover was compared with the committed atlas. Switch-style: 23,344 pixels at 1080p and 9,886 at 720p, all within 1 of 255. GameCube-style: 13,682 and 5,676 pixels, all equal. The pad's centre was on the 3-unit grid in both modes.
- **Frame rate:** Eden's `game_fps` over 20 s with the overlay shown was 31.6, 59.8 and 53.5 in three samples, and 29.7 and 59.6 with it hidden by `HIDE_TRAINING_GAMEPAD`, on a computer that other emulators were loading: it followed the computer, not the overlay.
- **Sizes against v0.4.0:** NRO 454,656 → 249,856 bytes; `.bss` 4,096 → 4,096; texture bytes added to the HUD layout at load 2,572,288 → 1,204,224.
- **Not tested:** a normal match; matches with five to eight players (the compact HUD, where the pad is now 294 units wide instead of 269); the root-layout placement (there the old pad was 538 wide and the new one is 294; that placement was not seen in Training); a real GameCube controller choosing its skin; a Switch.
