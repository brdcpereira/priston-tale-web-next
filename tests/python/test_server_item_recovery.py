from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.item_recovery import (  # noqa: E402
    SERIAL_MASK,
    ItemRecoveryLog,
    ItemSnapshot,
    RecoveryConfig,
    RecoveryRecord,
    load_recovery_config,
)


def make_record(**overrides):
    values = {
        "serial": 0x30000001,
        "audit_id": "abc",
        "source": "thrown",
        "item": ItemSnapshot(
            code=0x01010100,
            head=7,
            checksum=8,
            count=2,
            name="Stone Axe",
            price=60,
            weight=5,
            info="YWJj",
        ),
        "account": "player",
        "character": "Hero",
        "timestamp": 1000,
        "spot": (1, 2, 3),
        "area": 0,
        "reason": "teste",
    }
    values.update(overrides)
    return RecoveryRecord(**values)


class ItemSnapshotTests(unittest.TestCase):
    def test_roundtrip(self):
        item = ItemSnapshot(
            code=1, head=2, checksum=3, count=4, name="X", info="YWJj"
        )
        self.assertEqual(ItemSnapshot.from_dict(item.to_dict()), item)

    def test_invalid_count(self):
        with self.assertRaises(ValueError):
            ItemSnapshot.from_dict({"code": 1, "count": 0})


class RecoveryConfigTests(unittest.TestCase):
    def test_validation_and_load(self):
        config = RecoveryConfig.from_dict({})
        self.assertEqual(RecoveryConfig.from_dict(config.to_dict()), config)
        with self.assertRaises(ValueError):
            RecoveryConfig.from_dict({"window_seconds": 0})
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recovery.json"
            path.write_text(
                json.dumps({"max_items_per_window": 3}), encoding="utf-8"
            )
            self.assertEqual(
                load_recovery_config(path).max_items_per_window, 3
            )


class RecoveryRecordTests(unittest.TestCase):
    def test_roundtrip_and_identity(self):
        record = make_record(warnings=("aviso",))
        self.assertEqual(RecoveryRecord.from_dict(record.to_dict()), record)
        self.assertEqual(record.identity(), ("thrown", 0x01010100, 7, 8))

    def test_invalid_spot(self):
        data = make_record().to_dict()
        data["spot"] = [1, 2]
        with self.assertRaises(ValueError):
            RecoveryRecord.from_dict(data)


class ItemRecoveryLogTests(unittest.TestCase):
    def test_serial_is_masked_and_unique(self):
        log = ItemRecoveryLog()
        serials = {log.new_serial() for _ in range(50)}
        self.assertEqual(len(serials), 50)
        for serial in serials:
            self.assertEqual(serial & SERIAL_MASK, SERIAL_MASK)

    def test_record_persists_deduplicates_and_reloads(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recovery.jsonl"
            log = ItemRecoveryLog(path, clock=lambda: 1000)
            first = log.record(make_record(timestamp=1000))
            self.assertIsNotNone(first)
            self.assertIsNone(log.record(make_record(timestamp=1000)))
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["source"], "thrown")
            reloaded = ItemRecoveryLog(path, clock=lambda: 1000)
            self.assertTrue(
                reloaded.known(("thrown", 0x01010100, 7, 8))
            )
            self.assertIsNone(reloaded.record(make_record(timestamp=1000)))
            self.assertEqual(len(reloaded.entries()), 1)

    def test_missing_serial_warning(self):
        log = ItemRecoveryLog()
        record = log.record(
            make_record(item=ItemSnapshot(code=1, head=0))
        )
        assert record is not None
        self.assertIn("item sem serial", record.warnings)

    def test_same_item_limit_warning(self):
        log = ItemRecoveryLog(
            config=RecoveryConfig(max_same_item_per_window=1)
        )
        first = log.record(make_record())
        assert first is not None
        self.assertEqual(first.warnings, ())
        second = log.record(make_record(serial=0x30000002, item=ItemSnapshot(
            code=0x01010100, head=9, checksum=10
        )))
        assert second is not None
        self.assertTrue(
            any("mesmo item" in warning for warning in second.warnings)
        )

    def test_corrupted_lines_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recovery.jsonl"
            path.write_text(
                "not json\n"
                + json.dumps(make_record(timestamp=1000).to_dict())
                + "\n",
                encoding="utf-8",
            )
            log = ItemRecoveryLog(path, clock=lambda: 1000)
            log.record(make_record(serial=0x30000009, timestamp=1000))
            self.assertTrue(log.known(("thrown", 0x01010100, 7, 8)))

    def test_write_failure_only_logs(self):
        log = ItemRecoveryLog(Path("/proc/no-such-dir/recovery.jsonl"))
        record = log.record(make_record())
        assert record is not None
        self.assertEqual(log.entries(), (record,))


if __name__ == "__main__":
    unittest.main()
