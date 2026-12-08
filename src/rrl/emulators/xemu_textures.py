"""xemu's texture identity: which guest bytes it hashes, and the hash (ADR-0009).

Mirrors pgraph_get_texture_length() in xemu hw/xbox/nv2a/pgraph/texture.c (owner's
xemu-vulkan, branch mac-vulkan) and the XXH3-64 content hash in vk/texture.c create_texture().
Platform-agnostic: callers pass raw guest bytes plus the shape the game programs.
"""

from __future__ import annotations

import io
import struct
import tempfile
from collections.abc import Sequence
from pathlib import Path

from PIL import Image

from rrl.processors.normals import fix
from rrl.processors.textures import bytes_needed

CUBE_FACE_ALIGNMENT = 128  # NV2A_CUBEMAP_FACE_ALIGNMENT


def texture_length(
    fmt: str,
    width: int,
    height: int,
    levels: int,
    *,
    cube: bool = False,
    depth: int = 1,
    pitch: int | None = None,
) -> int:
    """Bytes xemu hashes for a texture. `pitch` marks a linear texture (one level, rows padded).

    Mip sizes halve with a floor of 1; DXT rounds each level up to whole 4x4 blocks, exactly
    what bytes_needed() does for one surface.
    """
    if levels < 1:
        raise ValueError(f"bad level count {levels}")
    if pitch is not None:
        if cube:
            raise ValueError("linear textures cannot be cube maps")
        return height * pitch
    length = sum(
        bytes_needed(fmt, max(1, width >> lv), max(1, height >> lv)) for lv in range(levels)
    )
    if cube:
        length = -(-length // CUBE_FACE_ALIGNMENT) * CUBE_FACE_ALIGNMENT * 6
    return length * depth


def content_hash(data: bytes) -> int:
    """XXH3-64 of the hashed span, as xemu's fast_hash() computes it (no palette mixed in)."""
    try:
        import xxhash
    except ImportError as exc:  # optional extra
        raise RuntimeError("texture hashing needs: uv sync --extra packs") from exc
    return int(xxhash.xxh3_64_intdigest(data))


# Swizzled formats xemu-vulkan can replace: it shows a pack texture with an identity swizzle, and
# RRL's decoders reproduce xemu's component maps (luminance/alpha too). These formats use
# the mip-chain hash directly. Indexed formats also include the palette in their key.
# DXT and A8R8G8B8 seen in game (ADR-0009).
PACK_FORMATS = frozenset(
    {"dxt1", "dxt3", "dxt5", "a8r8g8b8", "x8r8g8b8", "a4r4g4b4", "a1r5g5b5", "r5g6b5"}
    | {"y8", "ay8", "a8y8", "a8"}
)


def candidate_hashes(
    raw: bytes, fmt: str, width: int, height: int, levels: int, *, cube: bool = False
) -> list[int]:
    """xemu hashes of a swizzled texture for every level count the game might program.

    Games may program fewer levels than are stored (milestone 1: DXT chains stopping at 4x4),
    so each prefix of the chain that fits in `raw` is a candidate.
    """
    out = []
    for n in range(1, levels + 1):
        length = texture_length(fmt, width, height, n, cube=cube)
        if length > len(raw):
            break
        out.append(content_hash(raw[:length]))
    return out


INDEXED_PACK_FORMATS = frozenset({"p8", "p8_bump"})


def indexed_candidate_hashes(
    raw: bytes, palette: bytes, fmt: str, width: int, height: int, levels: int
) -> list[int]:
    """Mix the exact BGRA palette into each stored prefix of the one-byte index chain."""
    if fmt not in INDEXED_PACK_FORMATS:
        raise ValueError(f"unsupported indexed pack format: {fmt}")
    if len(palette) != 1024:
        raise ValueError(f"indexed palette is {len(palette)} bytes, expected 1024 BGRA bytes")
    palette_hash = content_hash(palette)
    return [key ^ palette_hash for key in candidate_hashes(raw, "p8", width, height, levels)]


def sub_mip_hashes(
    raw: bytes, fmt: str, width: int, height: int, levels: int, palette: bytes | None = None
) -> dict[str, list[str]]:
    """Candidate keys when the guest binds a 2D chain starting at mip 1 or 2."""
    result = {}
    storage_format = "p8" if fmt in INDEXED_PACK_FORMATS else fmt
    for drop in (1, 2):
        w, h = width >> drop, height >> drop
        if min(w, h) < 4 or drop >= levels:
            break
        offset = texture_length(storage_format, width, height, drop)
        tail = raw[offset:]
        if fmt in INDEXED_PACK_FORMATS:
            if palette is None:
                raise ValueError("indexed sub-mip keys require a palette")
            keys = indexed_candidate_hashes(tail, palette, fmt, w, h, levels - drop)
        else:
            keys = candidate_hashes(tail, fmt, w, h, levels - drop)
        if not keys:
            break
        result[str(drop)] = [f"{key:016x}" for key in keys]
    return result


PACK_SUFFIX = ".rgba"  # kept for every payload format; the magic says which one
DDS_HEADER = 128  # Pillow writes plain DXT1/DXT5 DDS files: no DX10 extension header


def _pack_scale(image: Image.Image, guest_width: int, guest_height: int) -> int:
    w, h = image.size
    scale = w // guest_width if guest_width else 0
    if scale < 1 or scale & (scale - 1) or (w, h) != (guest_width * scale, guest_height * scale):
        raise ValueError(f"{w}x{h} is not {guest_width}x{guest_height} times a power of two")
    return scale


def cap_pack_texture(
    image: Image.Image, guest_width: int, guest_height: int, max_side: int | None, *, bump: bool
) -> Image.Image:
    """Halve oversized replacements in whole scale steps, stopping at native resolution."""
    if max_side is None or max(image.size) <= max_side:
        return image
    scale = _pack_scale(image, guest_width, guest_height)
    if scale == 1:
        return image
    # Pillow uses nearest-neighbour for paletted PNGs unless the palette is expanded first.
    resized = image.convert("RGBA")
    while scale > 1 and max(resized.size) > max_side:
        scale //= 2
        resized = resized.resize(
            (guest_width * scale, guest_height * scale), Image.Resampling.LANCZOS
        )
    return fix(resized) if bump else resized


def sub_mip_image(
    replacement: Image.Image, width: int, height: int, drop: int, *, bump: bool
) -> Image.Image:
    """Preserve the effective base replacement scale for the smaller guest binding."""
    scale = _pack_scale(replacement, width, height)
    size = ((width >> drop) * scale, (height >> drop) * scale)
    image = replacement.convert("RGBA").resize(size, Image.Resampling.LANCZOS)
    return fix(image) if bump else image


def pack_texture(
    image: Image.Image, guest_width: int, guest_height: int, *, uncompressed: bool = False
) -> bytes:
    """One texture-pack file, read by the texture-pack xemu build (ADR-0009).

    Layout: a 4-byte magic, little-endian u32 width, height, levels, then every mip level down
    to 1x1 (sizes halve with a floor of 1), tightly packed. Magic b"RRB1" is BC1 (fully opaque
    images), b"RRB3" is BC3; xemu also reads b"RRT1", raw RGBA8. BC keeps the pack and GPU memory
    at a quarter of RGBA or less. xemu only accepts the guest size times a power of two
    (1 included) on both axes, so that is enforced here.
    """
    _pack_scale(image, guest_width, guest_height)
    rgba = image.convert("RGBA")
    magic = b"RRT1" if uncompressed else _bc_magic([rgba])
    return _pack_faces([rgba], magic)


def _bc_magic(faces: Sequence[Image.Image]) -> bytes:
    for face in faces:
        rgba = face if face.mode == "RGBA" else face.convert("RGBA")
        if rgba.getchannel("A").getextrema() != (255, 255):
            return b"RRB3"
    return b"RRB1"


def _pack_faces(faces: Sequence[Image.Image], magic: bytes) -> bytes:
    w, h = faces[0].size
    levels = max(w, h).bit_length()
    out = io.BytesIO()
    out.write(struct.pack("<4s3I", magic, w, h, levels))
    for face in faces:
        rgba = face if face.mode == "RGBA" else face.convert("RGBA")
        for level in range(levels):
            size = (max(1, w >> level), max(1, h >> level))
            mip = rgba.resize(size, Image.Resampling.LANCZOS) if level else rgba
            if magic == b"RRT1":
                out.write(mip.tobytes())
            else:
                dds = io.BytesIO()
                mip.save(dds, "DDS", pixel_format="DXT1" if magic == b"RRB1" else "DXT5")
                out.write(dds.getbuffer()[DDS_HEADER:])
    return out.getvalue()


def pack_cube_texture(
    faces: Sequence[Image.Image],
    guest_width: int,
    guest_height: int,
    *,
    max_side: int | None = None,
) -> bytes:
    """Encode six equally sized faces in exported +X, -X, +Y, -Y, +Z, -Z order."""
    if len(faces) != 6:
        raise ValueError("cube requires six faces")
    if any(face.size != faces[0].size for face in faces):
        raise ValueError("cube faces must have the same dimensions")
    _pack_scale(faces[0], guest_width, guest_height)
    magic = _bc_magic(faces)
    replacements = [
        cap_pack_texture(face, guest_width, guest_height, max_side, bump=False) for face in faces
    ]
    return _pack_faces(replacements, magic)


def write_pack_texture(
    pack_dir: Path,
    keys: list[int],
    image: Image.Image,
    guest_width: int,
    guest_height: int,
    *,
    uncompressed: bool = False,
) -> Path:
    payload = pack_texture(image, guest_width, guest_height, uncompressed=uncompressed)
    return write_pack_payload(pack_dir, keys, payload)


def write_pack_payload(pack_dir: Path, keys: list[int], payload: bytes) -> Path:
    """Publish complete files atomically, sharing the encoded bytes across candidate keys."""
    first = pack_dir / f"{keys[0]:016x}{PACK_SUFFIX}"
    with tempfile.TemporaryDirectory(dir=pack_dir) as tmp:
        stage = Path(tmp) / "payload"
        stage.write_bytes(payload)
        unique_keys = list(dict.fromkeys(keys))
        for key in unique_keys[1:]:
            link = Path(tmp) / f"{key:016x}{PACK_SUFFIX}"
            link.hardlink_to(stage)
            link.replace(pack_dir / link.name)
        stage.replace(first)
    return first
