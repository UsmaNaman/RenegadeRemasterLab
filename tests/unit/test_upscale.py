from __future__ import annotations

import io
import json
import os
import struct
import sys
from collections.abc import Iterator, Sequence
from contextlib import closing
from pathlib import Path

import numpy as np
import pytest
from PIL import Image
from test_halo2_bitmaps import CUBE_RAW, _extract_disc
from test_pack_coverage import HEADER, row

from rrl import db
from rrl.api import Asset, Source
from rrl.cli.main import main
from rrl.core.extraction import run_extract
from rrl.core.sources import add_source
from rrl.processors.textures import to_png
from rrl.processors.upscale import Texture, upscale_batch
from rrl.store.blobs import blob_path


@pytest.fixture
def backend(tmp_path: Path) -> Path:
    script = tmp_path / "fake_upscaler.py"
    script.write_text(
        """import argparse
from collections.abc import Iterator, Sequence
from contextlib import closing
from pathlib import Path
from PIL import Image

p = argparse.ArgumentParser()
for flag in ("-i", "-o", "-s", "-n", "-m", "-f"):
    p.add_argument(flag, required=True)
args = p.parse_args()
assert args.s == "4" and args.f == "png"
assert Path(args.m) == Path(__file__).parent / "models"
for path in Path(args.i).glob("*.png"):
    with Image.open(path) as image:
        assert image.mode == "RGB"
        with Path(__file__).with_name("calls").open("a") as log:
            print(args.n, image.size, file=log)
        factor = 1 if args.n == "bad-size" else 4
        image.resize((image.width * factor, image.height * factor)).save(Path(args.o) / path.name)
""",
        encoding="utf-8",
    )
    if os.name == "nt":
        launcher = tmp_path / "fake_upscaler.cmd"
        launcher.write_text(f'@"{sys.executable}" "%~dp0fake_upscaler.py" %*\n')
    else:
        launcher = tmp_path / "fake_upscaler"
        launcher.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{script}" "$@"\n')
        launcher.chmod(0o755)
    return launcher


def test_backend_preserves_palette_transparency(backend: Path, tmp_path: Path) -> None:
    path = tmp_path / "palette.png"
    image = Image.new("P", (2, 1))
    image.putpalette([255, 0, 0, 0, 255, 0])
    image.putpixel((1, 0), 1)
    image.save(path, transparency=0)
    (data,) = upscale_batch(backend, "test", [Texture(path, 2)], tmp_path)
    with Image.open(io.BytesIO(data)) as result:
        assert result.size == (4, 2)
        assert result.getchannel("A").getextrema() == (0, 255)


def test_backend_rejects_wrong_dimensions(backend: Path, tmp_path: Path) -> None:
    path = tmp_path / "rgb.png"
    Image.new("RGB", (2, 2)).save(path)
    with pytest.raises(ValueError, match="expected 8x8"):
        list(upscale_batch(backend, "bad-size", [Texture(path, 4)], tmp_path))


def test_packable_only_upscales_extracted_linear_bitmap(
    workspace: Path, tmp_path: Path, backend: Path
) -> None:
    pytest.importorskip("xxhash")
    export, out = tmp_path / "export", tmp_path / "out"
    assert main(["source", "add", str(_extract_disc(tmp_path))]) == 0
    assert main(["extract", "1", "--only", "testmap", "--export", str(export)]) == 0
    path = "testmap/objects/thing_00.png"
    assert (
        main(
            [
                "upscale",
                "1",
                "--export",
                str(export),
                "--out",
                str(out),
                "--only",
                path,
                "--packable-only",
                "--upscaler",
                str(backend),
            ]
        )
        == 0
    )
    with Image.open(out / path) as image:
        assert image.size == (12, 8)


def test_cube_upscale_pack_and_coverage(
    workspace: Path, tmp_path: Path, backend: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    xxhash = pytest.importorskip("xxhash")
    export, out, pack = (tmp_path / d for d in ("export", "out", "pack"))
    assert main(["source", "add", str(_extract_disc(tmp_path))]) == 0
    assert main(["extract", "1", "--only", "testmap", "--export", str(export)]) == 0
    base = "testmap/objects/thing_02_face"
    args = [
        "upscale",
        "1",
        "--export",
        str(export),
        "--out",
        str(out),
        "--only",
        base,
        "--packable-only",
        "--scale",
        "4",
        "--max-side",
        "32",
        "--upscaler",
        str(backend),
    ]
    assert main(args) == 0
    assert len((tmp_path / "calls").read_text().splitlines()) == 6
    for face in range(6):
        with Image.open(out / f"{base}{face}.png") as image:
            assert image.size == (32, 32)
    last = out / f"{base}5.png"
    saved = last.read_bytes()
    last.unlink()
    build = ["pack", "build", "1", str(out), str(pack), "--max-side", "16"]
    assert main(build) == 0
    assert "cube maps: 0 packed, 1 incomplete" in capsys.readouterr().out
    assert not list(pack.iterdir())
    Image.new("RGB", (16, 16)).save(last)
    assert main(build) == 0
    assert "same dimensions" in capsys.readouterr().out
    assert not list(pack.iterdir())
    last.write_bytes(saved)
    assert main(build) == 0
    assert "cube maps: 1 packed, 0 incomplete" in capsys.readouterr().out
    keys = [xxhash.xxh3_64_hexdigest(CUBE_RAW[:span]) for span in (768, 1536)]
    assert sorted(p.stem for p in pack.iterdir()) == sorted(keys)
    a, b = [pack / f"{key}.rgba" for key in keys]
    assert a.samefile(b)
    assert struct.unpack_from("<4s3I", a.read_bytes()) == (b"RRB1", 16, 16, 5)
    dump = tmp_path / "dump"
    dump.mkdir()
    (dump / "index.tsv").write_text(HEADER + row(int(keys[1], 16), cube=1, w=16, h=16))
    assert main(["pack", "coverage", str(dump), str(pack), "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["totals"] == {"covered": 1, "dumped": 1, "uncovered": 0}
    assert report["by_format"][0]["cubemap"]


class SyntheticTextures:
    id, version, capabilities = "xbox.halo2", "1", frozenset({"extract"})

    def extract(self, source: Source, selection: Sequence[str] | None = None) -> Iterator[Asset]:
        cutout = Image.new("RGBA", (2, 2), (30, 60, 90, 255))
        cutout.putalpha(Image.frombytes("L", (2, 2), bytes([0, 64, 155, 255])))
        data = to_png(cutout)
        yield Asset("a/wall.png", data, "image/png", {"format": "dxt5", "xemu_hashes": ["01"]})
        yield Asset("b/wall.png", data, "image/png", {"format": "dxt5"})
        yield Asset("c/cube_face0.png", to_png(Image.new("RGB", (3, 1))), "image/png", {"face": 0})
        for fmt in ("p8_bump", "v8u8", "g8b8", "p8"):
            yield Asset(f"a/{fmt}.png", data, "image/png", {"format": fmt})
        yield Asset("a/volume.png", data, "image/png", {"type": "3d", "slice": 0})
        yield Asset("a/scene.glb", b"synthetic model", "model/gltf-binary")


@pytest.fixture
def export_args(workspace: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> list[str]:
    monkeypatch.delenv("RRL_UPSCALER", raising=False)
    workspace.mkdir()
    source = tmp_path / "synthetic-source"
    source.write_bytes(b"synthetic")
    export = tmp_path / "export"
    with closing(db.connect(workspace / "rrl.db")) as conn:
        sid, src = add_source(conn, source)
        run_extract(conn, workspace / "store", sid, src, SyntheticTextures(), export_dir=export)  # type: ignore[arg-type]
    source.unlink()  # Upscaling a registered export works with its original offline.
    return ["upscale", str(sid), "--export", str(export), "--out", str(tmp_path / "out")]


def test_full_export_resume_and_lineage(
    workspace: Path,
    tmp_path: Path,
    export_args: list[str],
    backend: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    args = [*export_args, "--upscaler", str(backend), "--model", "local-4x", "--max-side", "8"]
    assert main(args) == 0
    report = capsys.readouterr().out
    for fmt in ("p8_bump", "v8u8", "g8b8"):
        assert f"skipped a/{fmt}.png: {fmt} bump/normal map" in report
    assert "skipped a/p8.png: P8 lightmap" in report
    assert "skipped a/volume.png: 3D texture slice" in report
    out, export = tmp_path / "out", tmp_path / "export"
    paths = {"a/wall.png", "b/wall.png", "c/cube_face0.png"}
    assert {p.relative_to(out).as_posix() for p in out.rglob("*") if p.is_file()} == paths
    with Image.open(out / "a/wall.png") as image, Image.open(export / "a/wall.png") as original:
        assert image.size == (8, 8)
        assert (
            image.getchannel("A").tobytes()
            == original.getchannel("A").resize((8, 8), Image.Resampling.LANCZOS).tobytes()
        )
    with Image.open(out / "c/cube_face0.png") as image:
        assert image.size == (6, 2)
        assert image.mode == "RGB"
    assert sorted((tmp_path / "calls").read_text().splitlines()) == [
        "local-4x (2, 2)",
        "local-4x (3, 1)",
    ]

    stamp = (out / "a/wall.png").stat().st_mtime_ns
    (out / "b/wall.png").unlink()
    assert main(args) == 0
    assert "upscaled 0 unique textures" in capsys.readouterr().out
    assert (out / "a/wall.png").stat().st_mtime_ns == stamp
    assert (out / "b/wall.png").read_bytes() == (out / "a/wall.png").read_bytes()
    assert len((tmp_path / "calls").read_text().splitlines()) == 2

    with closing(db.connect(workspace / "rrl.db")) as conn:
        ops = conn.execute("SELECT * FROM operation WHERE op = 'upscale'").fetchall()
        assert len(ops) == 2
        for op in ops:
            assert op["source_id"] == 1 and op["status"] == "succeeded"
            assert json.loads(op["params_json"])["max_side"] == 8
            assert json.loads(op["tools_json"])["upscaler"] == str(backend.resolve())
            edges = dict(
                conn.execute(
                    "SELECT role, count(*) FROM edge WHERE operation_id = ? GROUP BY role",
                    (op["id"],),
                )
            )
            assert edges == {"input": 3, "output": 3}
        rows = conn.execute("SELECT * FROM artifact WHERE kind = 'enhanced'").fetchall()
        assert len(rows) == 3
        for row in rows:
            name = row["logical_path"]
            meta = json.loads(row["metadata_json"])
            (original_id,) = conn.execute(
                "SELECT id FROM artifact WHERE kind = 'extracted' AND logical_path = ?", (name,)
            ).fetchone()
            assert meta == {
                "source_artifact_id": original_id,
                "scale": 2 if name.startswith("c/") else 4,
                "model": "local-4x",
            }
            assert (out / name).read_bytes() == blob_path(
                workspace / "store", row["blob_sha256"]
            ).read_bytes()


def test_prefix_packable_and_backend_precedence(
    workspace: Path,
    tmp_path: Path,
    export_args: list[str],
    backend: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (workspace / "rrl.toml").write_text(f"[tools]\nupscaler = '{backend}'\n")
    assert main(["doctor"]) == 0
    assert str(backend) in capsys.readouterr().out
    args = [*export_args, "--scale", "2", "--only", "a/wall", "b/", "--packable-only"]
    args[1] = str(tmp_path / "synthetic-source")
    assert main(args) == 0
    assert "skipped b/wall.png: no xemu pack hashes" in capsys.readouterr().out
    assert list((tmp_path / "out").rglob("*.png")) == [tmp_path / "out/a/wall.png"]
    with Image.open(tmp_path / "out/a/wall.png") as result:
        assert result.size == (4, 4)
    monkeypatch.setenv("RRL_UPSCALER", str(tmp_path / "missing"))
    assert main(args) == 1  # Environment overrides TOML.
    assert "missing or not executable" in capsys.readouterr().err
    assert main([*args, "--upscaler", str(backend)]) == 0  # Explicit path overrides both.


def test_missing_backend_and_failed_inference_recorded(
    workspace: Path,
    tmp_path: Path,
    export_args: list[str],
    backend: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["doctor"]) == 0
    assert "optional: realesrgan-ncnn-vulkan" in capsys.readouterr().out
    assert main(export_args) == 1
    assert "--upscaler PATH, RRL_UPSCALER" in capsys.readouterr().err
    monkeypatch.setenv("RRL_UPSCALER", str(backend))
    assert main([*export_args, "--model", "bad-size"]) == 1
    assert "expected 8x8" in capsys.readouterr().err
    with closing(db.connect(workspace / "rrl.db")) as conn:
        assert [
            r[0] for r in conn.execute("SELECT status FROM operation WHERE op = 'upscale'")
        ] == [
            "failed",
            "failed",
        ]
        assert (
            conn.execute("SELECT count(*) FROM artifact WHERE kind = 'enhanced'").fetchone()[0] == 0
        )
    assert not list((tmp_path / "out").rglob("*.png"))


def test_rejects_edited_source_or_output(
    tmp_path: Path, export_args: list[str], backend: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = [*export_args, "--only", "a/wall", "--upscaler", str(backend)]
    assert main(args) == 0
    dest = tmp_path / "out/a/wall.png"
    dest.write_bytes(b"edited")
    assert main(args) == 1
    assert "existing output differs" in capsys.readouterr().err and dest.read_bytes() == b"edited"
    (tmp_path / "export/a/wall.png").write_bytes(b"different export")
    assert main(args) == 1
    assert "does not match an extracted blob" in capsys.readouterr().err
    assert len((tmp_path / "calls").read_text().splitlines()) == 1


def test_p8_from_another_adapter_is_eligible(
    workspace: Path,
    tmp_path: Path,
    export_args: list[str],
    backend: Path,
) -> None:
    with closing(db.connect(workspace / "rrl.db")) as conn, conn:
        conn.execute("UPDATE operation SET adapter_id = 'test.palette' WHERE op = 'extract'")
    assert main([*export_args, "--only", "a/p8.png", "--upscaler", str(backend)]) == 0
    assert (tmp_path / "out/a/p8.png").is_file()


def test_plain_folder(
    workspace: Path, tmp_path: Path, backend: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    dump, out = tmp_path / "dump", tmp_path / "out"
    (dump / "part").mkdir(parents=True)
    name = "part/01-A.PNG"
    Image.new("RGBA", (3, 2), (40, 50, 60, 77)).save(dump / name)
    (dump / "notes.txt").touch()
    args = [
        "upscale",
        "--pngs",
        str(dump),
        str(out),
        "--upscaler",
        str(backend),
        "--model",
        "local-4x",
        "--max-side",
        "10",
    ]
    assert main(args) == 0
    with Image.open(out / name) as image:
        assert image.size == (6, 4)
        assert image.getchannel("A").getextrema() == (77, 77)
    assert not (out / "notes.txt").exists()
    pack = tmp_path / "pack"
    assert (
        main(
            [
                "pack",
                "pcsx2",
                str(dump / "part"),
                str(out / "part"),
                str(pack),
                "--serial",
                "SLUS-12345",
            ]
        )
        == 0
    )
    replacement = pack / "textures/SLUS-12345/replacements/01-A.PNG"
    assert replacement.read_bytes() == (out / name).read_bytes()
    assert (tmp_path / "calls").read_text().strip() == "local-4x (3, 2)"
    with closing(db.connect(workspace / "rrl.db")) as conn:
        op = conn.execute("SELECT source_id, status FROM operation WHERE op = 'upscale'").fetchone()
        assert tuple(op) == (None, "succeeded")
    with pytest.raises(SystemExit):
        main([*args, "--packable-only"])
    assert "--pngs cannot use" in capsys.readouterr().err
    assert (
        main(["upscale", "--pngs", str(dump), str(dump / "nested"), "--upscaler", str(backend)])
        == 1
    )


@pytest.mark.parametrize("first", [None, "a/p8.png", "a/p8_bump.png"])
def test_indexed_colour_and_bump_share_inference(
    first: str | None, workspace: Path, tmp_path: Path, export_args: list[str], backend: Path
) -> None:
    # All four fixtures share PNG bytes, but two are signed and only the bump needs fixing.
    with closing(db.connect(workspace / "rrl.db")) as conn, conn:
        conn.execute(
            "UPDATE artifact SET metadata_json = json_set(metadata_json, '$.xemu_hashes',"
            " json_array('ff')) WHERE json_extract(metadata_json, '$.format')"
            " IN ('p8', 'p8_bump', 'g8b8', 'v8u8')"
        )
    args = [*export_args, "--upscaler", str(backend), "--packable-only", "--only"]
    if first:
        assert main([*args, first]) == 0
    assert main([*args, "a/p8", "a/g8b8", "a/v8u8"]) == 0
    out = tmp_path / "out/a"
    assert sorted(p.name for p in out.iterdir()) == ["p8.png", "p8_bump.png"]
    with Image.open(out / "p8_bump.png") as bump, Image.open(out / "p8.png") as light:
        normals = np.asarray(bump.convert("RGB")) / 127.5 - 1
        assert np.max(np.abs(np.linalg.norm(normals, axis=2) - 1)) <= 1 / 127
        assert bump.getchannel("A").tobytes() == light.getchannel("A").tobytes()
        assert light.getpixel((4, 4))[:3] == (30, 60, 90)
    with closing(db.connect(workspace / "rrl.db")) as conn:
        results = dict(
            conn.execute("SELECT logical_path, blob_sha256 FROM artifact WHERE kind = 'enhanced'")
        )
    for name, sha in results.items():
        path = tmp_path / "out" / name
        assert blob_path(workspace / "store", sha).read_bytes() == path.read_bytes()
        path.unlink()
    assert len(results) == 2 and len(set(results.values())) == 2
    assert main([*args, "a/p8"]) == 0
    for name, sha in results.items():
        assert (tmp_path / "out" / name).read_bytes() == blob_path(
            workspace / "store", sha
        ).read_bytes()
    assert len((tmp_path / "calls").read_text().splitlines()) == 1


def test_adapter_skip_flag_is_honoured() -> None:
    from rrl.processors.upscale import _skip_reason

    flagged = {"format": "a8y8", "xemu_hashes": ["1"], "upscale": "skip", "upscale_reason": "ramp"}
    assert _skip_reason(flagged, "xbox.halo2", True) == "ramp"
    assert _skip_reason({"format": "a8y8", "xemu_hashes": ["1"]}, "xbox.halo2", True) is None


def test_halo2_no_upscale_rules() -> None:
    from rrl.adapters.xbox_halo2 import _no_upscale

    meter = _no_upscale("2d", "ui\\hud\\bitmaps\\new_hud\\meters\\shield_meter")
    assert meter == {"upscale": "skip", "upscale_reason": "HUD meter ramp"}
    assert _no_upscale("cube", "rasterizer\\vector_normalization")["upscale_reason"] == (
        "vector lookup cube map"
    )
    camo = _no_upscale("2d", "ui\\hud\\bitmaps\\new_hud\\meters\\active_camo")
    assert camo["upscale"] == "skip"
    reticle = _no_upscale("2d", "ui\\hud\\bitmaps\\hud_reticles")
    assert reticle == {"pack_format": "uncompressed"}  # upscaled, but packed raw
    assert _no_upscale("2d", "scenarios\\bitmaps\\meter_panel") == {}  # not under hud
    scope = _no_upscale("2d", "ui\\hud\\bitmaps\\new_hud\\scope_masks\\battle_rifle_scope_mask")
    assert scope["upscale_reason"] == "HUD scope overlay pieces"
    assert _no_upscale("cube", "objects\\bitmaps\\reflection_maps\\beach") == {}
