from __future__ import annotations

import struct
from pathlib import Path

import pytest
from PIL import Image

from rrl.emulators.xemu_textures import (
    INDEXED_PACK_FORMATS,
    PACK_FORMATS,
    candidate_hashes,
    cap_pack_texture,
    content_hash,
    indexed_candidate_hashes,
    pack_cube_texture,
    pack_texture,
    texture_length,
    write_pack_texture,
)
from rrl.processors.textures import decode


def test_dxt1_chain_matches_disc_lod0_after_padding() -> None:
    # 512x512 DXT1 with 9 mips below: 174,776 bytes; bitm LOD0 stores align128 = 174,848
    # (halo2_xbox.md, "Bitmaps"); xemu hashes the unpadded chain.
    assert texture_length("dxt1", 512, 512, 10) == 174_776


def test_cube_faces_are_aligned_then_multiplied() -> None:
    # 64x64 DXT1 cube, 6 mips below: 2,744 per face -> 2,816 aligned -> 16,896, which is the
    # retail LOD0 size of mainmenu's ui_reflection.
    assert texture_length("dxt1", 64, 64, 7, cube=True) == 16_896


def test_uncompressed_non_square_floors_at_one() -> None:
    # 8x2 a8r8g8b8, 4 levels: 8x2, 4x1, 2x1, 1x1 pixels
    assert texture_length("a8r8g8b8", 8, 2, 4) == (16 + 4 + 2 + 1) * 4


def test_linear_uses_pitch_times_height() -> None:
    assert texture_length("a8r8g8b8", 123, 121, 1, pitch=512) == 61_952


def test_bad_shapes() -> None:
    with pytest.raises(ValueError):
        texture_length("dxt1", 4, 4, 0)
    with pytest.raises(ValueError):
        texture_length("a8r8g8b8", 4, 4, 1, cube=True, pitch=64)


def test_content_hash_is_xxh3_64() -> None:
    pytest.importorskip("xxhash")
    assert content_hash(b"") == 0x2D06800538D394C2  # XXH3-64 test vector, seed 0


def test_pack_texture_layout_bc3() -> None:
    # 8x4 guest upscaled 2x to 16x8, with alpha: BC3, levels 16x8, 8x4, 4x2, 2x1, 1x1
    blob = pack_texture(Image.new("RGBA", (16, 8), (1, 2, 3, 4)), 8, 4)
    assert blob[:4] == b"RRB3"
    assert struct.unpack("<3I", blob[4:16]) == (16, 8, 5)
    assert len(blob) == 16 + (8 + 2 + 1 + 1 + 1) * 16  # 4x4 blocks, partial ones round up


def test_pack_non_power_of_two_guest(tmp_path: Path) -> None:
    path = write_pack_texture(tmp_path, [1], Image.new("RGB", (12, 20)), 3, 5)
    blob = path.read_bytes()
    assert struct.unpack("<4s3I", blob[:16]) == (b"RRB1", 12, 20, 5)
    assert len(blob) == 16 + (15 + 6 + 2 + 1 + 1) * 8


def test_pack_texture_opaque_is_bc1_and_decodes_back() -> None:
    blob = pack_texture(Image.new("RGB", (8, 8), (255, 0, 0)), 8, 8)
    assert blob[:4] == b"RRB1"
    assert len(blob) == 16 + (4 + 1 + 1 + 1) * 8
    assert decode(blob[16:48], "dxt1", 8, 8).getpixel((3, 3)) == (255, 0, 0, 255)


@pytest.mark.parametrize("size", [(24, 12), (16, 16), (4, 2)])
def test_pack_texture_rejects_non_power_of_two_scale(size: tuple[int, int]) -> None:
    with pytest.raises(ValueError):
        pack_texture(Image.new("RGBA", size), 8, 4)


def test_write_pack_texture_links_every_key(tmp_path: Path) -> None:
    path = write_pack_texture(tmp_path, [0xAB, 0xCD], Image.new("RGB", (4, 4)), 4, 4)
    assert path.name == "00000000000000ab.rgba"
    assert sorted(p.name for p in tmp_path.iterdir()) == [path.name, "00000000000000cd.rgba"]
    assert path.stat().st_nlink == 2
    write_pack_texture(tmp_path, [0xAB, 0xCD], Image.new("RGB", (8, 8)), 4, 4)  # rebuild
    assert (tmp_path / "00000000000000cd.rgba").read_bytes()[4:8] == b"\x08\0\0\0"


def test_capped_pack_header_and_guest_floor(tmp_path: Path) -> None:
    image = Image.new("RGB", (2048, 96))
    for cap, expected in [(1024, (1024, 48)), (1000, (512, 24)), (1, (512, 24))]:
        replacement = cap_pack_texture(image, 512, 24, cap, bump=False)
        path = write_pack_texture(tmp_path, [1], replacement, 512, 24)
        assert struct.unpack_from("<2I", path.read_bytes(), 4) == expected

    with pytest.raises(ValueError, match="times a power of two"):
        cap_pack_texture(Image.new("RGB", (2049, 96)), 512, 24, 1024, bump=False)


def test_candidate_hashes_stop_at_stored_data() -> None:
    pytest.importorskip("xxhash")
    raw = bytes(range(52))  # 8x8 DXT1 levels are 32, 8, 8, 8... bytes: three fit in 52
    keys = candidate_hashes(raw, "dxt1", 8, 8, 6)
    assert keys == [content_hash(raw[:n]) for n in (32, 40, 48)]
    assert candidate_hashes(raw[:31], "dxt1", 8, 8, 4) == []


def test_pack_formats_exclude_indexed_and_signed() -> None:
    assert {"p8", "p8_bump"} == INDEXED_PACK_FORMATS
    assert not PACK_FORMATS & {"p8", "p8_bump", "v8u8", "g8b8"}
    assert {"a4r4g4b4", "x8r8g8b8", "a8y8"} <= PACK_FORMATS


@pytest.mark.parametrize("fmt", ["p8", "p8_bump"])
def test_indexed_keys_hash_exact_prefix_and_palette(fmt: str) -> None:
    xxhash = pytest.importorskip("xxhash")
    raw = bytes(range(22))  # 8x2, 4x1, 2x1 fit, the final 1x1 does not.
    palette = bytes(range(256)) * 4
    for colors in (palette, palette[::-1]):
        expected = [
            xxhash.xxh3_64_intdigest(raw[:end]) ^ xxhash.xxh3_64_intdigest(colors)
            for end in (16, 20, 22)
        ]
        assert indexed_candidate_hashes(raw, colors, fmt, 8, 2, 4) == expected


@pytest.mark.parametrize("length", [0, 1023, 1025])
def test_indexed_key_needs_one_complete_palette(length: int) -> None:
    with pytest.raises(ValueError, match="expected 1024"):
        indexed_candidate_hashes(b"x", bytes(length), "p8", 1, 1, 1)


@pytest.mark.parametrize("alpha", [255, 85])
def test_cube_face_major_chains_share_one_magic(alpha: int) -> None:
    colours = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 255, 0), (255, 0, 255), (0, 255, 255)]
    faces = [
        Image.new("RGBA", (16, 16), (*rgb, alpha if n == 4 else 255))
        for n, rgb in enumerate(colours)
    ]
    blob = pack_cube_texture(faces, 4, 4, max_side=8)
    magic, fmt, block = (b"RRB1", "dxt1", 8) if alpha == 255 else (b"RRB3", "dxt5", 16)
    assert struct.unpack_from("<4s3I", blob) == (magic, 8, 8, 4)
    assert len(blob) == 16 + 6 * (4 + 1 + 1 + 1) * block
    pos = 16
    for n, rgb in enumerate(colours):
        for side, blocks in [(8, 4), (4, 1), (2, 1), (1, 1)]:
            end = pos + blocks * block
            decoded = decode(blob[pos:end], fmt, side, side)
            assert decoded.getpixel((0, 0)) == (*rgb, alpha if n == 4 else 255)
            pos = end


def test_cube_requires_six_matching_faces_before_size_cap() -> None:
    faces = [Image.new("RGB", (8, 8))] * 5
    with pytest.raises(ValueError, match="six faces"):
        pack_cube_texture(faces, 4, 4)
    with pytest.raises(ValueError, match="same dimensions"):
        pack_cube_texture([*faces, Image.new("RGB", (4, 4))], 4, 4, max_side=4)
