"""Codec de cubos: dicionário de cubos únicos + índices em ordem Z + RLE.

Uma grade 3D é armazenada como:

- ``dictionary``: cada cubo único aparece uma vez;
- ``runs``: pares ``[índice, repetições]`` percorrendo a grade em ordem
  linear ou Z (Morton);
- ``compression``: ``zlib``, ``lzma`` ou ``none`` sobre os runs.

A decodificação é exata: os mesmos cubos voltam na mesma posição.
"""

from __future__ import annotations

import argparse
import base64
import json
import lzma
import zlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

FORMAT_VERSION = 1
ORDERS = ("z", "linear")
COMPRESSIONS = ("zlib", "lzma", "none")
COMPRESSORS = {
    "zlib": (zlib.compress, zlib.decompress),
    "lzma": (lzma.compress, lzma.decompress),
}


@dataclass(frozen=True)
class CubeGrid:
    size: tuple[int, int, int]
    cubes: tuple[Any, ...]

    def __post_init__(self) -> None:
        nx, ny, nz = self.size
        if nx <= 0 or ny <= 0 or nz <= 0:
            raise ValueError("size must be positive")
        if nx * ny * nz != len(self.cubes):
            raise ValueError(
                f"size {self.size} needs {nx * ny * nz} cubes, "
                f"got {len(self.cubes)}"
            )


def z_order(size: tuple[int, int, int]) -> Iterator[tuple[int, int, int]]:
    nx, ny, nz = size
    yield from _z_order(0, nx, 0, ny, 0, nz)


def _z_order(
    x0: int, x1: int, y0: int, y1: int, z0: int, z1: int
) -> Iterator[tuple[int, int, int]]:
    if x0 >= x1 or y0 >= y1 or z0 >= z1:
        return
    if x1 - x0 == 1 and y1 - y0 == 1 and z1 - z0 == 1:
        yield (x0, y0, z0)
        return
    xm = (x0 + x1 + 1) // 2
    ym = (y0 + y1 + 1) // 2
    zm = (z0 + z1 + 1) // 2
    for dz, (za, zb) in enumerate(((z0, zm), (zm, z1))):
        if za >= zb:
            continue
        for dy, (ya, yb) in enumerate(((y0, ym), (ym, y1))):
            if ya >= yb:
                continue
            for dx, (xa, xb) in enumerate(((x0, xm), (xm, x1))):
                if xa >= xb:
                    continue
                yield from _z_order(xa, xb, ya, yb, za, zb)


def _cube_key(cube: Any) -> str:
    return json.dumps(cube, sort_keys=True, ensure_ascii=False)


def _ordered_linear_indices(
    size: tuple[int, int, int], order: str
) -> Iterator[int]:
    nx, ny, _nz = size
    if order == "linear":
        for index in range(nx * ny * size[2]):
            yield index
        return
    if order != "z":
        raise ValueError(f"unknown order: {order}")
    for x, y, z in z_order(size):
        yield (z * ny + y) * nx + x


def _runs(values: Iterator[int]) -> list[list[int]]:
    runs: list[list[int]] = []
    for value in values:
        if runs and runs[-1][0] == value:
            runs[-1][1] += 1
        else:
            runs.append([value, 1])
    return runs


def encode(
    grid: CubeGrid,
    *,
    order: str = "z",
    compression: str = "zlib",
) -> dict[str, Any]:
    if order not in ORDERS:
        raise ValueError(f"unknown order: {order}")
    if compression not in COMPRESSIONS:
        raise ValueError(f"unknown compression: {compression}")
    dictionary: list[Any] = []
    positions: dict[str, int] = {}
    indices = []
    for cube in grid.cubes:
        key = _cube_key(cube)
        index = positions.get(key)
        if index is None:
            index = len(dictionary)
            positions[key] = index
            dictionary.append(cube)
        indices.append(index)
    ordered = (indices[index] for index in _ordered_linear_indices(
        grid.size, order
    ))
    runs = _runs(ordered)
    payload: dict[str, Any] = {
        "version": FORMAT_VERSION,
        "size": list(grid.size),
        "order": order,
        "dictionary": dictionary,
        "compression": compression,
    }
    raw = json.dumps(runs, separators=(",", ":")).encode("utf-8")
    if compression == "none":
        payload["runs"] = runs
    else:
        compress, _ = COMPRESSORS[compression]
        payload["runs"] = base64.b64encode(compress(raw)).decode("ascii")
    return payload


def _payload_runs(payload: dict[str, Any]) -> list[list[int]]:
    compression = payload.get("compression", "none")
    runs = payload.get("runs")
    if compression == "none":
        if not isinstance(runs, list):
            raise ValueError("runs must be a list")
        return runs
    if compression not in COMPRESSORS:
        raise ValueError(f"unknown compression: {compression}")
    if not isinstance(runs, str):
        raise ValueError("compressed runs must be base64 text")
    _, decompress = COMPRESSORS[compression]
    raw = decompress(base64.b64decode(runs.encode("ascii")))
    decoded = json.loads(raw.decode("utf-8"))
    if not isinstance(decoded, list):
        raise ValueError("runs payload must be a list")
    return decoded


def decode(payload: dict[str, Any]) -> CubeGrid:
    version = payload.get("version")
    if version != FORMAT_VERSION:
        raise ValueError(f"unsupported version: {version}")
    size_data = payload.get("size")
    if (
        not isinstance(size_data, list)
        or len(size_data) != 3
        or any(
            isinstance(value, bool)
            or not isinstance(value, int)
            or value <= 0
            for value in size_data
        )
    ):
        raise ValueError("size must be three positive integers")
    size = (size_data[0], size_data[1], size_data[2])
    dictionary = payload.get("dictionary")
    if not isinstance(dictionary, list):
        raise ValueError("dictionary must be a list")
    order = payload.get("order", "z")
    if order not in ORDERS:
        raise ValueError(f"unknown order: {order}")
    count = size[0] * size[1] * size[2]
    cubes: list[Any] = [None] * count
    positions = list(_ordered_linear_indices(size, order))
    cursor = 0
    for run in _payload_runs(payload):
        if (
            not isinstance(run, list)
            or len(run) != 2
            or any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in run
            )
        ):
            raise ValueError("each run must be [index, count]")
        index, repeats = run
        if index < 0 or index >= len(dictionary):
            raise ValueError(f"run index out of range: {index}")
        if repeats <= 0:
            raise ValueError(f"run count must be positive: {repeats}")
        if cursor + repeats > count:
            raise ValueError("runs exceed grid size")
        cube = dictionary[index]
        for offset in range(repeats):
            cubes[positions[cursor + offset]] = cube
        cursor += repeats
    if cursor != count:
        raise ValueError(f"runs cover {cursor} of {count} cubes")
    return CubeGrid(size, tuple(cubes))


def encode_file(
    source: Path,
    target: Path,
    *,
    order: str = "z",
    compression: str = "zlib",
) -> dict[str, Any]:
    data = json.loads(source.read_text(encoding="utf-8"))
    grid = CubeGrid(
        tuple(data["size"]), tuple(data["cubes"])
    )
    payload = encode(grid, order=order, compression=compression)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(payload, separators=(",", ":"), ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return payload


def decode_file(source: Path, target: Path) -> CubeGrid:
    payload = json.loads(source.read_text(encoding="utf-8"))
    grid = decode(payload)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(
        json.dumps(
            {"size": list(grid.size), "cubes": list(grid.cubes)},
            ensure_ascii=False,
        )
        + "\n",
        encoding="utf-8",
    )
    return grid


def stats(payload: dict[str, Any]) -> dict[str, Any]:
    size_data = payload.get("size")
    if not isinstance(size_data, list) or len(size_data) != 3:
        raise ValueError("size must be three integers")
    cells = int(size_data[0]) * int(size_data[1]) * int(size_data[2])
    runs = _payload_runs(payload)
    encoded = len(
        json.dumps(payload, separators=(",", ":")).encode("utf-8")
    )
    dictionary = payload.get("dictionary")
    unique = len(dictionary) if isinstance(dictionary, list) else 0
    return {
        "cells": cells,
        "unique_cubes": unique,
        "runs": len(runs),
        "payload_bytes": encoded,
        "cells_per_byte": round(cells / encoded, 2) if encoded else 0,
        "compression": payload.get("compression", "none"),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cube_codec.py",
        description="Dicionário de cubos + ordem Z + RLE",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    encode_parser = commands.add_parser("encode", help="grade JSON -> cubo")
    encode_parser.add_argument("input", type=Path)
    encode_parser.add_argument("output", type=Path)
    encode_parser.add_argument("--order", choices=ORDERS, default="z")
    encode_parser.add_argument(
        "--compression", choices=COMPRESSIONS, default="zlib"
    )
    decode_parser = commands.add_parser("decode", help="cubo -> grade JSON")
    decode_parser.add_argument("input", type=Path)
    decode_parser.add_argument("output", type=Path)
    stats_parser = commands.add_parser("stats", help="estatísticas do cubo")
    stats_parser.add_argument("input", type=Path)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "encode":
        payload = encode_file(
            args.input,
            args.output,
            order=args.order,
            compression=args.compression,
        )
        print(json.dumps(stats(payload), ensure_ascii=False))
        return 0
    if args.command == "decode":
        grid = decode_file(args.input, args.output)
        nx, ny, nz = grid.size
        print(f"{nx}x{ny}x{nz} = {len(grid.cubes)} cubos")
        return 0
    payload = json.loads(args.input.read_text(encoding="utf-8"))
    print(json.dumps(stats(payload), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
