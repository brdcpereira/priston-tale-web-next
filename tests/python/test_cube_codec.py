from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.cube_codec import (  # noqa: E402
    CubeGrid,
    decode,
    encode,
    main,
    stats,
    z_order,
)


def make_grid(size, cube):
    nx, ny, nz = size
    return CubeGrid(size, tuple(cube for _ in range(nx * ny * nz)))


class ZOrderTests(unittest.TestCase):
    def test_covers_every_cell_once(self):
        for size in ((2, 2, 2), (3, 2, 2), (5, 3, 2)):
            cells = list(z_order(size))
            self.assertEqual(len(cells), size[0] * size[1] * size[2])
            self.assertEqual(len(set(cells)), len(cells))
            self.assertEqual(
                set(cells),
                {
                    (x, y, z)
                    for x in range(size[0])
                    for y in range(size[1])
                    for z in range(size[2])
                },
            )

    def test_starts_at_origin(self):
        self.assertEqual(next(z_order((4, 4, 4))), (0, 0, 0))


class EncodeDecodeTests(unittest.TestCase):
    def test_roundtrip_with_repeated_cubes(self):
        cubes = tuple(
            ("stone", {"kind": "grass", "level": index % 3})[
                index % 2
            ]
            for index in range(4 * 3 * 2)
        )
        grid = CubeGrid((4, 3, 2), cubes)
        for order in ("z", "linear"):
            for compression in ("zlib", "lzma", "none"):
                payload = encode(
                    grid, order=order, compression=compression
                )
                self.assertEqual(
                    decode(payload), grid, (order, compression)
                )

    def test_dictionary_deduplicates(self):
        grid = make_grid((4, 4, 4), "stone")
        payload = encode(grid)
        self.assertEqual(payload["dictionary"], ["stone"])

    def test_repetition_becomes_one_run(self):
        grid = make_grid((100, 10, 10), "stone")
        payload = encode(grid)
        result = stats(payload)
        self.assertEqual(result["cells"], 10000)
        self.assertEqual(result["unique_cubes"], 1)
        self.assertEqual(result["runs"], 1)
        self.assertLess(result["payload_bytes"], 300)
        self.assertGreater(result["cells_per_byte"], 30)

    def test_size_mismatch_is_rejected(self):
        with self.assertRaises(ValueError):
            CubeGrid((2, 2, 2), ("a", "b"))

    def test_decode_rejects_bad_payloads(self):
        good = encode(make_grid((2, 1, 1), "a"))
        for payload in (
            {**good, "version": 99},
            {**good, "runs": "not-base64!"},
            {**good, "dictionary": []},
        ):
            with self.assertRaises(ValueError):
                decode(payload)
        short = dict(good)
        short["compression"] = "none"
        short["runs"] = [[0, 1]]
        with self.assertRaises(ValueError):
            decode(short)
        too_long = dict(good)
        too_long["compression"] = "none"
        too_long["runs"] = [[0, 3]]
        with self.assertRaises(ValueError):
            decode(too_long)


class CliTests(unittest.TestCase):
    def test_encode_decode_and_stats(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "grid.json"
            source.write_text(
                json.dumps(
                    {
                        "size": [2, 2, 2],
                        "cubes": ["a", "a", "b", "b", "a", "a", "b", "b"],
                    }
                ),
                encoding="utf-8",
            )
            packed = root / "grid.cube.json"
            unpacked = root / "grid.out.json"
            self.assertEqual(
                main(
                    [
                        "encode",
                        str(source),
                        str(packed),
                        "--order",
                        "z",
                        "--compression",
                        "zlib",
                    ]
                ),
                0,
            )
            self.assertEqual(
                main(["decode", str(packed), str(unpacked)]), 0
            )
            self.assertEqual(
                json.loads(unpacked.read_text(encoding="utf-8")),
                json.loads(source.read_text(encoding="utf-8")),
            )
            self.assertEqual(main(["stats", str(packed)]), 0)


if __name__ == "__main__":
    unittest.main()
