from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.anticheat import (  # noqa: E402
    RATE_SERIAL_MASK,
    SERIAL_MASK,
    AnticheatConfig,
    MovementLedger,
    MovementRecord,
    RateAuditLog,
    RateTracker,
    ShadowTracker,
    load_anticheat_config,
)


class RateAuditTests(unittest.TestCase):
    def test_record_persists_and_reloads_serials(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rates.jsonl"
            audit = RateAuditLog(path, clock=lambda: 100.0)
            record = audit.record(
                kind="packet",
                account="player",
                character="Hero",
                count=5,
                limit=3,
            )
            self.assertEqual(record.serial & RATE_SERIAL_MASK, RATE_SERIAL_MASK)
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertEqual(json.loads(lines[0])["kind"], "packet")
            other = RateAuditLog(path, clock=lambda: 100.0)
            self.assertNotEqual(other.new_serial(), record.serial)

    def test_corrupted_lines_and_write_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rates.jsonl"
            path.write_text("bad\n", encoding="utf-8")
            audit = RateAuditLog(path)
            self.assertTrue(audit.new_serial())
        broken = RateAuditLog(Path("/proc/no-such-dir/rates.jsonl"))
        self.assertTrue(
            broken.record(
                kind="attack",
                account="",
                character="",
                count=1,
                limit=1,
            ).serial
        )


class RateTrackerTests(unittest.TestCase):
    def test_window_and_limit(self):
        tracker = RateTracker(limit=2, window=1.0)
        self.assertEqual(tracker.hit(0.0), (False, 1))
        self.assertEqual(tracker.hit(0.5), (False, 2))
        self.assertTrue(tracker.hit(0.6)[0])
        self.assertFalse(tracker.hit(2.0)[0])

    def test_validation(self):
        with self.assertRaises(ValueError):
            RateTracker(0)
        with self.assertRaises(ValueError):
            RateTracker(1, 0)


def check(ledger, **overrides):
    values = {
        "account": "player",
        "character": "Hero",
        "level": 1,
        "area": 0,
        "start": (0, 0, 0),
        "end": (100, 0, 0),
        "elapsed": 1.0,
    }
    values.update(overrides)
    return ledger.check(**values)


class AnticheatConfigTests(unittest.TestCase):
    def test_roundtrip_and_validation(self):
        config = AnticheatConfig.from_dict({})
        self.assertEqual(config.max_player_speed, 4096)
        self.assertEqual(
            AnticheatConfig.from_dict(config.to_dict()), config
        )
        for data in (
            {"max_player_speed": 0},
            {"max_teleport_distance": -1},
            {"min_position_interval": "x"},
            {"max_attacks_per_second": 0},
            {"max_packets_per_second": 0},
        ):
            with self.assertRaises(ValueError):
                AnticheatConfig.from_dict(data)

    def test_load_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "anticheat.json"
            path.write_text(
                json.dumps({"max_player_speed": 10}), encoding="utf-8"
            )
            self.assertEqual(
                load_anticheat_config(path).max_player_speed, 10
            )

    def test_shadow_settings_default_and_roundtrip(self):
        config = AnticheatConfig.from_dict({})
        self.assertEqual(config.enforcement, "log")
        self.assertFalse(config.shadow_enabled)
        self.assertEqual(config.shadow_warning_threshold, 8)
        self.assertEqual(config.shadow_seconds, 120)
        shadow = AnticheatConfig.from_dict(
            {
                "enforcement": "shadow",
                "shadow_warning_threshold": 3,
                "shadow_seconds": 30,
            }
        )
        self.assertTrue(shadow.shadow_enabled)
        self.assertEqual(shadow.shadow_warning_threshold, 3)
        self.assertEqual(shadow.shadow_seconds, 30)
        self.assertEqual(
            AnticheatConfig.from_dict(shadow.to_dict()), shadow
        )

    def test_shadow_invalid_values(self):
        for data in (
            {"enforcement": "ban"},
            {"shadow_warning_threshold": 0},
            {"shadow_seconds": 0},
        ):
            with self.assertRaises(ValueError):
                AnticheatConfig.from_dict(data)


class ShadowTrackerTests(unittest.TestCase):
    def test_threshold_opens_entry_and_clears_warnings(self):
        tracker = ShadowTracker(threshold=2, duration=10, window=60)
        self.assertIsNone(tracker.record(7, 0))
        entry = tracker.record(7, 1)
        self.assertIsNotNone(entry)
        self.assertEqual(entry.serial, 7)
        self.assertEqual(entry.until, 11)
        self.assertEqual(entry.warnings, 2)
        self.assertTrue(tracker.active(7, 10))
        self.assertIsNone(tracker.record(7, 2))

    def test_entry_expires_and_requires_new_cycle(self):
        tracker = ShadowTracker(threshold=2, duration=10, window=60)
        tracker.record(7, 0)
        tracker.record(7, 1)
        self.assertFalse(tracker.active(7, 11))
        self.assertIsNone(tracker.record(7, 12))
        self.assertIsNotNone(tracker.record(7, 13))

    def test_window_forgets_old_warnings(self):
        tracker = ShadowTracker(threshold=2, duration=10, window=5)
        self.assertIsNone(tracker.record(7, 0))
        self.assertIsNone(tracker.record(7, 10))

    def test_release_clears_entry_and_warnings(self):
        tracker = ShadowTracker(threshold=2, duration=10, window=60)
        self.assertIsNone(tracker.record(7, 0))
        self.assertIsNotNone(tracker.record(7, 1))
        tracker.release(7)
        self.assertFalse(tracker.active(7, 2))
        self.assertIsNone(tracker.record(7, 3))

    def test_invalid_serial_and_bounds(self):
        tracker = ShadowTracker(threshold=1, duration=10, window=60)
        self.assertIsNone(tracker.record(0, 0))
        for options in (
            {"threshold": 0},
            {"duration": 0},
            {"window": 0},
        ):
            with self.assertRaises(ValueError):
                ShadowTracker(**options)


class MovementRecordTests(unittest.TestCase):
    def test_roundtrip(self):
        record = MovementRecord(
            serial=1,
            audit_id="a",
            account="p",
            character="Hero",
            level=2,
            area=0,
            start=(1, 2, 3),
            end=(4, 5, 6),
            distance=5.0,
            elapsed=0.5,
            speed=10.0,
            timestamp=100.0,
            warnings=("aviso",),
        )
        self.assertEqual(
            MovementRecord.from_dict(record.to_dict()), record
        )
        data = record.to_dict()
        data["start"] = [1, 2]
        with self.assertRaises(ValueError):
            MovementRecord.from_dict(data)


class MovementLedgerTests(unittest.TestCase):
    def test_serial_is_masked_and_unique(self):
        ledger = MovementLedger()
        serials = {ledger.new_serial() for _ in range(50)}
        self.assertEqual(len(serials), 50)
        for serial in serials:
            self.assertEqual(serial & SERIAL_MASK, SERIAL_MASK)

    def test_normal_movement_is_not_recorded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "movement.jsonl"
            ledger = MovementLedger(path)
            self.assertIsNone(check(ledger))
            self.assertFalse(path.exists())

    def test_speed_warning_is_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "movement.jsonl"
            ledger = MovementLedger(path, config=AnticheatConfig())
            record = check(ledger, end=(10000, 0, 0), elapsed=0.1)
            assert record is not None
            self.assertTrue(
                any(
                    "velocidade" in warning
                    for warning in record.warnings
                )
            )
            lines = path.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            saved = json.loads(lines[0])
            self.assertEqual(saved["serial"], record.serial)
            self.assertEqual(saved["end"], [10000, 0, 0])

    def test_level_and_speed_limit(self):
        ledger = MovementLedger()
        self.assertIsNotNone(
            check(ledger, level=1, end=(10000, 0, 0), elapsed=1.0)
        )
        self.assertIsNone(
            check(ledger, level=200, end=(10000, 0, 0), elapsed=1.0)
        )

    def test_teleport_and_interval_warnings(self):
        ledger = MovementLedger()
        record = check(
            ledger,
            end=(1_000_000, 0, 0),
            elapsed=0.001,
        )
        assert record is not None
        joined = " | ".join(record.warnings)
        self.assertIn("teletransporte", joined)
        self.assertIn("intervalo", joined)

    def test_corrupted_lines_are_skipped(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "movement.jsonl"
            path.write_text(
                "bad\n"
                + json.dumps(
                    MovementRecord(
                        serial=0x20000001,
                        audit_id="a",
                        account="p",
                        character="Hero",
                        level=1,
                        area=0,
                        start=(0, 0, 0),
                        end=(1, 0, 0),
                        distance=1.0,
                        elapsed=1.0,
                        speed=1.0,
                        timestamp=1.0,
                    ).to_dict()
                )
                + "\n",
                encoding="utf-8",
            )
            ledger = MovementLedger(path)
            serial = ledger.new_serial()
            self.assertNotEqual(serial, 0x20000001)

    def test_write_failure_only_logs(self):
        ledger = MovementLedger(Path("/proc/no-such-dir/movement.jsonl"))
        record = check(ledger, end=(10000, 0, 0), elapsed=0.1)
        self.assertIsNotNone(record)


if __name__ == "__main__":
    unittest.main()
