from __future__ import annotations

import base64
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.item_info import ItemInfo  # noqa: E402
from server.item_recovery import ItemSnapshot, RecoveryRecord  # noqa: E402
from tools.item_recovery import (  # noqa: E402
    build_record_item,
    find_record,
    load_records,
    main,
    restore,
)


def make_snapshot(**overrides):
    info = ItemInfo()
    info.set_code(0x01010100)
    info.set_name("Stone Axe")
    info.set(60, "<i", 5)
    info.set(64, "<i", 60)
    info.seal(7)
    values = {
        "code": 0x01010100,
        "head": 7,
        "checksum": 8,
        "count": 2,
        "name": "Stone Axe",
        "price": 60,
        "weight": 5,
        "position": 1,
        "info": base64.b64encode(info.to_bytes()).decode("ascii"),
    }
    values.update(overrides)
    return ItemSnapshot(**values)


def make_record(serial=0x30000001, snapshot=None):
    return RecoveryRecord(
        serial=serial,
        audit_id="abc",
        source="thrown",
        item=snapshot or make_snapshot(),
        account="player",
        character="Hero",
        timestamp=1000,
    )


class ItemRecoveryToolTests(unittest.TestCase):
    def test_build_record_item_keeps_snapshot_info(self):
        snapshot = make_snapshot()
        item = build_record_item(snapshot)
        self.assertEqual(item.info, base64.b64decode(snapshot.info))
        self.assertEqual(item.item_count, 2)
        self.assertEqual(item.head, 7)
        self.assertEqual(
            item.checksum, struct.unpack_from("<I", item.info, 16)[0]
        )

    def test_build_record_item_rebuilds_missing_info(self):
        item = build_record_item(
            make_snapshot(info="", head=11, name="Novo")
        )
        self.assertEqual(len(item.info), p.RECORD_ITEM_SIZE - 16)
        self.assertEqual(struct.unpack_from("<I", item.info, 4)[0], 11)
        self.assertEqual(struct.unpack_from("<I", item.info, 24)[0], 0x01010100)

    def test_restore_appends_item_and_keeps_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "Hero.sav"
            original = p.build_record(size=20000, name="Hero")
            source.write_bytes(original)
            output = root / "Hero.restored.sav"
            restore(source, make_record(), output)
            self.assertEqual(source.read_bytes(), original)
            items = p.parse_record_items(output.read_bytes())
            self.assertEqual(len(items), 1)
            self.assertEqual(items[0].head, 7)
            with self.assertRaises(FileExistsError):
                restore(source, make_record(), output)

    def test_load_records_skips_corrupted_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "recovery.jsonl"
            path.write_text(
                "bad\n"
                + json.dumps(make_record().to_dict())
                + "\n",
                encoding="utf-8",
            )
            records = load_records(path)
            self.assertEqual(len(records), 1)
            self.assertEqual(find_record(records, 0x30000001), records[0])
            self.assertIsNone(find_record(records, 1))

    def test_cli_list_show_restore(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            log = root / "recovery.jsonl"
            log.write_text(
                json.dumps(make_record().to_dict()) + "\n",
                encoding="utf-8",
            )
            record = root / "Hero.sav"
            record.write_bytes(p.build_record(size=20000, name="Hero"))
            output = root / "out.sav"
            self.assertEqual(main(["--log", str(log), "list"]), 0)
            self.assertEqual(
                main(["--log", str(log), "show", "0x30000001"]), 0
            )
            self.assertEqual(
                main(
                    [
                        "--log",
                        str(log),
                        "restore",
                        "0x30000001",
                        "--record",
                        str(record),
                        "--output",
                        str(output),
                    ]
                ),
                0,
            )
            self.assertEqual(len(p.parse_record_items(output.read_bytes())), 1)
            self.assertEqual(
                main(
                    [
                        "--log",
                        str(log),
                        "restore",
                        "0x30000001",
                        "--record",
                        str(record),
                        "--output",
                        str(output),
                    ]
                ),
                1,
            )
            self.assertEqual(
                main(["--log", str(log), "show", "0x30000002"]), 1
            )
            self.assertEqual(
                main(["--log", str(root / "missing.jsonl"), "list"]), 1
            )


if __name__ == "__main__":
    unittest.main()
