from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.shop import ShopEntry, ShopLedger


class ShopLedgerTests(unittest.TestCase):
    def test_potions_stack_and_equipment_uses_slots(self):
        ledger = ShopLedger(max_slots=2)
        potion = 0x04030100
        weapon = 0x01010100
        first = ledger.add(potion, 3, 100)
        self.assertIsNotNone(first)
        assert first is not None
        self.assertEqual(first.total, 300)
        self.assertEqual(ledger.slots, 1)
        self.assertEqual(ledger.count(potion), 3)
        second = ledger.add(potion, 2, 100)
        self.assertIsNotNone(second)
        assert second is not None
        self.assertEqual(second.total, 200)
        self.assertEqual(ledger.slots, 1)
        self.assertEqual(ledger.count(potion), 5)
        self.assertIsNotNone(ledger.add(weapon, 1, 500))
        self.assertEqual(ledger.slots, 2)
        self.assertIsNone(ledger.add(0x01020100, 1, 500))
        self.assertEqual(ledger.total_items, 6)
        self.assertEqual(ledger.potion_total, 5)
        ledger.reset()
        self.assertEqual((ledger.slots, ledger.total_items), (0, 0))
        self.assertEqual(ledger.potion_total, 0)

    def test_rejects_invalid_counts(self):
        ledger = ShopLedger()
        self.assertFalse(ledger.can_add(0x04030100, 0))
        self.assertFalse(ledger.can_add(0x04030100, -1))
        self.assertFalse(ledger.can_add(0x01010100, 2))
        self.assertIsNone(ledger.add(0x01010100, 2, 500))
        self.assertEqual(ledger.entries, [])

    def test_remove_decrements_and_deletes(self):
        ledger = ShopLedger()
        potion = 0x04030100
        weapon = 0x01010100
        ledger.add(potion, 3, 100)
        ledger.add(weapon, 1, 500)
        self.assertTrue(ledger.remove(potion))
        self.assertEqual(ledger.count(potion), 2)
        self.assertTrue(ledger.remove(potion))
        self.assertTrue(ledger.remove(potion))
        self.assertFalse(ledger.remove(potion))
        self.assertTrue(ledger.remove(weapon))
        self.assertEqual(ledger.slots, 0)

    def test_remove_count_removes_across_entries(self):
        ledger = ShopLedger()
        self.assertIsNotNone(ledger.add(0x04020100, 5, 10))
        self.assertIsNotNone(ledger.add(0x01010100, 1, 60))
        self.assertIsNotNone(ledger.add(0x04020100, 2, 10))
        self.assertEqual(ledger.remove_count(0x04020100, 0), 0)
        self.assertEqual(ledger.remove_count(0x04020100, 3), 3)
        self.assertEqual(ledger.count(0x04020100), 4)
        self.assertEqual(ledger.remove_count(0x04020100 + (1 << 32), 99), 4)
        self.assertEqual(ledger.count(0x04020100), 0)
        self.assertEqual(ledger.count(0x01010100), 1)
        self.assertEqual(ledger.slots, 1)

    def test_remove_matching_head_and_checksum(self):
        ledger = ShopLedger()
        self.assertIsNotNone(
            ledger.add(0x01010100, 1, 60, head=1234, checksum=5678)
        )
        self.assertFalse(ledger.remove_matching(0x01010100, 9999, 5678))
        self.assertFalse(ledger.remove_matching(0x01010100, 1234, 9999))
        self.assertTrue(ledger.remove_matching(0x01010100, 1234, 5678))
        self.assertEqual(ledger.slots, 0)
        self.assertIsNotNone(ledger.add(0x01010100, 1, 60))
        self.assertTrue(ledger.remove_matching(0x01010100, 1, 2))

    def test_equipment_copies_take_separate_slots(self):
        ledger = ShopLedger(max_slots=3)
        weapon = 0x01010100
        self.assertIsNotNone(ledger.add(weapon, 1, 500))
        self.assertIsNotNone(ledger.add(weapon, 1, 500))
        self.assertEqual(
            ledger.entries, [ShopEntry(weapon, 1), ShopEntry(weapon, 1)]
        )
        self.assertEqual(ledger.count(weapon), 2)


if __name__ == "__main__":
    unittest.main()
