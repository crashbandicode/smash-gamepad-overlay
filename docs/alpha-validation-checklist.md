{% raw %}
# Alpha Validation Checklist

Use this checklist before treating the current square-pane visual overlay as a stable baseline for visual polish.

## Match Flow

- Start a match and confirm the visual overlay appears before or by `GO`.
- Pause and unpause, then confirm button highlights and stick dots still update.
- Lose a stock and confirm the overlay remains visible and responsive.
- Finish the match and confirm there is no crash or hang on results/loadout transitions.
- Return to character select, start another match, and confirm the overlay reappears.

## Controllers

- Pro Controller: confirm A/B/X/Y, L/R/ZL/ZR, L3/R3, Plus/Minus, d-pad, and both stick dots update.
- GameCube controller: confirm face buttons, L/R trigger values where mapped, and both stick dots update.
- Handheld/Joy-Con, if available: confirm the overlay updates (while the CPU pilot drives P1, the log may show one `final-input no player for npad …; using raw HID` line).

## Missing layout

- Test once with the patched layout missing or stale and confirm the HUD path logs one missing-pane message and stays inactive (there is no `DebugText` fallback since 2026-11-05).
- Confirm missing visual panes are not searched/logged repeatedly every frame.

## Training plugins (Training Modpack, TrainingRooms, none)

- Install the patched layout as a normal Smash data replacement at `ui/layout/info/info_melee/info_melee/layout.arc`, built with the Rust installer (`tools/sgpo_installer`, SD zip or SD-root files; see the README's Install section).
- The older Python path stages `local-assets/modified/info_melee/layout.arc` with `python tools/stage_arcropolis_layout.py`, then `target/arcropolis/smash-gamepad-overlay` is copied to `sd:/ultimate/mods/`.
- Build SGPO with default settings.
- Confirm the runtime log build ID has the expected git change-count prefix and local build number.
- Confirm this plugin logs `rendering in the match HUD's player parts (HUD path); other plugins are not looked up`, with or without a training plugin.
- Confirm Training Modpack does not show `Failed to find offset for LAYOUT_ARC_MALLOC` or `Could not find pane TrModInputLog`.
- Start a non-training match and confirm the visual overlay appears dim by default, then updates with controller input.
- Enter Training mode without `sd:/ultimate/mods/smash-gamepad-overlay/HIDE_TRAINING_GAMEPAD` and confirm SGPO renders alongside the training plugin (or with none).
- Create an empty `sd:/ultimate/mods/smash-gamepad-overlay/HIDE_TRAINING_GAMEPAD`, start a new Training session (the flag is re-read at every match start, so no relaunch), and confirm SGPO stays inactive only in Training mode.
- Remove `HIDE_TRAINING_GAMEPAD`, start a new Training session, and confirm SGPO renders in Training mode again.
- Leave Training mode, start another non-training match, and confirm SGPO renders again.
- If the overlay does not appear, check whether the log shows `non-draw HUD path captured skin` or a missing `sgpo_root` message.
- If the log says `sgpo_root` is missing and `original_set_rep_01=true`, the loaded P1 HUD parts layout is unpatched; check the ARCropolis layout mod path.
- A missing data-replacement layout should log once and stay inactive.

{% endraw %}
