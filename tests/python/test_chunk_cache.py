from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.chunks import (  # noqa: E402
    ChunkCache,
    ChunkCoord,
    CubeGrid,
    flat_world_generator,
)


class FlatWorldGeneratorTests(unittest.TestCase):
    def test_is_deterministic(self):
        first = flat_world_generator(42, ("a", "b"), size=(4, 4, 4))
        second = flat_world_generator(42, ("a", "b"), size=(4, 4, 4))
        other = flat_world_generator(43, ("a", "b"), size=(4, 4, 4))
        coord = ChunkCoord(-1, 2, 3)
        self.assertEqual(first(coord), second(coord))
        self.assertNotEqual(first(coord), other(coord))
        self.assertEqual(first(coord).size, (4, 4, 4))

    def test_rejects_empty_palette(self):
        with self.assertRaises(ValueError):
            flat_world_generator(1, ())


class ChunkCacheTests(unittest.TestCase):
    def test_hits_and_misses(self):
        calls = []
        base = flat_world_generator(7, ("a", "b", "c"))
        cache = ChunkCache(self._counted(base, calls), max_chunks=2)
        coord = ChunkCoord(0, 0, 0)
        first = cache.get(coord)
        second = cache.get(coord)
        self.assertEqual(first, second)
        self.assertEqual(len(calls), 1)
        self.assertEqual(cache.stats.hits, 1)
        self.assertEqual(cache.stats.misses, 1)
        self.assertEqual(cache.stats.generated, 1)
        self.assertEqual(len(cache), 1)
        self.assertTrue(cache.contains(coord))
        self.assertGreater(cache.payload_size(coord), 0)

    @staticmethod
    def _counted(generator, calls):
        def generate(coord):
            calls.append(coord)
            return generator(coord)

        return generate

    def test_lru_eviction(self):
        cache = ChunkCache(
            flat_world_generator(1, ("a",)), max_chunks=2
        )
        first = ChunkCoord(0, 0, 0)
        second = ChunkCoord(1, 0, 0)
        third = ChunkCoord(2, 0, 0)
        cache.get(first)
        cache.get(second)
        cache.get(first)
        cache.get(third)
        self.assertTrue(cache.contains(first))
        self.assertFalse(cache.contains(second))
        self.assertTrue(cache.contains(third))
        self.assertEqual(cache.stats.evictions, 1)

    def test_prefetch_and_clear(self):
        cache = ChunkCache(flat_world_generator(1, ("a",)))
        cache.prefetch(
            [ChunkCoord(0, 0, 0), ChunkCoord(1, 0, 0)]
        )
        self.assertEqual(len(cache), 2)
        cache.clear()
        self.assertEqual(len(cache), 0)

    def test_stream_around_bounds_the_working_set(self):
        cache = ChunkCache(
            flat_world_generator(1, ("a",)), max_chunks=64
        )
        cache.stream_around(ChunkCoord(0, 0, 0), 1)
        self.assertEqual(len(cache), 27)
        self.assertTrue(cache.contains(ChunkCoord(0, 0, 0)))
        cache.stream_around(ChunkCoord(3, 0, 0), 1)
        self.assertEqual(len(cache), 27)
        self.assertFalse(cache.contains(ChunkCoord(0, 0, 0)))
        self.assertTrue(cache.contains(ChunkCoord(3, 0, 0)))
        self.assertEqual(cache.stats.evictions, 27)

    def test_stream_around_respects_cache_budget(self):
        cache = ChunkCache(
            flat_world_generator(1, ("a",)), max_chunks=8
        )
        cache.stream_around(ChunkCoord(0, 0, 0), 1)
        self.assertEqual(len(cache), 8)

    def test_radius_validation(self):
        cache = ChunkCache(flat_world_generator(1, ("a",)))
        with self.assertRaises(ValueError):
            cache.stream_around(ChunkCoord(0, 0, 0), -1)
        with self.assertRaises(ValueError):
            cache.evict_around(ChunkCoord(0, 0, 0), -1)

    def test_deltas_survive_eviction_and_disk(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deltas.json"
            cache = ChunkCache(
                flat_world_generator(1, ("a",)), max_chunks=1
            )
            coord = ChunkCoord(5, 0, 0)
            modified = CubeGrid((1, 1, 1), ("custom",))
            cache.set(coord, modified)
            self.assertEqual(cache.dirty_chunks, 1)
            cache.get(ChunkCoord(9, 0, 0))
            self.assertFalse(cache.contains(coord))
            self.assertEqual(cache.get(coord), modified)
            self.assertEqual(cache.stats.delta_hits, 1)
            self.assertEqual(cache.save_deltas(path), 1)
            other = ChunkCache(
                flat_world_generator(1, ("a",)), max_chunks=1
            )
            self.assertEqual(other.load_deltas(path), 1)
            self.assertEqual(other.get(coord), modified)

    def test_load_deltas_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "deltas.json"
            cache = ChunkCache(flat_world_generator(1, ("a",)))
            self.assertEqual(cache.load_deltas(path), 0)
            for data in (
                {"version": 2, "chunks": []},
                {"version": 1, "chunks": [{"coord": [1, 2], "payload": {}}]},
                {"version": 1, "chunks": [{"coord": [1, 2, 3], "payload": {}}]},
            ):
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    cache.load_deltas(path)

    def test_max_chunks_validation(self):
        with self.assertRaises(ValueError):
            ChunkCache(flat_world_generator(1, ("a",)), max_chunks=0)


if __name__ == "__main__":
    unittest.main()
