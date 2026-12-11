# Renegade Remaster Lab (RRL)

I started RRL because I wanted my own copy of Halo 2 to look sharper on my Mac (an M1 Pro
MacBook), and I didn't want to do it by hand, one texture at a time, with no record of what I'd
changed. RRL is the toolkit that came out of that. It reads a disc image you dumped yourself,
pulls out the textures, models and levels, upscales the textures, and builds a texture pack that
a patched xemu loads while you play the original disc.

Right now it does one game properly: **Halo 2 on the original Xbox**. It can identify other
original Xbox XISO and Redump images, and there's early PS1/PS2 groundwork, but Halo 2 is where
all the real testing has happened. It's an alpha, and I've only run it seriously on Apple
Silicon. CI also runs the tests on Linux and Windows.

**You need your own disc.** RRL is code only. It doesn't ship or link to game images,
executables, extracted assets, BIOS, firmware or keys, and the tests use tiny fake files built at
run time. It never writes to your original image. The [project policy](LEGAL.md) has the details.

## Install from a checkout

You need [uv](https://docs.astral.sh/uv/) and Python 3.12 or newer (I develop on 3.13). From the
repository root:

```sh
uv sync
uv run rrl doctor
```

`doctor` tells you where your workspace is, what the database schema version is, which adapters
loaded, and which optional tools it found. The workspace is where RRL keeps its database, a
write-once store of every file it produces, and logs. It defaults to `~/RRL-Workspace`. If you want
it somewhere else, set `RRL_WORKSPACE` to a folder outside the checkout and keep it set for
everything below.

## From a disc image to Blender

1. Register your image. RRL hashes it (SHA-256) and prints a source ID; the examples here use `1`.

   ```sh
   uv run rrl source add "/path/to/your/game.iso"
   uv run rrl identify 1
   uv run rrl inspect 1
   ```

2. Extract a map. Give the map name without `.map`, then the kinds of asset you want. This
   pulls everything out of Ascension. Put `EXPORT` outside the checkout, and don't rearrange
   what lands in it, because Blender finds the PNGs by their relative paths.

   ```sh
   EXPORT="$HOME/RRL-Exports"
   uv run rrl extract 1 --only ascension textures models levels animations --export "$EXPORT"
   ```

   You get a summary of what was stored and what was skipped (and why). Under
   `$EXPORT/ascension/` there are PNGs, model files, and one level file per structure BSP (a
   chunk of level geometry). Animations that RRL understands are embedded in their model's `.glb`.

3. Open it in Blender 5.x with the bundled importer. This opens the level in a new scene; use
   **File → Save As** if you want to keep it as a Blender project.

   ```sh
   blender --python scripts/blender/rrl_import.py -- "$EXPORT/ascension/ascension_bsp0.glb"
   ```

## Upscale exported textures

I use Real-ESRGAN for this. You need a local `realesrgan-ncnn-vulkan` executable with its 4×
model files in a `models/` folder next to it. Run it against the export from step 2:

```sh
OUT="$HOME/RRL-Upscaled"
uv run rrl upscale 1 --export "$EXPORT" --out "$OUT" \
  --upscaler "/path/to/realesrgan-ncnn-vulkan"
```

RRL looks for the executable in `--upscaler` first, then `RRL_UPSCALER`, then the workspace's
`rrl.toml`. To set it once and forget it, add this and run `uv run rrl doctor` to check it's found:

```toml
[tools]
upscaler = "/path/to/realesrgan-ncnn-vulkan"
```

By default it upscales every eligible PNG from every map in the export.
`--only ascension/ mainmenu/` narrows it to path prefixes, and `--packable-only` keeps only
textures that xemu can replace from a pack. P8 lightmaps and bump maps are included, and bump maps get their normals
put back to unit length afterwards, since the upscaler doesn't know they're vectors.

Some textures are skipped on purpose, and the report says why for each one. The adapter knows
that certain Halo 2 textures hold data the game computes with rather than a picture: HUD meter
ramps, scope masks and vector lookup cubes. Upscaling those broke things in game. The shield bar
got a stair-stepped edge, and the battle rifle scope got dashed lines. So they stay original. 3D
slices are skipped too.

`--model` defaults to `realesrgan-x4plus`, which works on RGB at 4×. `--scale 2` gives you 2×. At
the default `--scale 4`, anything whose longer side would go past `--max-side` (4096 by default)
drops to 2× instead. Alpha is resized separately to the final size.

The output mirrors the export's paths. Identical inputs are only upscaled once per model and
scale. If a run gets interrupted, just run it again: it skips what's done and restores missing
copies from the workspace store. Use a new output folder if you change the model or scale. Every
upscaled file records which extracted file, model and scale it came from.

From here you can pass `--textures "$OUT"` to the Blender importer, use `"$OUT"` as the input for
`rrl pack build`, or write the edits into a disc copy with batch injection.

## Build an xemu texture pack

This is the part I actually play with. A patched xemu loads higher-resolution textures from a
pack while you play your original, untouched disc image. Build xemu with the
[texture-pack patches](patches/xemu/README.md) in this repo, and set up Real-ESRGAN as described in
[Upscale exported textures](#upscale-exported-textures).

1. Enable the packs extra **before you extract**, so RRL records the hashes xemu looks textures
   up by. Then register your disc and note the source ID.

   ```sh
   uv sync --extra packs
   uv run rrl source add "/path/to/your/game.iso"
   ```

2. Set `SRC` to that ID (here `1`) and pick three new folders outside the checkout. Stay in the
   same shell and workspace for all of it. With no map name, `--only textures` exports textures
   from every map. Then upscale, then build the pack from the upscaled tree.

   ```sh
   SRC=1
   EXPORT="$HOME/RRL-Remaster/export"
   UP="$HOME/RRL-Remaster/upscaled"
   PACK="$HOME/RRL-Remaster/pack"
   uv run rrl extract "$SRC" --only textures --export "$EXPORT"
   uv run rrl upscale "$SRC" --export "$EXPORT" --out "$UP" --packable-only
   uv run rrl pack build "$SRC" "$UP" "$PACK"
   ```

   Plan for disk space. My v8 pack was about **15 GB**, and the two PNG trees and the workspace
   store come on top of that. Building the pack from finished PNGs should take roughly
   **10 minutes on an M1 Pro**. Extraction and Real-ESRGAN take a good deal longer.

3. Point `XEMU` at the executable from your patched build, launch it from the same shell, and
   open your disc image as usual.

   ```sh
   XEMU="/path/to/patched/xemu"
   XEMU_TEXTURE_PACK_DIR="$PACK" "$XEMU"
   ```

   On macOS, also set `MVK_CONFIG_FAST_MATH_ENABLED=0` if your build includes neither xemu patch
   0108 nor 0109. Without it, Metal's fast-math breaks the battle rifle scope.

4. **Optional:** check how much of a scene the pack covers. Quit xemu, launch it again with an
   empty dump folder, play the scene, quit, and compare.

   ```sh
   DUMP="$HOME/RRL-Remaster/dumps/scene"
   mkdir -p "$DUMP"
   XEMU_TEXTURE_PACK_DIR="$PACK" XEMU_TEXTURE_DUMP_DIR="$DUMP" "$XEMU"
   uv run rrl pack coverage "$DUMP" "$PACK"
   ```

**Where it's at.** The pack replaces surfaces and characters, indexed bump maps and lightmaps,
linear HUD and menu art, and reflection cubes. It still matches when the game draws a texture
from a smaller mip level. On the Cairo Station route I tested, v8 covered all 152 P8 textures the
game drew. What stays original: HUD meter ramps and vector lookup cubes (the engine computes with
them), the font cache (it's rebuilt every frame, so a pack can't key it), render targets, tiny
placeholders and video. I've written up the in-game results and limits
[here](documentation/platforms/halo2_xbox_remaster.md).

## Remaster a pre-rendered video

This one is experimental, and I've paused working on it: you can upscale a movie, but nothing
puts it back into the game yet. It needs an input ffmpeg can decode and a local Real-ESRGAN. A
full movie can take hours and needs room for two PNG sequences next to the output.

```sh
uv run rrl video remaster intro.mkv --out intro-4x.mp4 --upscaler "/path/to/realesrgan-ncnn-vulkan"
```

Interlaced frames are deinterlaced (turn that off with `--no-deinterlace`), and the decode is at
a constant frame rate. The default is `realesrgan-x4plus` at 4×. `--model NAME` picks another
native 4× model, and `--scale 2` gives 2×. Tool paths come from `--upscaler` and `--ffmpeg`, then
`RRL_UPSCALER` and `RRL_FFMPEG`, then `upscaler` and `ffmpeg` under `[tools]` in `rrl.toml`. ffmpeg
also falls back to whatever is on PATH.

If it gets interrupted, run the same command again: finished frames in `intro-4x.frames/out`
and the decoded ones in `intro-4x.frames/in` are reused. The MP4 is HEVC (VideoToolbox on macOS,
libx265 otherwise). Audio tracks are copied if MP4 can hold them and re-encoded to AAC if not.
The frame folder is deleted at the end unless you pass `--keep-frames`.

## Inject edited textures into a disc copy

This writes your edits into a new disc image instead of a pack, which is handy if you want to
play without a patched xemu. Keep each edited PNG at its original relative path (for example
`ascension/objects/wall_00.png`), use the same source you extracted from, and give it a new
output filename. This takes two maps from the upscaled tree and scales the replacements back
down to the size stored on the disc:

```sh
uv run rrl inject 1 --from "$OUT" --out edited.iso --only ascension/ mainmenu/ --resize
```

Leave out `--only` to take every matching PNG. Prefixes can be as narrow as a single texture.
Without `--resize`, edits must already be the native size, and anything that isn't gets
skipped. It handles 2D DXT1 (including one-bit alpha), DXT3, DXT5, and the uncompressed formats
RRL supports, such as A8R8G8B8. The JSON report counts injected and skipped textures per map,
gives a reason for each skip, and lists the new signatures of the maps it changed.

Under the hood, RRL writes to one staging copy, re-signs each changed map once, validates the
result, and only then puts it at your output path. Halo 2 rejects a map with a stale signature,
so this step matters. If two edits want different bytes in the same shared spot, the whole
batch fails and nothing is written. Keep one of them, or make them agree. If every PNG gets
skipped you still get a copy, just an unchanged one. If your selection matches nothing at all,
you get an error.

## Blender importer

For a headless still, put `--quiet` before `-b` so the JSON report is the last line on stdout.
`--python-exit-code 1` makes a Python error show up as a failure in shell scripts.

```sh
blender --quiet -b --factory-startup --python-exit-code 1 \
  --python scripts/blender/rrl_import.py -- "$EXPORT/ascension/ascension_bsp0.glb" \
  --preview preview.png
```

| Importer option (after `--`) | What it does |
|---|---|
| `--strength S` | Scales lightmap emission (default 1.0). Each lit instance multiplies its diffuse colour by the lightmap on its second UV set and keeps diffuse alpha for cutouts and blending. |
| `--clip NAME` | Turns on the named animation and sets the playback range to it. Otherwise the first exported clip plays. The JSON report lists clip names and frame ranges. |
| `--root-motion` | Bakes per-frame movement into the armature object's location and rotation, for clips that carry movement data. |
| `--textures DIR` | Loads replacement PNGs (lightmaps included). Point it at the upscaler's output root (`DIR/<map>/…`), or use paths relative to the GLB (`DIR/textures/…`). Anything missing falls back to the export. |
| `--preview OUT.png` | Frames the visible meshes in the current pose and renders a 512 × 512 Workbench still. Workbench only shows the diffuse texture; use Material Preview or Rendered view to see lightmaps. |
| `--turntable N` | With `--preview`, renders N evenly spaced views of the same pose. `--preview model.png --turntable 24` gives `model_0001.png` to `model_0024.png`, and `model.png` is the first view. |

Each model region gets its own collection. Arms and weapons that share a region name get separate
collections when their skins tell the parts apart. Only the first exported permutation in each
collection is visible, in the viewport and in renders. To switch variants, toggle both
visibility settings in the Outliner. The shader template, bitmap slots and where the diffuse came
from are in each material's custom properties. Bitmap lists with gaps are stored as JSON text so
the slot numbers survive.

In the NLA Editor, base clips and replacement clips sit on separate tracks of the armature.
Replacement strips use Blender's REPLACE blend mode. To switch clips by hand, mute the current
strip, unmute another, and move the playhead into its range.

Root motion uses the clip's exported frame rate and object-space deltas. **[M]** The importer
starts at rest, moves forward/left/up along the previous heading, then applies the yaw delta
wrapped to `(-π, π]`. The last delta lands one frame after the last pose. I haven't confirmed the
game accumulates them in that order. The [animation format notes](documentation/platforms/halo2_xbox.md)
have more.

The JSON report counts imported objects, materials, lightmapped objects and relinked images. It
also lists the visible permutation per region and the clips, plus warnings such as missing
lightmap pages. [Importer source](scripts/blender/rrl_import.py)

## Formats and limits

| Workflow | Works today | Known limits |
|---|---|---|
| Texture extraction | DXT1/3/5, A8, Y8, AY8, A8Y8, R5G6B5, A1R5G5B5, A4R4G4B4, X8R8G8B8, A8R8G8B8, V8U8, G8B8, P8 lightmaps and P8 bump maps | PNGs hold the first mip of LOD0. Cube faces keep their stored orientation. Supported volumes export one PNG per slice. DXT volumes and floating-point ARGBFP32, RGBFP32 and RGBFP16 aren't supported. P8 needs a validated palette, and P8 bump needs a recognised executable revision. |
| Geometry and animation | Render models, skins and level geometry as glTF 2.0 binary files | Overlay animations and blend screens are skipped. Root motion is stored as metadata. |
| xemu texture packs | Swizzled 2D textures, indexed P8 bump maps and lightmaps, supported linear HUD/menu textures, and six-face reflection cubes | Swizzled 2D and indexed textures still match when the game drops one or two top mip levels, as long as both remaining dimensions are at least 4 pixels. Lightmaps are capped at 2×. Cubes need six faces of the same size. |
| Disc injection | Native-size 2D DXT1/3/5 and supported uncompressed textures, into a new disc copy | Textures bigger than the on-disc size, cube maps and general disc repacking aren't supported. |

The [platform notes](documentation/platforms/halo2_xbox.md) go format by format, including how
each is validated and when it's skipped. The [technical decisions](documentation/TECHNICAL_DECISIONS.md)
explain why packs and glTF export work the way they do. The [roadmap](ROADMAP.md) says what's
next and what I've parked.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE).
