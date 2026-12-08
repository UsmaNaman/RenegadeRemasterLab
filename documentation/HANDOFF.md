# Task briefs for code-only agents (Codex)

Each task is self-contained and needs no game data. Rules: `AGENTS.md`. One task per branch
(`codex/<id>`); the lead reviews before merge. Status: open unless marked otherwise.

## C1: README and usage guide (done, merged 2026-11-18)
- **Goal:** a README a new user can follow: what RRL is, what it does today, install, a walkthrough.
- **Files:** `README.md`; optionally a new `documentation/USAGE.md`.
- **Sources of truth:** `rrl --help` and each subcommand's `--help`, `ROADMAP.md`, `documentation/`
  (platforms/halo2_xbox.md, TECHNICAL_DECISIONS.md), `LEGAL.md`.
- **Must include:** the code-only/no-assets policy; "bring your own legally owned disc"; supported
  formats and known limits (copy them from the docs, mark nothing as working that the docs do not);
  the walkthrough `rrl doctor` → `rrl source add` → `rrl identify`/`inspect` → `rrl extract --only
  <maps> textures models levels animations --export DIR` → opening .glb in Blender
  (`scripts/blender/halo2_lightmaps.py`).
- **Never:** use the word Halo in a title, heading-as-branding or logo; only descriptively.
- **Done when:** every command shown exists with those flags (check `--help`), and the doc checks pass.

## C2: Packaging and clean install (done, merged 2026-11-18)
- **Goal:** `pipx install git+<repo>` and `uv tool install .` both give a working `rrl`.
- **Files:** `pyproject.toml`, `CHANGELOG.md`, possibly `src/rrl/__init__.py` (version source).
- **Do:** set version `0.1.0a1`; check extras (`packs` etc.) are optional; check package data (if any)
  is included; add a test that the installed entry point runs `rrl --help` and `rrl doctor`
  (doctor must not need a disc).
- **Done when:** a fresh venv install from a built wheel runs `rrl --help`; report the wheel contents.

## C3: CI on Linux and Windows (done, merged 2026-11-18)
- **Goal:** the test suite passes on ubuntu-latest, windows-latest and macos-latest, Python 3.12 and 3.13.
- **Files:** `.github/workflows/ci.yml`; source/test fixes for portability only (paths, line endings,
  file locking, `os.sep`).
- **Note:** the repo has no remote yet; validate the workflow syntax (e.g. `actionlint` if available
  via uv/pipx, else careful review) and make the code portable. Report anything you could not run.
- **Never:** skip or delete tests to make them pass; mark a skip only with a stated reason.

## C4: Release audit script (done, merged 2026-11-18)
- **Goal:** `scripts/release_audit.py`, a read-only check over the whole git history (all commits,
  not just HEAD) before going public.
- **Reports:** absolute home paths (`/Users/<name>`), e-mail addresses, files whose bytes match the
  game-data magic checks in `scripts/check_no_game_data.py` (reuse it), binaries over 1 MB, secrets
  patterns (keys, tokens). Output: a table per finding with commit, path, line; exit 1 on findings.
- **Tests:** synthetic temporary git repos built in the test.
- **Never:** rewrite history or change existing files' content outside the script and its test.

## C5: `rrl inject` command (done, merged 2026-11-18)
- **Goal:** CLI over `rrl.adapters.xbox_halo2.inject.inject_texture`:
  `rrl inject <source> --map M --tag T --index I --image PNG --out COPY.iso`.
- **Behaviour:** refuse if `--out` exists or equals the source path; make the copy (APFS clone via
  `cp -c` on macOS when available, else a normal copy), inject, run inside
  `store.provenance.operation(...)` with the parameters, report the Injection result. Never open the
  source for writing.
- **Files:** `src/rrl/cli/main.py` (+ a small helper module if needed), tests under `tests/unit/`
  using the synthetic disc from `tests/unit/test_halo2_inject.py`.
- **Done when:** tests cover success, existing `--out`, `--out` == source, wrong image size (no copy
  left behind or clearly reported), and provenance recorded.

## C6: ISO9660 container + PlayStation 1/2 identify/inspect adapters (large) (done, merged 2026-11-18)
- **Goal:** Phase 5/6 groundwork. RRL can register, identify and inspect PS1 and PS2 disc images,
  read-only, exactly like the Xbox path (`containers/xdvdfs.py`, `adapters/xbox_original/`).
- **Research first (public specs only, cite URLs in the docs):** ECMA-119 (ISO9660) volume descriptors,
  path table/directory records, both-endian fields; Joliet not needed. CD sector modes: 2048-byte ISO
  sectors, 2352-byte raw sectors (Mode 1 and Mode 2 Form 1/XA, 16-byte sync+header, 8-byte subheader
  for Mode 2), and `.cue` sheets naming `.bin` tracks (track 1 data only). PS2 DVDs are plain 2048-byte
  ISO9660 (UDF bridge can be ignored). `SYSTEM.CNF`: PS1 `BOOT = cdrom:\\SLUS_xxx.xx;1`, PS2
  `BOOT2 = cdrom0:\\SLUS_xxx.xx;1` plus `VER`, `VMODE`. Serial prefixes -> region (SLUS/SCUS = NTSC-U,
  SLES/SCES = PAL, SLPS/SLPM/SCPS = NTSC-J; document the table as [M] unless sourced).
- **Build:**
  1. `src/rrl/containers/iso9660.py`: `Iso9660Image` with the same shape as `XdvdfsImage`
     (`entries()`, `open(path)`, `locate(path)` returning byte extents in the *image file*), sector
     layout detection (2048 / 2352 Mode 1 / 2352 Mode 2), and a `.cue` resolver. Bounds-check every
     field; malformed input raises a clear error; directory loops and absurd sizes cannot hang.
  2. `src/rrl/adapters/sony_ps1/` and `src/rrl/adapters/sony_ps2/`: `identify` (platform, serial as
     title id, region, title from serial if no name source) and `inspect` (layout, sector mode, file
     list summary, SYSTEM.CNF fields, boot executable size). Declare only the capabilities implemented.
     Register them in `pyproject.toml` under `rrl.adapters` (`sony.ps1`, `sony.ps2`).
  3. Make sure `rrl source add`, `rrl identify` and `rrl inspect` work with them (check `rrl/cli`).
  4. `documentation/platforms/ps1.md` and `ps2.md` with [V]/[M] facts and URLs.
- **Tests (synthetic only):** an in-code ISO9660 builder in `tests/fixtures/` (like `xbox_builder.py`)
  producing 2048-byte images, 2352-byte Mode 1 and Mode 2 raw images, and a cue+bin pair; nested
  directories; files spanning many sectors; both PS1 and PS2 SYSTEM.CNF variants; malformed cases
  (bad descriptor, extent past end, directory cycle, truncated cue) raise clear errors; the registry
  contract test accepts both adapters; the Xbox adapters still win on Xbox images and do not claim
  PS discs (and vice versa).
- **Never:** read any real disc image or file outside the repo; add dependencies (stdlib + struct);
  touch the Xbox/Halo 2 code beyond registry wiring.
- **Done when:** all AGENTS.md checks pass and `rrl identify`/`rrl inspect` on the synthetic PS1 and
  PS2 images (in a test) print the expected platform, serial and region.

## C7: Blender toolkit for RRL exports (large) (done, merged 2026-11-19)
- **Goal:** one headless-capable Blender importer that turns any RRL .glb (model, level, first-person
  scene) into a ready-to-use scene, replacing the ad-hoc `scripts/blender/halo2_lightmaps.py`.
- **Allowed:** running Blender (`blender -b --python ...`, /Applications/Blender.app, 5.x) on
  **synthetic** .glb files your tests generate with `rrl.processors.gltf.Gltf` and the existing test
  fixtures. Still never open real exports, `~/RRL-Workspace` or game data.
- **Inputs to support** (read the producers to match exactly: `adapters/xbox_halo2/render_model.py`,
  `structure_bsp.py`, `animation.py`, `documentation/platforms/halo2_xbox.md`):
  node extras `lightmap_uri` + TEXCOORD_1; material `alphaMode` MASK/BLEND; material extras
  (`template`, `bitmaps`, `diffuse_source`); nodes named `region:permutation`; animation extras
  (`type` base/replacement, `frames`, `fps`, `root_motion` {frame_info, deltas}).
- **Build** `scripts/blender/rrl_import.py` (plain bpy script, optionally also an add-on wrapper):
  1. Import the .glb; lightmaps as today (object-linked material copies, diffuse x lightmap), but keep
     alpha: MASK -> alpha clip, BLEND -> blended, via the diffuse alpha.
  2. Variants: one collection per region; only the first permutation of each region visible.
  3. Animations: every clip as an NLA strip on its armature (muted except one chosen with `--clip`);
     replacement clips on a second NLA track with blend type REPLACE; optional `--root-motion` bakes
     the extras deltas onto the armature object (dx forward, dy left, dz up, dyaw radians; wrap dyaw to
     (-pi, pi]; per halo2_xbox.md) and documents the [M] accumulation order.
  4. `--textures DIR`: relink every image whose relative path exists under DIR (for upscaled PNGs),
     reporting how many were swapped.
  5. `--preview OUT.png`: frame the visible geometry and render one Workbench texture still (and
     `--turntable N` for N frames).
  6. Print a JSON report (objects, materials, images relinked, clips, warnings) as the last stdout line.
- **Tests:** `tests/blender/` run Blender headless on synthetic glbs and assert on the JSON report;
  skip cleanly (pytest.skip with reason) when no `blender` executable is found, so CI still passes.
- **Never:** change the exporters' output format (if something is missing from the glb, report it);
  add Python dependencies.
- **Done when:** all AGENTS.md checks pass, the Blender tests pass locally, and `documentation/USAGE.md`
  (or README) documents the importer's flags.

## C8: `rrl upscale` command (promote the upscale experiment) (done, merged 2026-11-19)
- **Goal:** turn `scripts/experiments/h2_upscale_export.py` into a real CLI step that upscales any
  `rrl extract --export` tree (all maps, not only the xemu-packable subset), so the Blender importer's
  `--textures` and the pack/inject steps get full coverage.
- **CLI:** `rrl upscale <source> --export DIR --out DIR [--scale 2|4] [--model NAME] [--only PREFIX...]
  [--packable-only] [--max-side N]`. Backend: the `realesrgan-ncnn-vulkan` executable, found via
  `--upscaler PATH`, `$RRL_UPSCALER`, or `rrl.toml` (document it in `rrl doctor` output as optional).
- **Behaviour (keep from the experiment):** resumable (skip finished outputs), each unique texture
  upscaled once (dedupe by blob sha256 via the artifact table), mirrored relative paths, `--max-side`
  fallback to 2x. Add: alpha preserved (upscale RGB and alpha separately, or verify the backend keeps
  alpha; never drop it); skip kinds that must not be AI-upscaled: bump/normal (`p8_bump`, `v8u8`,
  `g8b8`), lightmaps (P8 from ltmp) and 3D slices, listing what was skipped and why; run inside
  `store.provenance.operation(...)` and record outputs as `enhanced` artifacts (blob store) with the
  source artifact, scale and model in metadata.
- **Files:** a new module (e.g. `src/rrl/processors/upscale.py` for the backend runner, platform-agnostic),
  `src/rrl/cli/main.py`, tests. Leave the experiment script in place.
- **Tests (synthetic):** a fake upscaler executable written by the test (a tiny Python script that
  resizes with Pillow) so no real model or GPU is needed; cover resume, dedupe, alpha kept, skip
  kinds, max-side fallback, missing backend (clear error), provenance and artifact rows.
- **Never:** download models or binaries; run the real upscaler on real data; read outside the repo.
- **Done when:** all AGENTS.md checks pass and README/USAGE documents the command.

## C9: batch texture injection (`rrl inject --from DIR`) (done, merged 2026-11-19)
- **Goal:** inject a whole edited export tree into ONE disc copy, the disc-side twin of `rrl pack build`.
- **CLI:** `rrl inject <source> --from DIR --out COPY.iso [--only PREFIX...] [--resize]`. For every PNG
  in DIR whose relative path matches an extracted texture artifact of that source (as `pack build` maps
  them), inject it into the right map/tag/index. `--resize` scales an image to the bitmap's exact size
  (e.g. 4x upscales back to native: supersampled cleanup); without it, wrong sizes are skipped.
- **Behaviour:** one copy, all writes, then re-sign each touched map ONCE (refactor `inject_texture` so
  per-texture writes and the final re-sign/validation can be batched; keep the single-texture API and
  its tests working). Skip non-injectable formats with reasons; report counts per map; the copy is only
  published (hard link, as C5 does) after every map validates. Provenance as C5.
- **Tests (synthetic disc):** several bitmaps across two maps (one raw in a shared map), resize on/off,
  skips, one re-sign per map, failure leaves no output, single-texture `rrl inject` unchanged.
- **Never:** touch the source; read outside the repo.
- **Done when:** all AGENTS.md checks pass and README/USAGE documents the command.

## C10: inject DXT1-with-alpha and uncompressed textures (large) (done, merged 2026-11-19)
- **Goal:** close the two skip reasons left by C9's real run (mainmenu: 19 "image has alpha; DXT1 here is
  opaque only", 11 "2d a8r8g8b8 is not injectable yet"), so a batch injection covers them too.
- **Read first:** `src/rrl/processors/textures/__init__.py` (decoders, `deswizzle_morton`/`deswizzle_box`,
  `bytes_needed`, `encode_mip_chain`, `_dxt3_from_dxt5`), `src/rrl/adapters/xbox_halo2/inject.py`
  (`DiscInjector`), `src/rrl/adapters/xbox_halo2/__init__.py` (`_convert`, `LINEAR_PITCH`: how each format
  is decoded, swizzled vs linear, pitch), `documentation/platforms/halo2_xbox.md` (Bitmaps).
- **Part A, DXT1 1-bit alpha:** encode blocks that contain transparent pixels (alpha < 128) in DXT1's
  3-colour + transparent mode (c0 <= c1, index 3 = transparent black); opaque blocks stay 4-colour (keep
  Pillow for those or write the encoder yourself, numpy-vectorised). Remove the DXT1 alpha refusal.
  Decode-back must keep alpha exactly at the 128 threshold and RGB close on opaque texels.
- **Part B, uncompressed formats:** inject at least `a8r8g8b8` and `x8r8g8b8`, and any of
  `r5g6b5`, `a1r5g5b5`, `a4r4g4b4`, `a8`, `y8`, `ay8`, `a8y8` that are simple to add. Each mip level is
  packed in the format's byte order (match the decoder exactly) and, for swizzled bitmaps, swizzled per
  level with a new `swizzle_morton` that is the exact inverse of `deswizzle_morton`; linear bitmaps use the
  row pitch the extractor uses. Same chain-fit and 128-byte padding rules as DXT. Never touch
  `p8`, `p8_bump`, `v8u8`, `g8b8`, 3D or cube bitmaps (keep them skipped with reasons).
- **Files:** `src/rrl/processors/textures/__init__.py`, `src/rrl/adapters/xbox_halo2/inject.py`, tests in
  `tests/unit/` (extend `test_textures.py` and `test_halo2_inject.py`), `documentation/platforms/halo2_xbox.md`
  (mark what is [V] by test, [M] otherwise).
- **Tests (synthetic):** swizzle/deswizzle exact round trip for square and non-square power-of-two sizes;
  every new format encode -> decode round trip; DXT1 alpha blocks (mixed opaque/transparent, fully
  transparent, fully opaque) decode with correct alpha; a synthetic disc batch that injects one DXT1-alpha
  and one swizzled A8R8G8B8 bitmap with mips and validates; existing tests unchanged.
- **Never:** change the extractor's output; add dependencies; read outside the repo.
- **Done when:** all AGENTS.md checks pass and the docs list the newly injectable formats.

## C11: `rrl video remaster` (promote the Bink experiment) (done, merged 2026-11-19)
- **Goal:** a resumable CLI for cleaning and upscaling pre-rendered game video (FMV) into a watchable MP4.
  The experiment it replaces is a shell script: ffmpeg decode with `bwdif=mode=send_frame:deint=interlaced`
  (deinterlace only combed frames) -> Real-ESRGAN 4x on PNG frames -> ffmpeg encode (HEVC
  `hevc_videotoolbox` on macOS, `libx265` fallback) with the source audio re-muxed. A full movie takes hours,
  so an interrupted run must resume at the first missing upscaled frame, not restart.
- **CLI:** `rrl video remaster INPUT --out OUT.mp4 [--model realesrgan-x4plus] [--scale 2|4]
  [--no-deinterlace] [--keep-frames] [--upscaler PATH] [--ffmpeg PATH]`. INPUT is any file ffmpeg reads.
  Reuse `processors/upscale.py`'s backend lookup (`[tools] upscaler`), add `[tools] ffmpeg` the same way
  (default: `ffmpeg` on PATH). Work dir next to OUT (`OUT.frames/in`, `OUT.frames/out`); delete it on
  success unless `--keep-frames`. Write OUT via a temp name, then rename.
- **Placement:** platform-agnostic code in `src/rrl/processors/video.py`; CLI wiring in `cli/main.py`;
  record a provenance `operation("video-remaster", params=...)` without a source id when INPUT is not
  a registered source.
- **Tests (synthetic, no game data):** generate a tiny clip with ffmpeg `testsrc`/`sine` in tmp (skip if
  ffmpeg is absent); fake upscaler (a Python script that resizes PNGs with Pillow, like the C8 tests);
  check frame count, output size, audio stream present, resume skips frames already upscaled, failure
  leaves no OUT.
- **Never:** read outside the repo; add Python dependencies; touch `.bik` or other game files in tests.
- **Done when:** all AGENTS.md checks pass and README/USAGE documents the command and its time cost.

## C12: `rrl perf report` (frame-timing log summary) (done, merged 2026-11-19)
- **Goal:** turn the xemu frame log into stutter numbers. Patch 0103 writes one line per guest flip: a
  monotonic timestamp in **microseconds** (`XEMU_FRAME_LOG=<file>`). The output may lose its last few
  lines because the file is block-buffered, so tolerate a truncated final line.
- **CLI:** `rrl perf report LOG [--window 10] [--json]`. Print: span, flip count, average flips/s, median /
  p95 / p99 / max frame time (ms), counts over 50 ms and 100 ms, and a per-window table (flips/s, worst
  frame, >50 ms count). Flag "hitches" (frames > 500 ms) with their time offset. Optional
  `--compare OTHER.log` prints both summaries side by side (for pack vs no-pack runs).
- **Placement:** `src/rrl/emulators/frame_log.py` plus CLI wiring; stdlib only.
- **Tests:** synthetic logs (steady 30 fps, injected spikes, truncated last line, empty/one-line file ->
  clear error), percentiles and windows checked exactly; `--json` schema stable.
- **Never:** read outside the repo; depend on a real session log.
- **Done when:** all AGENTS.md checks pass and USAGE documents it next to the launcher workflow.

## C13: `scripts/publish.py` (safe updates to the public repo) (done, merged 2026-11-19)
- **Goal:** the public repo (`origin`, branch `main`) is one squashed history authored by the GitHub
  no-reply address. Local `master` has a private author email in every commit and must never be pushed.
  Make publishing new `master` work a single safe command.
- **Behaviour:** `python scripts/publish.py [--message MSG] [--dry-run] [--push]`:
  1. Fetch `origin/main`; refuse if the working tree is dirty or `origin/main`'s tree is not an ancestor
     state of `master` it can diff against (clear error).
  2. Build one new commit with `git commit-tree master^{tree} -p origin/main`, author and committer from
     `--identity` (default: read `rrl.publishIdentity` from `git config`, format `Name <email>`). Refuse
     unless the email ends in `@users.noreply.github.com`.
  3. Point local branch `release` at it (create if missing). Never touch `master`.
  4. Run the release audit (`scripts/release_audit.py`) restricted to `release` (add a `--ref` option to
     the audit if it lacks one, keeping its current default behaviour). Any `email` finding that is not a
     `noreply` address, `you@example.com`, or a `From:` line under `patches/xemu/` fails the publish.
  5. Only with `--push`: `git push origin release:refs/heads/main` (never `--force`, never other refs).
     `--dry-run` prints the plan and audit result and creates nothing.
  6. Optional `--tag vX.Y.Z` makes an annotated tag on the new commit with the same identity and pushes
     only that tag.
- **Also:** a `.githooks/pre-push` script (documented, opt-in via `git config core.hooksPath`) that
  rejects pushing any commit whose author or committer email is not a noreply address.
- **Tests:** `tests/tooling/test_publish.py` with throwaway repos in `tmp_path` and a bare repo as
  `origin`: happy path (one commit on top of origin/main, tree equals master), non-noreply identity
  refused, dirty tree refused, audit failure blocks the push, `--dry-run` creates no refs, tag identity,
  pre-push hook rejects a private-email commit. Use fake addresses only (built at runtime, never literal in docs).
- **Never:** push anywhere in tests except the temp bare repo; read the real repo's remote; use force.
- **Done when:** all AGENTS.md checks pass; CONTRIBUTING.md has a short "Publishing" section.

## C14: normal-map processor (`rrl normals`) (done, merged 2026-11-19)
- **Goal:** `rrl upscale` skips bump/normal maps (`_skip_reason` in `processors/upscale.py`) because a
  generic upscaler breaks unit-length normals. Add a processor that makes them usable at high resolution.
- **CLI:** `rrl normals fix IN_DIR OUT_DIR` and `rrl normals from-height IN_DIR OUT_DIR [--strength 2.0]
  [--wrap]`. Mirrors the relative PNG tree, skips existing identical outputs, writes atomically.
  - `fix`: decode RGB as `n = rgb/127.5 - 1`, renormalize to unit length (z >= 0, rebuild z from x,y if
    the input is two-channel), re-encode. For maps upscaled outside RRL.
  - `from-height`: luminance as height, Sobel gradients scaled by `--strength`, tangent-space normal
    (OpenGL convention, +Y up; document it), `--wrap` for tiling textures (wrap edges instead of clamp).
- **Placement:** `src/rrl/processors/normals.py` (numpy + Pillow, already dependencies; no platform
  code) and CLI wiring. Leave `rrl upscale` behaviour unchanged.
- **Tests:** synthetic images only: flat height -> (128,128,255); a linear ramp gives the exact expected
  constant normal; `fix` output has |n| within 1/127 of 1 for random inputs; wrap vs clamp differ only at
  edges; two-channel input; odd sizes; non-PNG and malformed files give clear errors.
- **Never:** read outside the repo; touch adapters.
- **Done when:** all AGENTS.md checks pass; USAGE documents both subcommands and the Blender use.

## C15: PCSX2 texture-pack writer (PS2 groundwork) (done, merged 2026-11-19)
- **Goal:** the PS2 counterpart of `rrl pack build`. PCSX2 loads replacement textures from
  `textures/<SERIAL>/replacements/` with filenames derived from its texture hash (research PCSX2's
  documented dump/replace naming, e.g. `<hash>-<format>.png` / `.dds`, and cite the source URL in
  `documentation/platforms/ps2.md`, marked [V] only if verified from PCSX2 source or docs).
- **CLI:** `rrl pack pcsx2 DUMP_DIR IMAGES_DIR PACK_DIR --serial SLUS-12345`. Input is a PCSX2 *dump*
  folder (the user dumps textures in PCSX2 themselves) and a folder of edited/upscaled PNGs with the same
  filenames. Output: the replacement folder layout PCSX2 expects, PNGs copied or optionally re-encoded as
  DDS (BC7 only if a stdlib/numpy path exists; otherwise PNG only, and say so). Report missing/extra/
  size-mismatched files; never modify the dump folder. Serial validated against the PS2 serial pattern.
- **Reuse:** `rrl upscale` needs a registered source today. Add a plain folder mode,
  `rrl upscale --pngs IN OUT [--scale] [--model] [--max-side]`, reusing `upscale_batch`, so the PS2 flow
  is dump -> upscale -> pack. Existing source-mode behaviour and tests stay unchanged.
- **Placement:** `src/rrl/emulators/pcsx2_pack.py` plus CLI wiring.
- **Tests:** synthetic dump folders with fake hash names: layout, serial validation, missing/extra
  reporting, dump folder unchanged (hash it before/after), filename edge cases (path traversal names
  rejected).
- **Never:** read outside the repo; ship or fetch real dumps; download PCSX2.
- **Done when:** all AGENTS.md checks pass; USAGE has a short PS2 section (dump in PCSX2 -> upscale ->
  pack -> enable "Load Textures" in PCSX2).

## C16: palette-aware pack keys for Halo 2 lightmaps and bump maps (large) (done, merged 2026-11-21)
- **Goal:** let `rrl upscale` and `rrl pack build` cover P8 textures: Halo 2's lightmaps (`p8`, palette per
  bitmap from `ltmp`) and bump maps (`p8_bump`, fixed palette from `default.xbe`). The content
  key RRL computes for them ignores the palette. xemu-vulkan already keys indexed textures by
  `fast_hash(indices) ^ fast_hash(palette)` (texture.c); the lead is lifting its `!is_indexed` pack
  restriction. RRL must produce the same key:
  - **Indexed pack key (contract, do not change):** `xxh3_64(index_bytes) ^ xxh3_64(palette_bytes)`.
    `index_bytes` is the same swizzled mip-chain prefix `candidate_hashes` already uses (1 byte per texel,
    every plausible level count). `palette_bytes` is the palette exactly as decoded by RRL today: 256
    entries x 4 bytes (B, G, R, A), 1024 bytes. Reject any other palette length with a clear error.
- **Code:**
  - `src/rrl/emulators/xemu_textures.py`: add `INDEXED_PACK_FORMATS = {"p8", "p8_bump"}` and
    `indexed_candidate_hashes(raw, palette, fmt, width, height, levels) -> list[int]`. Leave
    `PACK_FORMATS`, `content_hash` and `candidate_hashes` unchanged.
  - Halo 2 adapter (`adapters/xbox_halo2/__init__.py`, the `_convert` block that sets `pack["xemu_hashes"]`):
    for swizzled 2D `p8`/`p8_bump` bitmaps, record `xemu_hashes` from the palette already used to decode
    them, and add `"xemu_key": "indexed"` to that metadata. Skips stay as they are today.
  - `processors/upscale.py` `_skip_reason`: P8 lightmaps and `p8_bump` are no longer skipped **when they
    have `xemu_hashes`**; without hashes keep today's reasons. `v8u8`/`g8b8` stay skipped.
    After upscaling a `p8_bump` image, run it through `rrl.processors.normals.fix` before it is recorded.
  - Pack writer: write `p8_bump` replacements uncompressed (`RRT1`, see `write_pack_texture`/`pack_texture`;
    BC1 visibly damages normal maps). Everything else keeps today's BC choice.
- **Tests:** synthetic only. Known-answer test for the key (compute expected with `xxhash` directly);
  palette-length rejection; adapter fixture with a fake `p8` lightmap and a `p8_bump` bitmap gets
  `xemu_hashes` + `xemu_key`; upscale no longer skips them when hashed and still skips when not; bump output
  is unit length (reuse C14's tolerance); pack writes `RRT1` for `p8_bump` and BC for others. Existing tests
  that assert lightmaps/bump maps have no `xemu_hashes` (e.g. `test_halo2_lightmaps.py:150`) must be
  retargeted to the new behaviour: that is expected, not a reason to stop.
- **Never:** read outside the repo; touch `patches/xemu/` (the lead owns the xemu side); change the key.
- **Done when:** all AGENTS.md checks pass; ADR-0009 in TECHNICAL_DECISIONS.md gets a short "indexed
  pack key" paragraph; USAGE notes that lightmaps and bump maps are packable once the xemu side lands.

## C17: pack keys for linear (unswizzled) textures: HUD, crosshairs, menu images (done, merged 2026-11-21)
- **Goal:** 621+ unique Halo 2 textures are linear `a8r8g8b8` (HUD, crosshairs, map previews) and get no
  `xemu_hashes`, because `_convert` only hashes `not b.linear`. The lead is lifting xemu's `!linear` pack
  restriction. RRL must produce xemu's key for them:
  - **Linear key (contract):** `xxh3_64(raw[:pitch * height])`, one level only, where
    `pitch = ceil(width * bytes_per_pixel / 64) * 64` (the adapter's existing `LINEAR_PITCH` rule; xemu's dump
    index confirms e.g. 512 px x 2 bytes -> pitch 1024). Use `texture_length(..., pitch=pitch)`.
  - Only non-DXT `PACK_FORMATS` (linear DXT does not exist on NV2A). Not indexed formats.
- **Code:** the hashing block in `adapters/xbox_halo2/__init__.py` `_convert`; reuse `texture_length` /
  `content_hash`. Linear textures have one level: record exactly one key. Pack writer: a linear texture may be
  non-power-of-two (e.g. 220x207); xemu accepts guest size x 2^n, so `pack_texture` must accept that (check its
  current power-of-two assertion and relax it only for the guest-size multiple rule it already states).
- **Tests:** synthetic linear fixture (non-power-of-two width so padding matters) gets the expected key;
  swizzled behaviour unchanged; `rrl upscale --packable-only` now includes it; pack file for a 3x5 guest at 4x.
  Retarget `test_halo2_bitmaps.py` line ~243 (`"xemu_hashes" not in ... # linear`) to the new behaviour.
- **Never:** read outside the repo; touch `patches/xemu/`.
- **Done when:** all AGENTS.md checks pass; ADR-0009 notes the linear key.

## C18: `rrl pack build --max-side N` (size cap at pack time) (done, merged 2026-11-21)
- **Goal:** cap pack texture size without re-upscaling: smaller packs stutter less (owner's Cairo scene) and
  uncompressed `p8_bump` (RRT1) packs are large. Add `--max-side N` (default: none = today's behaviour).
- **Behaviour:** before writing a texture whose image side exceeds N, halve it (Lanczos) until both sides are
  <= N but never below the guest size (keep the guest x 2^n rule). For `p8_bump` images, run
  `rrl.processors.normals.fix` after resizing (resampling shortens normals). Report how many were reduced.
  Also add `--bump-max-side N` that applies only to `p8_bump` (so colour textures can stay 4x while normal
  maps are capped); when both are set, the smaller wins for bump maps.
- **Placement:** `cmd_pack_build` in `cli/main.py` plus a small helper next to `pack_texture`.
- **Tests:** synthetic: 2048 image with N=1024 -> 1024 file header; never below guest size; bump output unit
  length after resize; default unchanged (byte-identical pack to today for a fixture).
- **Never:** read outside the repo; modify the input images folder.
- **Done when:** all AGENTS.md checks pass; USAGE documents both options.

## C19: `rrl pack coverage DUMP_DIR PACK_DIR` (what the game loaded vs what the pack replaces) (done, merged 2026-11-21)
- **Goal:** one command that tells the lead how much of what the game actually drew is covered by a pack.
- **Input:** an xemu texture dump folder (`XEMU_TEXTURE_DUMP_DIR`). Its `index.tsv` is tab-separated with this
  header (one row per dumped texture, appended across runs, so de-duplicate by `hash`):
  `hash raw_hash color_format width height depth levels min_mip max_mip cubemap linear pitch length
  palette_length vram_offset` (hash columns are 16 lowercase hex digits; vram_offset like `0x321c000`).
  Pack files are `<hash>.rgba` in PACK_DIR.
- **Output:** totals and a table by `color_format` (NV2A number, from xemu's nv2a_regs.h; map to names:
  swizzled 0x00 y8, 0x01 ay8, 0x02 a1r5g5b5, 0x04 a4r4g4b4, 0x05 r5g6b5, 0x06 a8r8g8b8, 0x07 x8r8g8b8,
  0x0B p8, 0x19 a8, 0x1A a8y8, 0x28 g8b8; DXT 0x0C dxt1, 0x0E dxt3, 0x0F dxt5; linear 0x10 a1r5g5b5,
  0x11 r5g6b5, 0x12 a8r8g8b8, 0x13 y8, 0x1B ay8, 0x1D a4r4g4b4, 0x1E x8r8g8b8, 0x1F a8, 0x20 a8y8; others
  print as hex), split by cubemap/linear: dumped, covered,
  uncovered. Ignore linear 640x480 entries (frame copies) in a separate "render targets" line. If the RRL
  database has an extracted artifact whose `xemu_hashes` contains an uncovered hash, list its logical path
  (that texture is packable but missing from the pack); otherwise count it as "unknown to RRL".
  `--json` for machine output.
- **Placement:** `src/rrl/emulators/pack_coverage.py` plus CLI wiring.
- **Tests:** synthetic dump folders and packs: dedupe, format names, cube/linear split, render-target rule,
  DB lookup with a temp workspace, malformed rows -> clear error with line number, truncated last line tolerated.
- **Never:** read outside the repo or the given folders.
- **Done when:** all AGENTS.md checks pass; USAGE documents it next to the launcher workflow.

## C20: cube map packs (reflections): keys, upscale and 6-face payload
- **Goal:** Halo 2's cube maps (DXT1 and a8r8g8b8/x8r8g8b8 env maps: armour, glass, metal) get replaced like
  2D textures. The lead is writing the xemu side (patch 0107) to this exact contract in parallel.
- **xemu contract (fixed; do not change):** the key is `content_hash` over `texture_length(fmt, w, h, levels,
  cube=True)` bytes of the raw guest data. That is all six faces, each with its full mip chain, each face padded to
  `CUBE_FACE_ALIGNMENT`, faces in order 0..5 (+X, -X, +Y, -Y, +Z, -Z; this is the exported `_face0`..`_face5`
  order). Candidate keys over level counts work exactly as for 2D (`candidate_hashes` semantics).
  The pack file is the usual 16-byte header (magic, width, height, levels; width/height are ONE face) and then
  face 0's full mip chain, face 1's, ... face 5's. Faces are not padded, and all faces share one magic: RRB3 if any
  face has alpha < 255, else RRB1; RRT1 is not needed for cubes. xemu treats a texture as a cube from its guest
  state and rejects a file whose length is not 16 + 6 x one face's chain.
- **Extraction:** record `xemu_hashes` for cube bitmaps in the swizzled PACK_FORMATS (DXT and 32-bit) on every
  face artifact, plus `cube_face: N` and the same `xemu_key: "cube"`. Keep 2D, linear and indexed keys unchanged.
- **Upscale:** `--packable-only` must include cube faces. Upscale each face separately. All six faces must end up
  the same size; if MAX_SIDE forces a downgrade on one, apply it to all six.
- **Pack build:** group faces by key and write one cube file per key once all six PNGs exist. Report
  "cube maps: N packed, M incomplete" and skip incomplete ones (do not write partial files). `--max-side` applies
  per face. Seams are a known limitation; note it in USAGE.
- **Coverage (C19):** no change needed, but add a test that a cube key built by the new code shows as covered.
- **Placement:** `xemu_textures.py` (a `pack_cube_texture` alongside `pack_texture`), the Halo 2 adapter's
  `_convert`, `processors/upscale.py`, `cli/main.py`.
- **Tests (synthetic):** a known 6-face DXT1 cube with mips. Check the key equals XXH3 over the padded span
  (computed independently in the test), payload layout and length, alpha in one face forces RRB3 for all,
  incomplete cube skipped, mismatched face sizes rejected, existing 2D/indexed/linear tests untouched.
- **Never:** read outside the repo; touch patches/xemu/.
- **Done when:** all AGENTS.md checks pass; USAGE and DEVELOPMENT_LOG updated.

## C21: keys for textures bound with the top mip level dropped (streaming / distance)
- **Finding (lead, Cairo Station dump):** Halo 2 often binds a bitmap starting at mip 1 (or 2): the guest sees a
  texture of `w>>k` x `h>>k` whose data is the original mips k..N. Example: `lord_hood_badging_00` is 256x256 DXT5
  in RRL, but was drawn as 128x128, 6 levels, length 21840; the alpha matched within 0.33/255. xemu hashes exactly that
  shorter chain, so no RRL key matches and the texture stays original.
- **Goal:** record keys for those sub-chains and pack them, so dropped-mip bindings are replaced too.
- **Keys:** for every texture that gets 2D `xemu_hashes` today (swizzled PACK_FORMATS and indexed), for k = 1 and 2
  (only while `w>>k` and `h>>k` are both >= 4 and the texture has more than k mips), compute keys over the bytes of
  mips k..N. Use the same candidate-level-count rule as `candidate_hashes` on that sub-chain, and the same palette
  XOR for indexed. Store them in metadata as `xemu_sub_hashes: {"1": [...], "2": [...]}`, and leave
  `xemu_hashes` unchanged. Linear and cube textures are excluded.
- **Pack build:** for each sub-key write a file for guest size `(w>>k, h>>k)`. Use the same replacement image,
  downscaled by 2^k (Lanczos; keep the bump `normals.fix` and the lightmap RRT1 2x rule, relative to the smaller
  guest), so the replacement stays at the same multiple of the guest the game actually bound. Respect
  `--max-side`/`--bump-max-side`. Report "sub-mip keys: N written".
- **Coverage (C19):** count a dumped hash found in `xemu_sub_hashes` as known (list it as packable if it is missing
  from the pack).
- **Tests (synthetic):** a 16x16 DXT1 with 5 mips. The k=1 key equals XXH3 over its mips 1..4 bytes, computed
  independently, and the pack file has guest 8x8 with a power-of-two image. Also: indexed sub-key with palette
  XOR, k skipped when too small, existing key lists unchanged, coverage sees sub-keys.
- **Never:** read outside the repo; touch patches/xemu/.
- **Done when:** all AGENTS.md checks pass; USAGE and DEVELOPMENT_LOG updated.

## C22: adapter-owned "do not upscale" rules
- **Why:** `processors/upscale.py` `_skip_reason` hard-codes two Halo 2 rules: `*vector*` cube maps
  (unit-vector lookup tables) and `*meter*` bitmaps under `/hud/` (fill-order ramps the game thresholds).
  CLAUDE.md says enhancement code has no platform-specific file handling, so these belong in the adapter.
- **Goal:** the Halo 2 adapter flags such textures at extract time, and `rrl upscale` honours a generic
  flag. The visible behaviour stays the same.
- **Extract (xbox_halo2 `_convert`):** add metadata `"upscale": "skip"` and `"upscale_reason": "<text>"` for
  (a) cube maps whose bitmap tag name contains `vector` (reason "vector lookup cube map") and
  (b) 2D bitmaps whose tag path has a `hud` directory component and `meter` in the tag's own name (reason "HUD
  meter ramp"). Put the match rules in one small module-level table (a tuple of (predicate, reason)), so more can
  be added in one place. Keep `xemu_hashes` (coverage must still see them as known).
- **Upscale:** `_skip_reason` returns `meta["upscale_reason"]` when `meta.get("upscale") == "skip"`. Remove
  the two name-based rules and the `name` parameter if nothing else needs it. Keep the existing tests'
  intent: rewrite `test_vector_lookup_cubes_are_not_upscaled` and `test_hud_meter_ramps_are_not_upscaled`
  around the metadata flag. Add an adapter test (synthetic bitmap tags) for both rules plus one negative case.
- **Pack build:** no change. A skipped texture has no upscaled PNG, so it counts as missing and stays original.
- **Never:** read outside the repo; touch patches/xemu/.
- **Done when:** all AGENTS.md checks pass; USAGE (the upscale section) and DEVELOPMENT_LOG are updated.

## C23: README walkthrough for the xemu texture-pack remaster
- **Why:** the README covers extract, upscale, inject and Blender, but not the main result so far: a whole-game
  texture pack for the patched xemu. A new user cannot get from a disc to a remastered game from the README.
- **Goal:** a README section "Build an xemu texture pack" that a new user can follow end to end, plus a short
  current-status note. Docs only.
- **Content (copy facts from the docs; claim nothing they don't support):**
  - Prerequisites: the `packs` extra, the local Real-ESRGAN executable (`rrl.toml` `upscaler`), and a patched
    xemu built from `patches/xemu/` (link to `patches/xemu/README.md`; never link a binary).
  - Steps, with exact flags checked against `--help`: `rrl extract <src> --only textures --export DIR` →
    `rrl upscale <src> --export DIR --out UP --packable-only` → `rrl pack build <src> UP PACK` →
    run xemu with `XEMU_TEXTURE_PACK_DIR=PACK` → optional `rrl pack coverage DUMP PACK` with
    `XEMU_TEXTURE_DUMP_DIR`.
  - What gets replaced and what is deliberately left original: summarise
    `documentation/platforms/halo2_xbox_remaster.md` in a few lines and link it.
  - Disk and time notes, taken from DEVELOPMENT_LOG figures (pack about 15 GB; build about 10 min on an M1 Pro).
- **Also:** check that `documentation/USAGE.md` and the README don't contradict each other, and fix the README
  "Formats and limits" section if it is out of date with respect to linear, cube and sub-mip packs.
- **Never:** use the game's name as a heading, title or branding (descriptive use only, as C1 says); add images;
  link game data, BIOS or binaries; read outside the repo; touch patches/xemu/.
- **Done when:** every command shown exists with those flags (`uv run rrl ... --help`), all AGENTS.md checks
  pass, and DEVELOPMENT_LOG is updated.
