from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.drops import (  # noqa: E402
    CHANCE_MAX,
    SERIAL_MASK,
    AnticheatConfig,
    DropEntry,
    DropGroup,
    DropLedger,
    DropRecord,
    load_anticheat_config,
    parse_drop_entries,
    parse_drop_groups,
)


class FakeRandom:
    def __init__(self, roll=0, count=1):
        self.roll = roll
        self.count = count
        self.calls = []

    def randrange(self, stop):
        self.calls.append(("randrange", stop))
        return self.roll

    def randint(self, low, high):
        self.calls.append(("randint", low, high))
        return self.count

    def choice(self, values):
        values = tuple(values)
        self.calls.append(("choice", values))
        return values[self.roll % len(values)]


def make_record(**overrides):
    values = {
        "serial": 0x40000001,
        "audit_id": "abc",
        "account": "player",
        "character": "Hero",
        "level": 1,
        "item_code": 0x04020100,
        "item_name": "Mini Life Potion",
        "item_head": 0x40000001,
        "count": 1,
        "mob_name": "Wild Buma",
        "mob_serial": 9,
        "spot": (1, 2, 3),
        "area": 0,
        "timestamp": 1000,
        "value": 25,
        "delivered": True,
    }
    values.update(overrides)
    return DropRecord(**values)


class DropEntryTests(unittest.TestCase):
    def test_validation(self):
        self.assertEqual(
            DropEntry(1).to_dict(),
            {"code": 1, "chance": 100, "min_count": 1, "max_count": 1},
        )
        for kwargs in (
            {"code": 0},
            {"code": 1, "chance": -1},
            {"code": 1, "chance": 101},
            {"code": 1, "min_count": 0},
            {"code": 1, "min_count": 2, "max_count": 1},
        ):
            with self.assertRaises(ValueError):
                DropEntry(**kwargs)

    def test_roll(self):
        self.assertEqual(DropEntry(1, chance=0).roll(FakeRandom()), 0)
        rng = FakeRandom(roll=49, count=3)
        self.assertEqual(
            DropEntry(1, chance=50, min_count=1, max_count=3).roll(rng), 3
        )
        self.assertEqual(rng.calls, [("randrange", 100), ("randint", 1, 3)])
        self.assertEqual(
            DropEntry(1, chance=50).roll(FakeRandom(roll=50)), 0
        )

    def test_parse_drop_entries(self):
        self.assertEqual(parse_drop_entries(None), ())
        self.assertEqual(
            parse_drop_entries([{"code": 7, "chance": 10}]),
            (DropEntry(7, chance=10),),
        )
        for data in ("nope", [{}], [{"code": "7"}]):
            with self.assertRaises(ValueError):
                parse_drop_entries(data)

    def test_from_dict_roundtrip(self):
        entry = DropEntry(5, chance=25, min_count=2, max_count=4)
        self.assertEqual(DropEntry.from_dict(entry.to_dict()), entry)


class AnticheatConfigTests(unittest.TestCase):
    def test_defaults_and_validation(self):
        config = AnticheatConfig.from_dict({})
        self.assertEqual(config.window_seconds, 3600)
        self.assertEqual(AnticheatConfig.from_dict(config.to_dict()), config)
        for data in (
            [],
            {"window_seconds": 0},
            {"max_drops_per_window": -1},
            {"min_interval_seconds": "x"},
        ):
            with self.assertRaises(ValueError):
                AnticheatConfig.from_dict(data)

    def test_load_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anticheat.json"
            path.write_text(
                json.dumps({"max_drops_per_window": 3}),
                encoding="utf-8",
            )
            config = load_anticheat_config(path)
            self.assertEqual(config.max_drops_per_window, 3)


class DropGroupTests(unittest.TestCase):
    def test_item_group_rolls_one_item(self):
        group = DropGroup(
            chance=CHANCE_MAX, items=(0x04020100, 0x04010100)
        )
        drop = group.roll(FakeRandom(roll=1))
        self.assertIsNotNone(drop)
        assert drop is not None
        self.assertEqual(drop.code, 0x04010100)
        self.assertEqual(drop.money, 0)

    def test_money_group_rolls_range(self):
        group = DropGroup(chance=CHANCE_MAX, money_min=10, money_max=20)
        drop = group.roll(FakeRandom(count=15))
        self.assertIsNotNone(drop)
        assert drop is not None
        self.assertEqual(drop.money, 15)
        self.assertEqual(drop.code, 0)

    def test_chance_miss_and_zero(self):
        group = DropGroup(chance=5000, items=(1,))
        self.assertIsNone(group.roll(FakeRandom(roll=5000)))
        self.assertIsNotNone(group.roll(FakeRandom(roll=4999)))
        self.assertIsNone(
            DropGroup(chance=0, items=(1,)).roll(FakeRandom())
        )

    def test_validation(self):
        with self.assertRaises(ValueError):
            DropGroup(chance=-1, items=(1,))
        with self.assertRaises(ValueError):
            DropGroup(chance=CHANCE_MAX + 1, items=(1,))
        with self.assertRaises(ValueError):
            DropGroup(items=(0,))
        with self.assertRaises(ValueError):
            DropGroup(items=(1,), money_max=5)
        with self.assertRaises(ValueError):
            DropGroup(money_min=5, money_max=1)
        with self.assertRaises(ValueError):
            DropGroup()

    def test_json_roundtrip_and_parse(self):
        group = DropGroup(chance=3500, money_min=340, money_max=600)
        self.assertEqual(DropGroup.from_dict(group.to_dict()), group)
        self.assertEqual(
            parse_drop_groups([group.to_dict()]), (group,)
        )
        self.assertEqual(parse_drop_groups(None), ())
        with self.assertRaises(ValueError):
            parse_drop_groups("nope")
        with self.assertRaises(ValueError):
            DropGroup.from_dict({"chance": 1, "items": ["x"]})


class DropRecordTests(unittest.TestCase):
    def test_roundtrip(self):
        record = make_record(warnings=("aviso",))
        self.assertEqual(DropRecord.from_dict(record.to_dict()), record)

    def test_invalid_spot(self):
        data = make_record().to_dict()
        data["spot"] = [1, 2]
        with self.assertRaises(ValueError):
            DropRecord.from_dict(data)


class DropLedgerTests(unittest.TestCase):
    def test_serial_is_masked_and_unique(self):
        ledger = DropLedger()
        serials = {ledger.new_serial() for _ in range(100)}
        self.assertEqual(len(serials), 100)
        for serial in serials:
            self.assertEqual(serial & SERIAL_MASK, SERIAL_MASK)
            self.assertTrue(ledger.known_serial(serial))

    def test_record_persists_and_reloads_recent_entries(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "drops.jsonl"
            ledger = DropLedger(path, clock=lambda: 1000)
            record = ledger.record(make_record(timestamp=1000))
            self.assertEqual(record.warnings, ())
            ledger.record(make_record(serial=0x40000002, timestamp=1001))
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            self.assertEqual(json.loads(lines[0])["serial"], 0x40000001)
            reloaded = DropLedger(path, clock=lambda: 1001)
            self.assertEqual(
                len(
                    reloaded.record(
                        make_record(serial=0x40000003, timestamp=1002)
                    ).warnings
                ),
                0,
            )
            self.assertEqual(len(reloaded.entries()), 3)
            self.assertTrue(reloaded.known_serial(0x40000001))

    def test_old_entries_are_pruned(self):
        ledger = DropLedger(
            config=AnticheatConfig(
                window_seconds=10,
                max_drops_per_window=1,
                per_level_bonus=0,
            )
        )
        ledger.record(make_record(timestamp=1000))
        record = ledger.record(make_record(timestamp=1011, serial=2))
        self.assertEqual(record.warnings, ())

    def test_window_cap_scales_with_level(self):
        config = AnticheatConfig(
            max_drops_per_window=1,
            per_level_bonus=0,
            min_interval_seconds=0,
            max_value_per_level=1_000_000,
        )
        ledger = DropLedger(config=config)
        self.assertEqual(ledger.record(make_record()).warnings, ())
        self.assertTrue(
            any(
                "cap" in warning
                for warning in ledger.record(
                    make_record(serial=2)
                ).warnings
            )
        )
        evolved = DropLedger(
            config=AnticheatConfig(
                max_drops_per_window=1,
                per_level_bonus=2,
                min_interval_seconds=0,
                max_value_per_level=1_000_000,
            )
        )
        self.assertEqual(
            evolved.record(make_record(level=10)).warnings, ()
        )
        self.assertEqual(
            evolved.record(make_record(level=10, serial=2)).warnings, ()
        )

    def test_value_item_mob_interval_and_level_warnings(self):
        config = AnticheatConfig(
            max_drops_per_window=100,
            max_value_per_window=30,
            max_same_item_per_window=1,
            max_same_mob_per_window=1,
            min_interval_seconds=5,
            max_value_per_level=10,
        )
        ledger = DropLedger(config=config)
        ledger.record(make_record(timestamp=100, value=25))
        warnings = ledger.record(
            make_record(timestamp=101, serial=2, value=25)
        ).warnings
        joined = " | ".join(warnings)
        self.assertIn("valor dos drops", joined)
        self.assertIn("mesmo item", joined)
        self.assertIn("mesmo monstro", joined)
        self.assertIn("intervalo", joined)
        self.assertIn("valor alto para o nível", joined)

    def test_source_limits_and_missing_serial(self):
        config = AnticheatConfig(
            per_level_bonus=0,
            max_shop_purchases_per_window=1,
            max_trade_items_per_window=1,
            max_trade_value_per_window=10,
            min_interval_seconds=0,
            max_value_per_level=1_000_000,
        )
        ledger = DropLedger(config=config)
        missing = ledger.record(make_record(item_head=0))
        self.assertIn("item sem serial", missing.warnings)
        money = ledger.record(
            make_record(
                serial=2, item_code=0x05010000, item_head=0
            )
        )
        self.assertNotIn("item sem serial", money.warnings)
        ledger.record(make_record(source="shop", serial=3))
        shop = ledger.record(make_record(source="shop", serial=4))
        self.assertTrue(
            any("compras na janela" in warning for warning in shop.warnings)
        )
        ledger.record(make_record(source="trade", serial=5))
        trade = ledger.record(make_record(source="trade", serial=6))
        self.assertTrue(
            any("itens trocados" in warning for warning in trade.warnings)
        )
        self.assertTrue(
            any("valor trocado" in warning for warning in trade.warnings)
        )

    def test_corrupted_audit_lines_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "drops.jsonl"
            path.write_text(
                "not json\n"
                + json.dumps(make_record(timestamp=9000).to_dict())
                + "\n",
                encoding="utf-8",
            )
            ledger = DropLedger(path, clock=lambda: 9000)
            self.assertEqual(
                ledger.record(
                    make_record(serial=0x40000009, timestamp=9001)
                ).warnings, ()
            )
            self.assertTrue(ledger.known_serial(0x40000001))

    def test_append_failure_only_logs(self):
        ledger = DropLedger(Path("/proc/no-such-dir/drops.jsonl"))
        record = ledger.record(make_record())
        self.assertEqual(record.serial, 0x40000001)
        self.assertEqual(ledger.entries(), (record,))


if __name__ == "__main__":
    unittest.main()
