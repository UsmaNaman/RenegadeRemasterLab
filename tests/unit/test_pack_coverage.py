from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from pathlib import Path

import pytest

from rrl import db
from rrl.cli.main import main
from rrl.emulators.pack_coverage import pack_coverage

HEADER = (
    "hash\traw_hash\tcolor_format\twidth\theight\tdepth\tlevels\tmin_mip\tmax_mip\t"
    "cubemap\tlinear\tpitch\tlength\tpalette_length\tvram_offset\n"
)


def row(
    key: int, fmt: str = "12", *, cube: int = 0, linear: int = 0, w: int = 4, h: int = 4
) -> str:
    return (
        f"{key:016x}\t{'f' * 16}\t{fmt}\t{w}\t{h}\t1\t1\t0\t0\t{cube}\t{linear}\t"
        "64\t1024\t0\t0x321c000\n"
    )


def test_cli_coverage(workspace: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    dump, pack = tmp_path / "dump", tmp_path / "pack"
    dump.mkdir()
    pack.mkdir()
    (dump / "index.tsv").write_text(
        HEADER
        + row(1)
        + row(2)
        + row(2)
        + row(3, cube=1)
        + HEADER
        + row(4, "0x12", linear=1)
        + row(5, "0x12", linear=1, w=640, h=480)
        + row(5, "0x12", linear=1, w=640, h=480)
        + row(6, "0xfe", w=640, h=480)
        + row(7, linear=1)
        + row(8)[:-3],
        encoding="ascii",
    )
    for key in (1, 4, 5, 99):
        (pack / f"{key:016x}.rgba").write_bytes(b"synthetic")
    (pack / f"{2:016x}.rgba").mkdir()
    (pack / f"{3:016x}.png").touch()
    workspace.mkdir()
    with closing(db.connect(workspace / "rrl.db")) as conn, conn:
        digest = "0" * 64
        conn.execute("INSERT INTO blob (sha256, size) VALUES (?, 0)", (digest,))
        for kind, path, keys in [
            ("extracted", "menu/a.png", [11, 2]),
            ("extracted", "menu/a.png", [2]),
            ("extracted", "map/b.png", [1, 2, 5]),
            ("enhanced", "edited/c.png", [3]),
        ]:
            conn.execute(
                "INSERT INTO artifact (kind, logical_path, blob_sha256, metadata_json)"
                " VALUES (?, ?, ?, ?)",
                (kind, path, digest, json.dumps({"xemu_hashes": [f"{key:016x}" for key in keys]})),
            )

    args = ["pack", "coverage", str(dump), str(pack)]
    assert main([*args, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema_version"] == 1
    assert report["totals"] == {"dumped": 6, "covered": 2, "uncovered": 4}
    assert report["render_targets"] == 1
    assert report["missing_from_pack"] == {f"{2:016x}": ["map/b.png", "menu/a.png"]}
    assert report["unknown_to_rrl"] == 3
    assert [
        (
            g["color_format"],
            g["name"],
            g["cubemap"],
            g["linear"],
            g["dumped"],
            g["covered"],
            g["uncovered"],
        )
        for g in report["by_format"]
    ] == [
        (12, "dxt1", False, False, 2, 1, 1),
        (12, "dxt1", False, True, 1, 0, 1),
        (12, "dxt1", True, False, 1, 0, 1),
        (18, "a8r8g8b8", False, True, 1, 1, 0),
        (254, "0xfe", False, False, 1, 0, 1),
    ]
    assert main(args) == 0
    table = capsys.readouterr().out
    for needle in (
        "6 dumped, 2 covered, 4 uncovered",
        "Render targets (linear 640x480): 1",
        "Unknown to RRL: 3",
        "0xfe",
        "dxt1",
        "menu/a.png",
        "map/b.png",
    ):
        assert needle in table


@pytest.mark.parametrize(
    ("column", "value", "expected"),
    [
        (0, "A" * 16, "hash"),
        (1, "123", "raw_hash"),
        (2, "no", "color_format"),
        (3, "-10", "width"),
        (9, "3", "cubemap"),
        (10, "no", "linear"),
        (14, "0xz", "vram_offset"),
    ],
)
def test_invalid_complete_row(
    tmp_path: Path, conn: sqlite3.Connection, column: int, value: str, expected: str
) -> None:
    fields = row(1).strip().split("\t")
    fields[column] = value
    # A malformed duplicate still needs a diagnostic.
    (tmp_path / "index.tsv").write_text(
        HEADER + row(1) + "\t".join(fields) + "\n", encoding="ascii"
    )
    with pytest.raises(ValueError, match=f"index.tsv:3: .*{expected}"):
        pack_coverage(conn, tmp_path, tmp_path)


def test_header_and_incomplete_rows(
    tmp_path: Path, workspace: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    args = ["pack", "coverage", str(tmp_path), str(tmp_path), "--json"]
    index = tmp_path / "index.tsv"
    for data, detail in [
        (b"hash\tformat\n", ":1: expected"),
        (HEADER.encode() + b"bad\n", ":2: expected"),
        (HEADER.encode() + b"\xff\n", ":2:"),
    ]:
        index.write_bytes(data)
        assert main(args) == 1
        output = capsys.readouterr()
        assert output.out == "" and detail in output.err
    index.write_bytes(HEADER.encode() + b"partial")
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["totals"] == {
        "dumped": 0,
        "covered": 0,
        "uncovered": 0,
    }
