# Texture remaster status: Halo 2 (original Xbox, retail) in xemu

How far RRL's texture pack pipeline goes for this game, what is deliberately left as the original, and
why. Every pack is built from the owner's own disc; no game data is in this repository. Status as of
2026-11-22 (pack v11, reproducible from code).

## Pipeline
`rrl extract --only textures --export` → `rrl upscale --packable-only` (Real-ESRGAN 4x, local) →
`rrl pack build` → the owner's patched Vulkan xemu, run with `XEMU_TEXTURE_PACK_DIR`. The patches are in
`patches/xemu/` (0105 indexed, 0106 linear, 0107 cube). Coverage is checked with `rrl pack coverage DUMP PACK`
on a live texture dump (`XEMU_TEXTURE_DUMP_DIR`).

## What is replaced
| Kind | Format in the game | Pack payload | Notes |
|---|---|---|---|
| Surfaces, characters, decals, screens | DXT1/3/5, A8R8G8B8 and other swizzled 2D | BC1/BC3 at 4x (Lanczos mips) | Key is the xemu content hash over every plausible level count |
| Streamed or distant bindings | the same textures bound from mip 1 or 2 | the same image, downscaled 2^k | `xemu_sub_hashes` (C21) |
| Bump maps | P8 bump (palette) | RRT1 (uncompressed), normals renormalised | `--bump-max-side` caps them |
| Lightmaps | P8 | RRT1 at 2x guest size | BC1's 5:6:5 rounding tinted dark lightmaps green |
| HUD and menu art | linear (rect) A8R8G8B8 / A4R4G4B4 | BC3 at 4x; HUD bitmaps RRT1 (their channels are separate masks) | rect coordinates are scaled by `pack_scale` in xemu |
| Reflections | cube maps, DXT1 / A8R8G8B8 | six faces, face-major, BC1/BC3 | each face is upscaled on its own; seams are measured mild (median step 6/255 against 4/255 in the originals) |

## Deliberately left as the original
| What | Why |
|---|---|
| HUD meters (everything in the HUD `meters/` folder: shield, ammo and battery bars and their backings) | They are fill-order ramps that the game thresholds; upscaling and BC rounding gave a stepped shield bar |
| HUD scope overlays (battle rifle, sniper, beam rifle, binoculars) | 1 px line pieces stretched into place; upscaling dashed the lines and its edge pixels stretched into streaks |
| Vector normalisation cubes (on disc and generated at runtime) | They are unit-vector lookup tables, not pictures; upscaling bends the vectors |
| Font glyph cache (256x256 linear A4R4G4B4) | It is rebuilt every frame from fixed-pixel fonts in `maps/fonts/`; no stable hash exists. An alpha-sharpening shader was tried and gave no visible gain |
| Render targets, placeholders of 16 px or less | Not texture data, or too small to matter |
| Video (Bink intro, attract mode, credits) | A separate track (paused) |

## Verified in game (owner's disc, M1 Pro, surface_scale 3)
- Cairo Station, same route, v7 then v8: larger DXT textures left uncovered went from 37 to 0, and P8 coverage
  went from 173/202 to 152/152.
- Frame pacing: same 30 fps cap as without a pack; p95 52.5 ms against 54.9 ms without. The remaining dips are
  xemu's own and appear without a pack too.
- Widescreen: the EEPROM flag 0x00010000 is honoured. The game renders anamorphic 16:9, and only the HUD is
  stretched, as on hardware. Use `aspect_ratio = '16x9'`; `auto` shows 4:3, because the game never writes
  xemu's widescreen GPIO.
- Scope darkening (battle rifle, sniper) needs depth that matches exactly between passes. Metal fast-math
  broke that and drew a staircase. Patch 0108 turned fast-math off; patch 0109 takes depth from an
  invariant `gl_Position` instead, so fast-math stays on. Frame times equal or better once Metal's shader
  cache is warm; the first run of a new build hitches while shaders compile.
- Owner play session (10 min, Cairo Station): no visual faults found across 31 sampled frames.
- Pack v11 (2026-12-08, owner, controller): battle rifle scope and cube-map reflections look right; no seams.

## Open
- Sharper text needs an engine or emulator text hook (parked).
