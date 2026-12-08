"""Dropped-mip bindings from a synthetic cache through pack build and coverage."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import struct
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from fixtures.halo2_builder import (
    bitm_meta,
    bitmap_entry,
    bsp_area,
    make_map,
    meta_address,
    scnr_meta,
    tag_datum,
)
from PIL import Image
from test_halo2_lightmaps import BASE, FAKE_BUMP, P8, P8_BUMP, PAL_A, SWIZZLED, _disc
from test_pack_coverage import HEADER, row

from rrl.adapters.xbox_halo2 import bump
from rrl.cli.main import main
from rrl.emulators.xemu_textures import sub_mip_hashes

DXT_ENDS = (128, 160, 168, 176, 184)
INDEX_ENDS = (256, 320, 336, 340, 341)
DXT = bytes(range(184))
INDICES = bytes(i % 251 for i in range(341))


def _streaming_map(*, shared_bindings: bool = False) -> bytes:
    area = bsp_area(BASE, tag_datum(1), [PAL_A], [(1, 0)], [])

    def tags(end: int) -> list[tuple[str, str, int | bytes]]:
        pixels = end + len(area)
        entries = [
            bitmap_entry(16, 16, 14, pixels, len(DXT), flags=3, mips=4),
            bitmap_entry(16, 16, P8, pixels + len(DXT), len(INDICES), flags=SWIZZLED, mips=4),
            bitmap_entry(16, 16, P8_BUMP, pixels + len(DXT), len(INDICES), flags=SWIZZLED, mips=4),
        ]
        if shared_bindings:
            # Same top level but different lower mips; the top key can supply its edited PNG.
            entries.append(
                bitmap_entry(
                    16, 16, 14, pixels + len(DXT) + len(INDICES), len(DXT), flags=3, mips=4
                )
            )
            # The engine also uses the original tail as a standalone 8x8 texture.
            entries.append(bitmap_entry(8, 8, 14, pixels + 128, len(DXT) - 128, flags=3, mips=3))
        out: list[tuple[str, str, int | bytes]] = [("matg", "globals", 0x40)]
        out.append(("bitm", "stream", bitm_meta(meta_address(out, 1), entries)))
        bsp = (end, len(area), BASE, tag_datum(9))
        out.append(("scnr", "scenario", scnr_meta(meta_address(out, 2), [bsp])))
        return out

    alias = DXT[:128] + DXT[128:][::-1] if shared_bindings else b""
    return make_map(tags(len(make_map(tags(0)))), tail=area + DXT + INDICES + alias)


def test_extract_pack_and_find_sub_keys(
    tmp_path: Path,
    workspace: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    xxhash = pytest.importorskip("xxhash")
    monkeypatch.setattr(bump, "BUMP_PALETTE_SHA256", hashlib.sha256(FAKE_BUMP).hexdigest())
    source = _disc(tmp_path, _streaming_map())
    images, pack, dump = (tmp_path / name for name in ("images", "pack", "dump"))
    pack.mkdir()
    dump.mkdir()
    assert main(["source", "add", str(source.path)]) == 0
    assert main(["extract", "1", "--only", "testmap", "--export", str(images)]) == 0
    with closing(sqlite3.connect(workspace / "rrl.db")) as conn:
        metadata = {
            p: json.loads(m)
            for p, m in conn.execute(
                "SELECT logical_path, metadata_json FROM artifact WHERE kind='extracted'"
            )
        }

    lightmap = Image.frombytes("L", (64, 64), bytes(range(256)) * 16).convert("RGBA")
    key = xxhash.xxh3_64_hexdigest(DXT[128:184])
    for index, (raw, ends, palette) in enumerate(
        [(DXT, DXT_ENDS, None), (INDICES, INDEX_ENDS, PAL_A), (INDICES, INDEX_ENDS, FAKE_BUMP)]
    ):
        path = f"testmap/stream_{index:02d}.png"
        mix = xxhash.xxh3_64_intdigest(palette) if palette else 0
        expected = [
            [f"{xxhash.xxh3_64_intdigest(raw[start:end]) ^ mix:016x}" for end in ends[drop:]]
            for drop, start in enumerate((0, ends[0], ends[1]))
        ]
        assert metadata[path]["xemu_hashes"] == expected[0]
        assert metadata[path]["xemu_sub_hashes"] == {"1": expected[1], "2": expected[2]}
        edited = lightmap if index == 1 else Image.new("RGBA", (64, 64), (155, 145, 150, 255))
        edited.save(images / path)

    (dump / "index.tsv").write_text(HEADER + row(int(key, 16), w=8, h=8))
    coverage = ["pack", "coverage", str(dump), str(pack), "--json"]
    capsys.readouterr()
    assert main(coverage) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["missing_from_pack"] == {key: ["testmap/stream_00.png"]}
    assert report["unknown_to_rrl"] == 0

    args = ["pack", "build", "1", str(images), str(pack)]
    for flags, base_sizes in [
        ([], (64, 32, 64)),
        (["--max-side", "32", "--bump-max-side", "16"], (32, 32, 16)),
    ]:
        assert main([*args, *flags]) == 0
        assert "sub-mip keys: 21 written" in capsys.readouterr().out
        for index, side in enumerate(base_sizes):
            meta = metadata[f"testmap/stream_{index:02d}.png"]
            for drop, hashes in [
                (0, meta["xemu_hashes"]),
                (1, meta["xemu_sub_hashes"]["1"]),
                (2, meta["xemu_sub_hashes"]["2"]),
            ]:
                for candidate in hashes:
                    blob = (pack / f"{candidate}.rgba").read_bytes()
                    assert struct.unpack_from("<4s2I", blob) == (
                        b"RRB1" if index == 0 else b"RRT1",
                        side >> drop,
                        side >> drop,
                    )
                if index == 1 and drop:
                    size = (side >> drop, side >> drop)
                    base = lightmap.resize((side, side), Image.Resampling.LANCZOS)
                    expected_pixels = base.resize(size, Image.Resampling.LANCZOS).tobytes()
                    assert blob[16 : 16 + len(expected_pixels)] == expected_pixels
                if index == 2 and drop:
                    pixels = np.frombuffer(blob, np.uint8, count=(side >> drop) ** 2 * 4, offset=16)
                    normals = pixels.reshape(-1, 4)[:, :3] / 127.5 - 1
                    assert np.all(abs(np.linalg.norm(normals, axis=1) - 1) < 1 / 127)
    assert main(coverage) == 0
    assert json.loads(capsys.readouterr().out)["totals"]["covered"] == 1


def test_sub_chain_requires_dimensions_levels_and_stored_bytes() -> None:
    xxhash = pytest.importorskip("xxhash")
    assert not sub_mip_hashes(DXT, "dxt1", 16, 4, 5)
    assert not sub_mip_hashes(DXT, "dxt1", 16, 16, 1)
    assert not sub_mip_hashes(DXT[:159], "dxt1", 16, 16, 5)
    first = xxhash.xxh3_64_hexdigest(DXT[128:160])
    assert sub_mip_hashes(DXT[:167], "dxt1", 16, 16, 5) == {"1": [first]}
    assert sub_mip_hashes(DXT, "dxt1", 16, 16, 2) == {"1": [first]}


def test_full_binding_wins_and_alias_gets_its_own_sub_keys(tmp_path: Path, workspace: Path) -> None:
    xxhash = pytest.importorskip("xxhash")
    source = _disc(tmp_path, _streaming_map(shared_bindings=True))
    images, pack = tmp_path / "images", tmp_path / "pack"
    assert main(["source", "add", str(source.path)]) == 0
    assert main(["extract", "1", "--only", "testmap", "--export", str(images)]) == 0
    parent = images / "testmap"
    Image.new("RGB", (64, 64), "red").save(parent / "stream_00.png")
    (parent / "stream_03.png").unlink()
    Image.new("RGB", (8, 8), "blue").save(parent / "stream_04.png")
    assert main(["pack", "build", "1", str(images), str(pack)]) == 0
    for raw, side in [(DXT[128:], 8), (DXT[128:][::-1], 32)]:
        key = xxhash.xxh3_64_hexdigest(raw)
        assert struct.unpack_from("<4s2I", (pack / f"{key}.rgba").read_bytes()) == (
            b"RRB1",
            side,
            side,
        )
