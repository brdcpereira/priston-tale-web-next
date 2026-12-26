from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.currency import (  # noqa: E402
    CURRENCY_UNIT,
    CurrencyWallet,
)


class CurrencyWalletTests(unittest.TestCase):
    def test_add_cascades_to_next_currency(self):
        wallet = CurrencyWallet()
        wallet.add(CURRENCY_UNIT - 1)
        self.assertEqual(wallet.counts[0], CURRENCY_UNIT - 1)
        exchanges = wallet.add(1)
        self.assertEqual(wallet.counts[:2], [0, 1])
        self.assertEqual(exchanges, (("gold", "platinum", 1),))
        self.assertEqual(wallet.total(), CURRENCY_UNIT)
        self.assertEqual(wallet.display(), "1 platinum")

    def test_spend_breaks_higher_currency(self):
        wallet = CurrencyWallet()
        wallet.add(CURRENCY_UNIT)
        self.assertTrue(wallet.spend(10))
        self.assertEqual(wallet.total(), CURRENCY_UNIT - 10)
        self.assertFalse(CurrencyWallet().spend(1))

    def test_spend_across_multiple_tiers(self):
        wallet = CurrencyWallet()
        wallet.add(2 * CURRENCY_UNIT + 5)
        self.assertEqual(wallet.counts[:2], [5, 2])
        self.assertTrue(wallet.spend(CURRENCY_UNIT + 7))
        self.assertEqual(wallet.total(), CURRENCY_UNIT - 2)
        self.assertLess(wallet.counts[0], CURRENCY_UNIT)

    def test_failed_spend_does_not_change_wallet(self):
        wallet = CurrencyWallet()
        wallet.add(5)
        before = wallet.to_dict()
        self.assertFalse(wallet.spend(CURRENCY_UNIT))
        self.assertEqual(wallet.to_dict(), before)

    def test_roundtrip_and_validation(self):
        wallet = CurrencyWallet()
        wallet.add(CURRENCY_UNIT + 3)
        self.assertEqual(CurrencyWallet.from_dict(wallet.to_dict()), wallet)
        for data in (
            [],
            {"names": [], "counts": []},
            {"names": ["a"], "counts": [1, 2]},
            {"names": ["a", "b"], "counts": [-1, 0]},
            {"names": ["a", "a"], "counts": [0, 0]},
            {"names": ["a", "b"], "counts": [0, 0], "unit": 1},
        ):
            with self.assertRaises(ValueError):
                CurrencyWallet.from_dict(data)

    def test_reset(self):
        wallet = CurrencyWallet()
        wallet.add(CURRENCY_UNIT * 3)
        wallet.reset()
        self.assertEqual(wallet.total(), 0)


if __name__ == "__main__":
    unittest.main()
