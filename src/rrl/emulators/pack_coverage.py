"""Compare xemu's dump index with pack filenames and extracted artifact metadata."""

from __future__ import annotations

import re
import sqlite3
from collections import defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from rrl.emulators.xemu_textures import PACK_SUFFIX

_COLUMNS = [
    "hash",
    "raw_hash",
    "color_format",
    "width",
    "height",
    "depth",
    "levels",
    "min_mip",
    "max_mip",
    "cubemap",
    "linear",
    "pitch",
    "length",
    "palette_length",
    "vram_offset",
]
_HASH = re.compile(r"[0-9a-f]{16}")
_FORMATS = {
    0x00: "y8",
    0x01: "ay8",
    0x02: "a1r5g5b5",
    0x04: "a4r4g4b4",
    0x05: "r5g6b5",
    0x06: "a8r8g8b8",
    0x07: "x8r8g8b8",
    0x0B: "p8",
    0x0C: "dxt1",
    0x0E: "dxt3",
    0x0F: "dxt5",
    0x19: "a8",
    0x1A: "a8y8",
    0x28: "g8b8",
    # Linear formats have their own NV2A numbers.
    0x10: "a1r5g5b5",
    0x11: "r5g6b5",
    0x12: "a8r8g8b8",
    0x13: "y8",
    0x1B: "ay8",
    0x1D: "a4r4g4b4",
    0x1E: "x8r8g8b8",
    0x1F: "a8",
    0x20: "a8y8",
}


@dataclass(frozen=True)
class Counts:
    dumped: int
    covered: int
    uncovered: int


@dataclass(frozen=True)
class FormatCounts(Counts):
    color_format: int
    name: str
    cubemap: bool
    linear: bool


@dataclass(frozen=True)
class Coverage:
    totals: Counts
    by_format: list[FormatCounts]
    render_targets: int
    missing_from_pack: dict[str, list[str]]
    unknown_to_rrl: int


@dataclass(frozen=True)
class _Texture:
    key: str
    color_format: int
    cubemap: bool
    linear: bool
    render_target: bool


def _parse_row(line: bytes) -> _Texture:
    fields = line.decode("ascii").rstrip("\r\n").split("\t")
    if len(fields) != len(_COLUMNS):
        raise ValueError(f"expected {len(_COLUMNS)} tab-separated columns, got {len(fields)}")
    for name, value in zip(_COLUMNS[:2], fields[:2], strict=True):
        if not _HASH.fullmatch(value):
            raise ValueError(f"{name} must be 16 lowercase hex digits")
    numbers = {}
    for name, value in zip(_COLUMNS[2:], fields[2:], strict=True):
        if not re.fullmatch(r"(?:[0-9]+|0[xX][0-9a-fA-F]+)", value):
            raise ValueError(f"invalid unsigned integer in {name}")
        numbers[name] = int(value, 16 if value.lower().startswith("0x") else 10)
    for name in ("cubemap", "linear"):
        if numbers[name] not in (0, 1):
            raise ValueError(f"{name} must be 0 or 1")
    linear = bool(numbers["linear"])
    return _Texture(
        fields[0],
        numbers["color_format"],
        bool(numbers["cubemap"]),
        linear,
        linear and (numbers["width"], numbers["height"]) == (640, 480),
    )


def _textures(dump: Path) -> Iterator[_Texture]:
    index = dump / "index.tsv"
    if not index.resolve().is_relative_to(dump.resolve()):
        raise ValueError(f"{index} resolves outside the dump folder")
    header = "\t".join(_COLUMNS).encode("ascii")
    with index.open("rb") as stream:
        if stream.readline().rstrip(b"\r\n") != header:
            raise ValueError(f"{index}:1: expected the xemu texture dump header")
        for number, line in enumerate(stream, 2):
            if not line.endswith(b"\n"):
                break  # Even a plausible final offset may still be partially written.
            if line.rstrip(b"\r\n") == header:
                continue  # A second capture can append a fresh header.
            try:
                yield _parse_row(line)
            except ValueError as exc:
                raise ValueError(f"{index}:{number}: {exc}") from exc


def pack_coverage(conn: sqlite3.Connection, dump: Path, pack: Path) -> Coverage:
    pack = pack.resolve()
    packed = {
        path.stem
        for path in pack.iterdir()
        if path.suffix == PACK_SUFFIX
        and _HASH.fullmatch(path.stem)
        and (not path.is_symlink() or path.resolve().is_relative_to(pack))
        and path.is_file()
    }
    seen: set[str] = set()
    missing: set[str] = set()
    groups: dict[tuple[int, bool, bool], list[str]] = defaultdict(list)
    render_targets = 0
    for tex in _textures(dump):
        if tex.key in seen:
            continue
        seen.add(tex.key)
        if tex.render_target:
            render_targets += 1
            continue
        groups[tex.color_format, tex.cubemap, tex.linear].append(tex.key)
        if tex.key not in packed:
            missing.add(tex.key)

    by_format = []
    for (fmt, cube, linear), keys in sorted(groups.items()):
        covered = sum(key in packed for key in keys)
        by_format.append(
            FormatCounts(
                len(keys),
                covered,
                len(keys) - covered,
                fmt,
                _FORMATS.get(fmt, f"0x{fmt:02x}"),
                cube,
                linear,
            )
        )

    paths: dict[str, set[str]] = defaultdict(set)
    if missing:
        for key, path in conn.execute(
            "SELECT h.value, a.logical_path FROM artifact AS a, "
            "json_each(a.metadata_json, '$.xemu_hashes') AS h WHERE a.kind = 'extracted' "
            "UNION ALL "
            "SELECT h.atom, a.logical_path FROM artifact AS a, "
            "json_tree(a.metadata_json, '$.xemu_sub_hashes') AS h "
            "WHERE a.kind = 'extracted' AND h.type = 'text'"
        ):
            if key in missing:
                paths[key].add(path)
    dumped = len(seen) - render_targets
    return Coverage(
        Counts(dumped, dumped - len(missing), len(missing)),
        by_format,
        render_targets,
        {key: sorted(paths[key]) for key in sorted(paths)},
        len(missing) - len(paths),
    )


def format_coverage(report: Coverage) -> str:
    t = report.totals
    lines = [
        f"Total: {t.dumped} dumped, {t.covered} covered, {t.uncovered} uncovered",
        f"Render targets (linear 640x480): {report.render_targets}",
        "Format       NV2A    Cube  Linear   Dumped  Covered  Uncovered",
    ]
    for row in report.by_format:
        lines.append(
            f"{row.name:<12} {row.color_format:#04x}    {int(row.cubemap):>1}      "
            f"{int(row.linear)}  {row.dumped:7d}  {row.covered:7d}  {row.uncovered:9d}"
        )
    lines.append(f"Unknown to RRL: {report.unknown_to_rrl}")
    if report.missing_from_pack:
        lines.append("Packable textures missing from the pack")
        for key, paths in report.missing_from_pack.items():
            lines.extend(f"  {key}  {path}" for path in paths)
    return "\n".join(lines)
