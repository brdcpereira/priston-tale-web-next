import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.ground import (  # noqa: E402
    GROUND_POSITION_STEP,
    GroundItems,
)


def make_item(code=0x04020100, head=1, checksum=2):
    import struct

    item = bytearray(532)
    struct.pack_into("<I", item, 4, head)
    struct.pack_into("<I", item, 16, checksum)
    struct.pack_into("<I", item, 24, code)
    return bytes(item)


class GroundItemsTests(unittest.TestCase):
    def setUp(self):
        self.ground = GroundItems()

    def test_add_find_remove(self):
        item = self.ground.add(
            make_item(), 0x04020100, "Sword", 10, 20, 30
        )
        self.assertEqual(len(self.ground), 1)
        self.assertEqual(item.serial, 1)
        self.assertEqual(item.owner, "")
        found = self.ground.find(10, 20, 30)
        assert found is not None
        self.assertEqual(found.serial, item.serial)
        self.assertIsNone(self.ground.find(10, 20, 31))
        self.assertEqual(self.ground.remove(item.serial), item)
        self.assertIsNone(self.ground.remove(item.serial))
        self.assertEqual(len(self.ground), 0)

    def test_duplicate_position_is_shifted(self):
        first = self.ground.add(make_item(), 1, "A", 5, 0, 5)
        second = self.ground.add(make_item(), 1, "B", 5, 0, 5)
        self.assertEqual(second.x, first.x + GROUND_POSITION_STEP)
        self.assertEqual(
            self.ground.find(5, 0, 5).serial,  # type: ignore[union-attr]
            first.serial,
        )

    def test_snapshot_orders_by_distance_and_limits(self):
        self.ground.add(make_item(), 1, "far", 400, 0, 0)
        self.ground.add(make_item(), 1, "near", 10, 0, 0)
        self.ground.add(make_item(), 1, "mid", 100, 0, 0)
        names = [
            item.name
            for item in self.ground.snapshot((0, 0, 0), 500)
        ]
        self.assertEqual(names, ["near", "mid", "far"])
        self.assertEqual(
            [item.name for item in self.ground.snapshot((0, 0, 0), 500, limit=2)],
            ["near", "mid"],
        )
        self.assertEqual(
            [item.name for item in self.ground.snapshot((0, 0, 0), 50)],
            ["near"],
        )

    def test_max_items_evicts_oldest(self):
        ground = GroundItems(max_items=2)
        first = ground.add(make_item(), 1, "A", 0, 0, 0)
        second = ground.add(make_item(), 1, "B", 1, 0, 0)
        third = ground.add(make_item(), 1, "C", 2, 0, 0)
        self.assertEqual(len(ground), 2)
        self.assertIsNone(ground.find(0, 0, 0))
        self.assertIsNotNone(ground.find(1, 0, 0))
        self.assertIsNotNone(ground.find(2, 0, 0))
        self.assertEqual(
            {first.serial, second.serial, third.serial},
            {1, 2, 3},
        )

    def test_validation(self):
        with self.assertRaises(ValueError):
            GroundItems(max_items=0)
        with self.assertRaises(ValueError):
            self.ground.add(b"\x00" * 531, 1, "A", 0, 0, 0)
        with self.assertRaises(ValueError):
            self.ground.snapshot((0, 0, 0), -1)
        with self.assertRaises(ValueError):
            self.ground.snapshot((0, 0, 0), 10, limit=-1)


if __name__ == "__main__":
    unittest.main()
