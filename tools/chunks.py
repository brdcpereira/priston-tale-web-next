"""Cache LRU de chunks 3D determinísticos, guardados comprimidos.

Cada chunk é gerado sob demanda a partir de ``(seed, coordenada)`` e fica no
cache já codificado pelo ``cube_codec`` (dicionário + ordem Z + RLE). É a base
para o mundo streamado: memória limitada ao raio de interesse.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable, Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from tools.cube_codec import CubeGrid, decode, encode  # noqa: E402

MASK64 = 0xFFFFFFFFFFFFFFFF


@dataclass(frozen=True)
class ChunkCoord:
    x: int
    y: int
    z: int

    def to_dict(self) -> list[int]:
        return [self.x, self.y, self.z]


@dataclass
class ChunkStats:
    hits: int = 0
    misses: int = 0
    evictions: int = 0
    generated: int = 0
    delta_hits: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "generated": self.generated,
            "delta_hits": self.delta_hits,
        }


class ChunkCache:
    def __init__(
        self,
        generator: Callable[[ChunkCoord], CubeGrid],
        *,
        max_chunks: int = 64,
        order: str = "z",
        compression: str = "zlib",
    ) -> None:
        if max_chunks <= 0:
            raise ValueError("max_chunks must be positive")
        self.generator = generator
        self.max_chunks = max_chunks
        self.order = order
        self.compression = compression
        self.stats = ChunkStats()
        self._cache: OrderedDict[ChunkCoord, dict] = OrderedDict()
        self._deltas: dict[ChunkCoord, dict] = {}

    def _trim(self) -> None:
        while len(self._cache) > self.max_chunks:
            self._cache.popitem(last=False)
            self.stats.evictions += 1

    def get(self, coord: ChunkCoord) -> CubeGrid:
        payload = self._cache.get(coord)
        if payload is not None:
            self._cache.move_to_end(coord)
            self.stats.hits += 1
            return decode(payload)
        payload = self._deltas.get(coord)
        if payload is not None:
            self.stats.delta_hits += 1
            self._cache[coord] = payload
            self._trim()
            return decode(payload)
        payload = encode(
            self.generator(coord),
            order=self.order,
            compression=self.compression,
        )
        self._cache[coord] = payload
        self.stats.misses += 1
        self.stats.generated += 1
        self._trim()
        return decode(payload)

    def set(self, coord: ChunkCoord, grid: CubeGrid) -> None:
        payload = encode(
            grid, order=self.order, compression=self.compression
        )
        self._deltas[coord] = payload
        self._cache[coord] = payload
        self._cache.move_to_end(coord)
        self._trim()

    @property
    def dirty_chunks(self) -> int:
        return len(self._deltas)

    def save_deltas(self, path: str | Path) -> int:
        path = Path(path)
        chunks = [
            {"coord": coord.to_dict(), "payload": payload}
            for coord, payload in sorted(
                self._deltas.items(),
                key=lambda item: (
                    item[0].x,
                    item[0].y,
                    item[0].z,
                ),
            )
        ]
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {"version": 1, "chunks": chunks},
                separators=(",", ":"),
                ensure_ascii=False,
            )
            + "\n",
            encoding="utf-8",
        )
        return len(chunks)

    def load_deltas(self, path: str | Path) -> int:
        path = Path(path)
        if not path.is_file():
            return 0
        data = json.loads(path.read_text(encoding="utf-8"))
        if (
            not isinstance(data, dict)
            or data.get("version") != 1
            or not isinstance(data.get("chunks"), list)
        ):
            raise ValueError("invalid chunk delta file")
        loaded = 0
        for entry in data["chunks"]:
            if not isinstance(entry, dict):
                raise ValueError("invalid chunk delta entry")
            coord = entry.get("coord")
            if (
                not isinstance(coord, list)
                or len(coord) != 3
                or any(
                    isinstance(value, bool)
                    or not isinstance(value, int)
                    for value in coord
                )
            ):
                raise ValueError("invalid chunk delta coordinate")
            payload = entry.get("payload")
            if not isinstance(payload, dict):
                raise ValueError("invalid chunk delta payload")
            decode(payload)
            self._deltas[ChunkCoord(*coord)] = payload
            loaded += 1
        return loaded

    def prefetch(self, coords: Iterable[ChunkCoord]) -> None:
        for coord in coords:
            self.get(coord)

    def evict_around(self, center: ChunkCoord, radius: int) -> int:
        if radius < 0:
            raise ValueError("radius must be >= 0")
        removed = 0
        for coord in list(self._cache):
            if (
                max(
                    abs(coord.x - center.x),
                    abs(coord.y - center.y),
                    abs(coord.z - center.z),
                )
                > radius
            ):
                del self._cache[coord]
                removed += 1
        self.stats.evictions += removed
        return removed

    def stream_around(self, center: ChunkCoord, radius: int) -> None:
        if radius < 0:
            raise ValueError("radius must be >= 0")
        for dz in range(-radius, radius + 1):
            for dy in range(-radius, radius + 1):
                for dx in range(-radius, radius + 1):
                    self.get(
                        ChunkCoord(
                            center.x + dx, center.y + dy, center.z + dz
                        )
                    )
        self.evict_around(center, radius)

    def contains(self, coord: ChunkCoord) -> bool:
        return coord in self._cache

    def payload_size(self, coord: ChunkCoord) -> int:
        payload = self._cache.get(coord)
        if payload is None:
            return 0
        return len(
            json.dumps(payload, separators=(",", ":")).encode("utf-8")
        )

    def clear(self) -> None:
        self._cache.clear()

    def __len__(self) -> int:
        return len(self._cache)


def _mix(seed: int, *parts: int) -> int:
    value = (seed ^ 0x9E3779B97F4A7C15) & MASK64
    for part in parts:
        value ^= part & MASK64
        value = (value * 0xBF58476D1CE4E5B9) & MASK64
        value ^= value >> 27
        value = (value * 0x94D049BB133111EB) & MASK64
        value ^= value >> 31
    return value


def flat_world_generator(
    seed: int,
    palette: Sequence[object],
    size: tuple[int, int, int] = (8, 8, 8),
) -> Callable[[ChunkCoord], CubeGrid]:
    if not palette:
        raise ValueError("palette must not be empty")
    nx, ny, nz = size

    def generate(coord: ChunkCoord) -> CubeGrid:
        cubes = []
        for z in range(nz):
            for y in range(ny):
                for x in range(nx):
                    value = _mix(
                        seed,
                        coord.x * nx + x,
                        coord.y * ny + y,
                        coord.z * nz + z,
                    )
                    cubes.append(palette[value % len(palette)])
        return CubeGrid(size, tuple(cubes))

    return generate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chunks.py",
        description="Demo do cache LRU de chunks comprimidos",
    )
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--max-chunks", type=int, default=4)
    parser.add_argument("--visits", type=int, default=8)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cache = ChunkCache(
        flat_world_generator(args.seed, ("stone", "grass", "water")),
        max_chunks=args.max_chunks,
    )
    for index in range(args.visits):
        cache.get(ChunkCoord(index // 2, 0, 0))
    print(json.dumps(cache.stats.to_dict(), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
