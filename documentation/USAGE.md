# Usage

For the whole-game workflow, see [Build an xemu texture pack](../README.md#build-an-xemu-texture-pack).
The sections below cover pack formats, size limits and scene coverage in more detail.

## Pack indexed lightmaps and bump maps

Run `uv sync --extra packs` and re-extract the textures with `rrl extract` if the export
predates indexed pack keys. For swizzled 2D Halo 2 lightmaps and bump maps, extraction records
keys using the bitmap's indices and its decode palette. `rrl upscale --packable-only` includes
these maps when they have keys and renormalizes the upscaled bump pixels. `rrl pack build`
writes both as uncompressed RGBA8 and caps lightmaps at twice their native dimensions.
Loading these replacements requires an xemu build with indexed texture-pack support.

To build a smaller pack from an existing upscale, pass pixel caps at pack time.

```sh
uv run rrl pack build 1 upscaled pack-small --max-side 1024 --bump-max-side 512
```

`--max-side N` caps the longest side for all replacements. `--bump-max-side N` applies
only to P8 bump maps. When both are set, bump maps use the smaller cap. The builder halves
oversized images with Lanczos filtering, stopping at the guest's native dimensions even
if those exceed the cap. It renormalizes resized bump maps and reports the number of
textures reduced. The 2× lightmap cap also applies when both options are omitted.

## Pack textures drawn at a lower mip level

Re-extract older exports to record `xemu_sub_hashes`. When the game skips the largest one
or two mip levels, xemu sees a smaller guest texture. For supported swizzled 2D and indexed
textures, extraction records each complete candidate chain starting at that mip, provided
both guest dimensions are still at least four pixels. Indexed keys include the palette.

`rrl pack build` uses the existing edited PNG for these bindings. It downsamples the capped
replacement with Lanczos so the smaller guest keeps the base replacement's scale. Bump maps
are renormalized after resizing, and lightmaps retain their uncompressed 2× cap relative to
the smaller guest. The build reports the number of distinct sub-mip keys written. With fresh
extraction metadata, `rrl pack coverage` also identifies missing sub-mip keys by logical path.

## Pack cube maps for reflections

Re-extract older exports to record cube hashes. For supported DXT and swizzled 32-bit cube
maps, `rrl upscale --packable-only` processes the six face PNGs separately. Keep their exported
paths and equal dimensions. Face numbers 0 through 5 correspond to +X, -X, +Y, -Y, +Z, -Z.

Run `rrl pack build` on the edited or upscaled folder. It applies `--max-side` per face,
reports packed and incomplete cubes, and writes a cube only when all six faces are available.
Each file stores six consecutive face mip chains. A translucent pixel on any face selects BC3
for the whole cube. Fully opaque cubes use BC1. Loading these files requires xemu cube-pack
support (patch 0107). Independent filtering of each face can leave visible seams in reflections.

## Textures that are never upscaled
Some textures hold data the engine computes with, not pictures. Upscaling would bend that data, so the
adapter flags them at extract time with `"upscale": "skip"` and an `upscale_reason`. `rrl upscale` skips them
and prints the reason. They get no upscaled PNG, so `rrl pack build` leaves the original in place. For Halo 2,
the rules are the `NO_UPSCALE` table in the adapter: vector normalisation cube maps, and HUD meter ramps
(shield, ammo and battery bars, which the game fills by thresholding a gradient). Re-extract older exports
to record the flag. Use fresh upscale and pack directories when rebuilding from an older run so
previous replacements for these textures cannot carry over.

## Record a play session and report frame timing

The macOS session launcher uses the local xemu build with patch 0103. It sets
`XEMU_FRAME_LOG` and writes `frames.txt` in the timestamped session directory it prints
on exit. Each complete line records one guest flip in microseconds. For a texture-pack
comparison, play the same scene twice. Start once with the pack environment variable
unset, then pass your pack directory to the launcher for the second run.

```sh
unset XEMU_TEXTURE_PACK_DIR
scripts/experiments/h2_play_session.sh
scripts/experiments/h2_play_session.sh "/path/to/your/pack"
```

Give the resulting log paths to the report command. Each run starts at its own first flip.

```sh
uv run rrl perf report original/frames.txt
uv run rrl perf report original/frames.txt --compare pack/frames.txt --window 5
uv run rrl perf report original/frames.txt --json
```

The summary gives the elapsed span, flip count and average flips/s. The first flip starts
the clock, so the rate is the number of completed intervals divided by elapsed seconds.
Frame times are differences between consecutive timestamps. Median, p95 and p99 use
linear interpolation at `(interval_count - 1) × percentile / 100` in the sorted intervals.
The summary also gives the longest frame and counts strictly above 50 and 100 ms.

Windows default to 10 seconds. Each interval counts in the window where its ending flip
arrives, including a flip exactly on the right boundary. Rates use the actual duration of
the final window. An empty window has zero flips/s and no worst frame. Hitches over 500 ms
are listed with their duration and the time at which the wait began. The parser ignores
an unterminated last line, since a partially written timestamp can still look like a number.
It needs at least two complete timestamps spanning a positive duration.

`--compare` places the two reports side by side. With `--json`, schema version 1 returns
`schema_version`, `window_s` and a `reports` array in command-line order. Each report
includes summary values, `windows` and `hitches`. Time fields ending in `_s` use seconds
and those ending in `_ms` use milliseconds. An empty window has `"worst_ms": null`.

### Check texture coverage for the session

Set `XEMU_TEXTURE_DUMP_DIR` when launching a scene, then compare its dump index with the pack.

```sh
dump="${RRL_WORKSPACE:-$HOME/RRL-Workspace}/dumps/scene"
mkdir -p "$dump"
XEMU_TEXTURE_DUMP_DIR="$dump" scripts/experiments/h2_play_session.sh "/path/to/your/pack"
uv run rrl pack coverage "$dump" "/path/to/your/pack"
uv run rrl pack coverage "$dump" "/path/to/your/pack" --json
```

Coverage counts distinct dump hashes with matching `<hash>.rgba` pack files. The table groups
them by NV2A colour format and the cubemap and linear flags. Linear 640×480 frame copies have
a separate count outside the totals. For each uncovered hash with a match in the current RRL
workspace, the report lists all distinct extracted logical paths. The remaining uncovered
hashes contribute to “Unknown to RRL”. Reusing a dump folder accumulates coverage across runs.
The first complete row determines each hash's group. An unterminated final row is ignored.

## Prepare normal maps for Blender

Use a PNG-only input tree and a separate output directory. Relative paths are preserved.
Identical generated files keep their timestamps. Changed maps replace their previous output atomically.

```sh
uv run rrl normals fix edited-normals fixed-normals
uv run rrl normals from-height height-maps generated-normals --strength 2.0 --wrap
```

`fix` restores unit length after external editing or upscaling. RGB and RGBA encode XYZ
on the outward hemisphere. Negative Z is clamped to zero and RGBA keeps its alpha.
For a two-channel grayscale-plus-alpha PNG, the two channels encode X and Y. RRL
reconstructs positive Z and writes RGB.

`from-height` uses normalized luminance and a Sobel derivative per input pixel. Strength
scales the slope. Edges clamp by default. Use `--wrap` for a tiling height map.
The result uses OpenGL tangent space (+Y up). In Blender, set the Image Texture to
**Non-Color**, connect its Color to a **Normal Map** node set to **Tangent Space**,
and connect that node's Normal output to the shader's Normal input.

## Build a PCSX2 texture pack

1. In PCSX2, enable texture dumping and play the scenes you want to edit. Keep the
   original dump folder. Use the game serial shown by PCSX2 (for example, `SLUS-12345`).
2. Edit copies of the dumped PNGs or run the folder upscaler. It uses the same backend,
   alpha handling, model and side-length settings as source-based upscaling.

   ```sh
   uv run rrl upscale --pngs dump edited --scale 4 --model realesrgan-x4plus --max-side 4096
   ```

3. Point the pack command at the flat dump and edited folders. Use the PCSX2 data
   directory as the pack root, or build into an empty staging directory and copy its
   `textures` tree into the PCSX2 data directory.

   ```sh
   uv run rrl pack pcsx2 dump edited my-pack --serial SLUS-12345
   ```

   This copies matching PNGs to `my-pack/textures/SLUS-12345/replacements/`. Keep
   the exact dumped filenames. Images may be native size or uniformly enlarged by
   an integer factor. The JSON report names missing edits, extra edits and incompatible
   sizes. Each matching replacement is updated individually. Existing unrelated files
   are retained, so use an empty staging directory for a pack containing only this run.
   RRL writes PNG only.
4. Disable dumping, enable **Load Textures** in PCSX2's texture replacement settings
   and revisit the scene.
