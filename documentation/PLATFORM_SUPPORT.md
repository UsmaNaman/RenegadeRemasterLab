# Platform support

Legend: ✅ works and is tested · 🧪 experimental · 🔬 researching · ⛔ not feasible or out of scope · — not started

| Platform | Identify | Inspect | Extract | Convert | Enhance | Replace/Rebuild | Emulator test |
|---|---|---|---|---|---|---|---|
| Original Xbox (XISO / Redump) | ✅ | ✅ | — | — | — | 🔬 | 🔬 xemu (custom Vulkan build) |
| Halo 2 (Xbox) | ✅ xbox.halo2 | ✅ maps, tags, signatures | ✅ textures (including P8 and 3D), models, levels, animations | ✅ PNG, glTF | ✅ Real-ESRGAN upscaling, normal-map repair | ✅ whole-game xemu texture packs; 🧪 native-size texture injection into a disc copy | ✅ patched xemu (Vulkan) on M1 Pro |
| PS2 (parked) | 🧪 sony.ps2 | 🧪 sony.ps2 | — | — | 🧪 upscaling of PCSX2 texture dumps | 🧪 PCSX2 texture packs | 🧪 PCSX2 2.8.2: Need for Speed Underground 2 |
| PS1 (parked) | 🧪 sony.ps1 | 🧪 sony.ps1 | — | — | — | 🔬 via DuckStation / mkpsxiso | — |
| Xbox 360 (parked) | — | — | — | — | — | ⛔ for now | 🧪 macXenos 1.0 on M1 Pro: Halo Reach main menu at 30 fps; Halo 3 campaign cutscene plus in-game menus at ~44 fps; Max Payne 3 opening scene at 33 fps |

Known limitations:
- RRL never handles keys, BIOS or encrypted content. You supply dumps of your own hardware and games.
- Halo 2 extraction does not cover DXT volumes, floating-point textures, overlay animations or blend screens.
- Halo 2 texture packs leave HUD meters, scope masks, vector lookup cubes, the font cache, render targets and video as the original. See the [remaster status](platforms/halo2_xbox_remaster.md).
- Halo 2 injection handles native-size 2D DXT1/3/5 and supported uncompressed textures only.
- Upscaled video cannot be put back into a game yet (paused).
- PS1 and PS2 identify/inspect are tested on synthetic images only. The PS2 texture pack has had one first pass on one game.
- Halo 2 map edits that keep data the same size boot in xemu once RRL recomputes the signature (tested 2026-11-15). Edits that resize data need offset fixups, which aren't implemented yet.
- All macOS Xbox 360 emulators are young community forks. First M1 Pro result (2026-11-15): Halo: Reach in macXenos 1.0 (Metal) reaches the main menu at 30 fps with a 1.7 GB footprint. Sustained gameplay performance is untested.
