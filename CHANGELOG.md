# Changelog

## Unreleased (0.5.0)

- **A crisp gamepad.** The two textured skins are redrawn as the project's own vector art and each is rasterised at
  exactly the size it is drawn, once for 1080p (docked) and once for 720p (handheld). The plugin places the pad at
  scale 1 on the pixel grid, so every texel lands on one screen pixel. Up to v0.4.0 the pad was a 1280 x 968
  texture drawn 4.3 times smaller (6.5 times in handheld) through a bilinear sampler, which blurred it and broke
  up the button letters.
- Buttons read at a glance: a released button shows its letter on the pad; a pressed one turns light with a dark
  letter. Pressed buttons no longer grow by 5 %, and the faint overlay on released buttons is gone.
- The skin names in `config.json` are unchanged (`switch_pro_alt_builtin`, `gamecube_tron_builtin`); the pad keeps
  its place and size (294 x 222 pixels at 1080p, was 296 x 223). In matches with five to eight players it is that
  same size (was 269 wide).
- An old patched `layout.arc` that is still installed keeps working: the plugin adds the new skins to it.
- Less memory: the skins add 1.2 MB of textures to the HUD layout while it loads (was 2.6 MB), and the plugin file
  is smaller.
- The skins are built into every build: `tools/crisp_skin.py` makes `assets/skins/sgpo-skins.bin` from the SVGs in
  `assets/skins/`, and `SGPO_SKIN_BLOB` is only needed to embed another blob.

## v0.4.0 (2026-11-18)

- **Install just the NRO.** No `layout.arc` is needed any more. When the game loads its match HUD layout
  (`info_melee`), the plugin adds its own panes to the layout ARCropolis hands it, in place, through ARCropolis's
  file callback. A HUD mod that changes the same layout now works alongside the overlay instead of replacing it.
- **The RetroSpy skins are built in too.** `switch_pro_alt_builtin` and `gamecube_tron_builtin` work with just the
  NRO: the plugin adds their panes, materials and textures the same way. With the same `config.json`, the overlay
  looks as it did with the installer's patched layout.
- If another mod has reshaped the HUD's texture archive or layouts so the skins cannot be added, the default panes
  still go in and the log says why (`skins=0 … skin_error=…`).
- An old patched `layout.arc` that is still installed keeps working: the plugin finds its panes already there and
  leaves the file alone.
- If the merge cannot run (no ARCropolis, or a layout it does not recognise), the game gets its layout unchanged
  and the overlay stays off; the log says why (`layout merge: …`).
- The plugin is larger: 444 KiB (448 KiB of memory, was 104 KiB), mostly the compressed skin textures (288 KiB).
  While the HUD layout loads, ARCropolis's buffer for it is about 5 MB, as with the installer's patched layout.
- Release builds embed the skins from `tools/skin_blob.py`'s output (`SGPO_SKIN_BLOB`); a build without it has the
  default skins only.
- Tested in Eden only; not yet tested on a Switch. Details: `docs/NRO-ONLY-DESIGN.md`.

Earlier releases: [docs/STATUS.md](docs/STATUS.md).
