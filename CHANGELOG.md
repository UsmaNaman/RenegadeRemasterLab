# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [0.1.0a4] - 2026-12-08

The whole of Halo 2 now gets a texture pack, and I've played it on my M1 Pro to check the fixes below.

### Added

- `rrl pack build` covers more of what the game draws: indexed (P8 and P8-bump) textures keyed by
  data plus palette, pitched linear textures, cube maps from six ordered face mip chains, and extra
  keys for bindings that start at mip 1 or 2. Oversized replacements are capped to the pack limit.
- `rrl pack coverage DUMP_DIR PACK_DIR` compares an xemu texture dump with a pack (`--json` for a
  versioned report).
- xemu patches 0105-0108: pack replacement for indexed, linear and cube textures, and MoltenVK
  fast-math off by default on macOS.
- README walkthrough from a registered disc to a whole-game xemu texture pack.
- A standalone project website in `website/`.

### Changed

- Adapters can flag textures `upscale: skip` (pixels that are data, such as Halo 2 HUD meter ramps,
  scope masks and vector lookup cubes) or `pack_format: uncompressed` (Halo 2 HUD art and
  lightmaps). `rrl upscale` and `rrl pack build` honour the flags; enhancement code holds no game
  names.

### Fixed

- Halo 2 battle rifle scope drew a staircase edge: Metal fast-math broke the depth precision xemu
  relies on. Fixed by patch 0108 and by the launch scripts.
- HUD shield bar edge, grenade icon speckle and dashed scope lines caused by upscaling or BC
  compression of HUD data textures.
- Green-tinted lightmaps from DXT1 compression (now packed uncompressed at 2x).

## [0.1.0a3] - 2026-11-19

### Fixed

- `scripts/publish.py` failed on Windows: text-mode stdin turned tag data line endings into CRLF.

## [0.1.0a2] - 2026-11-19

### Added

- `rrl normals fix` restores unit-length normal maps after upscaling or editing;
  `rrl normals from-height` generates tangent-space normal maps from height or luminance.
- `rrl pack pcsx2` builds a PCSX2 texture replacement folder from a dump and edited PNGs
  (PS2 groundwork; not yet tested in the emulator).
- `rrl upscale --pngs IN OUT` upscales a plain PNG folder without a registered source.
- `scripts/publish.py` publishes audited, squashed updates with a no-reply identity;
  `scripts/release_audit.py` gains `--ref`, `--since` and `--publish`.
- Opt-in `.githooks/pre-push` identity guard.

## [0.1.0a1] - 2026-11-19

First public alpha: the Halo 2 extraction and texture workflows I'd been using privately.

### Added

- Halo 2 (original Xbox) extraction with `rrl extract`: bitmaps to PNG, render models, level geometry
  with lightmaps, and animations to glTF 2.0. A Blender import toolkit lives in `scripts/blender/`.
- `rrl upscale`: Real-ESRGAN enhancement of an extraction export, deduplicated and resumable.
- `rrl pack build`: xemu texture packs keyed by xemu's texture hash, for the patched xemu in
  `patches/xemu/`.
- `rrl inject`: writes replacement textures into a new disc copy. It handles one texture or a whole
  export, covers DXT1/3/5 (including DXT1 cutout alpha) and uncompressed 2D formats, re-signs maps
  and validates them. The original image is never modified.
- `rrl video remaster`: deinterlaces, upscales and re-encodes pre-rendered video (resumable).
- `rrl perf report`: summarises frame timing from the patched xemu, with run-to-run comparison.
- Identify and inspect support for PS1/PS2 ISO9660 images.
- `scripts/release_audit.py`: scans git history for game data, local paths and personal details.
- Installable `rrl` CLI with four built-in adapters and bundled SQLite migrations.
  The optional `packs` extra adds xxhash for xemu texture packs.
- Core package: workspace config, hashing, logging and read-only source registration.
- SQLite schema with migrations, content-addressed blob store and provenance records.
- Adapter API (`rrl.api`, API version 1) and entry-point registry (`rrl.adapters`) with
  capability checks and failure isolation.
- CLI: `rrl doctor`, `rrl source add|list`, `rrl identify`, `rrl inspect`.
- Pre-commit hooks and CI on macOS 15 (arm64) and Ubuntu, including a check that blocks
  game data, firmware and keys.
- Contributing guide, Code of Conduct (Contributor Covenant 3.0), security policy,
  legal stance, issue forms and pull request template.
