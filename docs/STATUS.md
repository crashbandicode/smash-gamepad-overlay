{% raw %}
# Overlay status

The [v0.5.0 install guide](../README.md#current-release) covers the current one-file release.

**Hardware tested:** The v0.5.0 code ran on a Nintendo Switch across four boots in an 8.5-hour session on December 5, 2026, with no crash or hang.

The release before it, v0.4.0, had its Switch Pro and GameCube skins checked on hardware on November 18, 2026.

<details>
<summary>v0.5.0 build comparison</summary>

| Copy | Build commit | NRO SHA-256 |
| --- | --- | --- |
| Switch card | `81d819f12fca86f7704b73241b8511a4df9ca40c` | `7caead89a5a6f2eb544595464cd2073130395624dc09bb23033c72a597c34ce7` |
| Published release | `26c9375932fc42751842df3fd9110c5b70751ff7` | `c367d55c9ee8d7d8375f6fa24c6cc8a1a87e349ccd723ad0e497307434f7af61` |

Both NROs are 401,408 bytes. The byte comparison found 39 differences: the seven-byte embedded commit at offset `0x539ef` and the 32-byte derived NRO build ID at `0x40..0x5f`. All executable bytes and other data match. The December 2, 2026 history rewrite changed the build's commit identity.

</details>

For earlier downloads, see the [release history](../CHANGELOG.md). Before the first published download listed there, the v0.1.0 overlay ran in matches and Training on Switch and in Eden on October 14, 2026.

## v0.5.0: the same gamepad, sharp, and no heap use in hooks; tested in Eden on November 28, 2026

Both textured skins are v0.4.0's art kept as vector shapes, fitted to the pixel grid of each size and drawn one texel per pixel ([how](TECHNICAL.md#textured-skins-drawn-at-their-own-size)). The plugin's hooks use no heap ([how](TECHNICAL.md#hooks-use-no-heap)).

- **Builds:** the Eden session of November 28 ran the code of this release. The before and after pictures were taken a few commits earlier (`1f9d987f`), with the same skin pictures byte for byte and without the heap change.
- **Where:** Eden at 1x on one computer, Smash 13.0.5, with the plugins of the operator's card, TrainingRooms and its hardware bridge; Training with Mario and Link on Final Destination. v0.4.0 was run the same way the day before, for the before and after frames; the sessions differ only in the overlay's NRO.
- **What was seen:** the Switch-style pad and, pinned in `config.json`, the GameCube-style pad, docked (1920 x 1080 frames) and handheld (1280 x 720 frames, switched during the match), with nothing held and with buttons, shoulder buttons and sticks held, over three match loads. The pad is where v0.4.0 put it, with clean edges and readable letters; the README's pictures are from these frames.
- **Layout load:** the plugin's merge of its panes and skins into the HUD layout took about 0.1 to 0.25 s per match load; `skin_error=0` every time.
- **Heap in hooks:** `hook_heap_allocations=0` on every diagnostic and reset line of the session.
- **Sizes against v0.4.0:** NRO 454,656 → 401,408 bytes (53,248 smaller); `.bss` 4,096 → 4,096; skin pixels added to the HUD layout at load 2,572,288 → 2,826,240 bytes (the pad sprites have a clear pixel round them, and a GameCube trigger has three sprites).
- **Not tested in Eden:** GameCube triggers pressed or half pressed (the bars follow only a GameCube controller's analog triggers, which the Eden sessions did not have; the three trigger sprites are covered by host tests); matches, including the five-to-eight-player HUD and its smaller sets; the pad drawn in a match's root layout; a real GameCube controller choosing its skin.
- **Known differences from v0.4.0:** a GameCube trigger grows in three steps between a light and a full press instead of smoothly. When the pad has to be drawn in a match's root layout (P1's HUD part not found), it is the size it has beside P1's HUD (298 pixels wide at 1080p); v0.4.0 drew it 538 wide there. The pad is redrawn from traced shapes, so it is not the old picture pixel for pixel; no test measures the difference, the pictures show it.

{% endraw %}
