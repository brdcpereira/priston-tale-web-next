from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.config import ServerConfig
from server.drops import DropLedger
from server.protocol import ProtocolError
from server.session import GameProtocol, MONEY_MAX
from server.storage import GameStorage
from server.warehouse import (
    ITEM_CHECKSUM_OFFSET,
    ITEM_CODE_OFFSET,
    ITEM_FLAG_OFFSET,
    ITEM_HEAD_OFFSET,
    ITEM_NAME_OFFSET,
    ITEM_PRICE_OFFSET,
    ITEM_WEIGHT_OFFSET,
    SM_TRANSCODE_OPEN_WAREHOUSE,
    SM_TRANSCODE_WAREHOUSE,
    WAREHOUSE_ITEM_SIZE,
    WAREHOUSE_PACKET_HEADER_SIZE,
    WAREHOUSE_SIZE,
    add_warehouse_item,
    empty_warehouse,
    find_free_warehouse_slot,
    pack_warehouse_packet,
    parse_warehouse_items,
    remove_warehouse_item,
    set_warehouse_money,
    unpack_warehouse_packet,
    warehouse_checksum,
    warehouse_money,
)
from server.world import NpcDefinition


class WarehousePacketTests(unittest.TestCase):
    def sample(self) -> bytes:
        data = bytearray(empty_warehouse())
        offset = 2 * WAREHOUSE_ITEM_SIZE
        struct.pack_into("<i", data, offset + ITEM_FLAG_OFFSET, 1)
        struct.pack_into("<I", data, offset + ITEM_HEAD_OFFSET, 111)
        struct.pack_into("<I", data, offset + ITEM_CHECKSUM_OFFSET, 222)
        struct.pack_into("<I", data, offset + ITEM_CODE_OFFSET, 0x01010100)
        name = b"Stone Axe\x00"
        data[
            offset + ITEM_NAME_OFFSET : offset + ITEM_NAME_OFFSET + len(name)
        ] = name
        struct.pack_into("<i", data, offset + ITEM_WEIGHT_OFFSET, 5)
        struct.pack_into("<i", data, offset + ITEM_PRICE_OFFSET, 60)
        return bytes(data)

    def test_empty_checksum_and_items(self):
        self.assertEqual(len(empty_warehouse()), WAREHOUSE_SIZE)
        self.assertEqual(warehouse_checksum(empty_warehouse()), 0)
        self.assertEqual(warehouse_checksum(b"\x01\xff"), 0xFFFFFFFF)
        self.assertEqual(parse_warehouse_items(empty_warehouse()), ())
        items = parse_warehouse_items(self.sample())
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].index, 2)
        self.assertEqual(items[0].code, 0x01010100)
        self.assertEqual(items[0].head, 111)
        self.assertEqual(items[0].checksum, 222)
        self.assertEqual(items[0].name, "Stone Axe")
        self.assertEqual((items[0].weight, items[0].price), (5, 60))
        with self.assertRaises(ProtocolError):
            parse_warehouse_items(b"\x00" * 10)

    def test_mutate_warehouse_helpers(self):
        data = empty_warehouse()
        self.assertEqual(find_free_warehouse_slot(data), 0)
        added = add_warehouse_item(
            data,
            code=0x01010100,
            head=111,
            checksum=222,
            name="Stone Axe",
            weight=5,
            price=60,
        )
        self.assertIsNotNone(added)
        assert added is not None
        data, index = added
        self.assertEqual(index, 0)
        self.assertEqual(find_free_warehouse_slot(data), 1)
        items = parse_warehouse_items(data)
        self.assertEqual(len(items), 1)
        self.assertEqual(
            (items[0].code, items[0].head, items[0].checksum, items[0].name),
            (0x01010100, 111, 222, "Stone Axe"),
        )
        self.assertEqual((items[0].weight, items[0].price), (5, 60))
        with_money = set_warehouse_money(data, 1234)
        self.assertEqual(warehouse_money(with_money), 1234)
        self.assertEqual(warehouse_money(data), 0)
        removed = remove_warehouse_item(with_money, 0)
        self.assertIsNotNone(removed)
        assert removed is not None
        data, item = removed
        self.assertEqual(item.code, 0x01010100)
        self.assertEqual(parse_warehouse_items(data), ())
        self.assertEqual(warehouse_money(data), 1234)
        self.assertIsNone(remove_warehouse_item(data, 0))
        full = bytearray(empty_warehouse())
        for slot in range(100):
            offset = slot * WAREHOUSE_ITEM_SIZE
            struct.pack_into("<i", full, offset + ITEM_FLAG_OFFSET, 1)
        self.assertIsNone(find_free_warehouse_slot(bytes(full)))
        self.assertIsNone(
            add_warehouse_item(
                bytes(full),
                code=1,
                head=1,
                checksum=1,
                name="x",
                weight=1,
                price=1,
            )
        )
        with self.assertRaises(ProtocolError):
            find_free_warehouse_slot(b"\x00" * 10)
        with self.assertRaises(ProtocolError):
            set_warehouse_money(b"\x00" * 10, 1)

    def test_pack_unpack_roundtrip(self):
        data = self.sample()
        packet = pack_warehouse_packet(
            data, warehouse_money=100, user_money=200
        )
        self.assertEqual(
            struct.unpack_from("<i", packet, 4)[0],
            SM_TRANSCODE_WAREHOUSE,
        )
        parsed = unpack_warehouse_packet(packet)
        self.assertEqual(parsed.data, data)
        self.assertEqual(parsed.checksum, warehouse_checksum(data))
        self.assertEqual((parsed.warehouse_money, parsed.user_money), (100, 200))
        self.assertEqual(parsed.version, 1)
        self.assertEqual(
            parsed.summary(),
            {
                "items": 1,
                "weight": 5,
                "price": 60,
                "warehouse_money": 100,
                "user_money": 200,
                "total_money": 300,
            },
        )
        self.assertEqual(
            struct.unpack_from("<i", packet, 0)[0], len(packet)
        )
        with self.assertRaises(ValueError):
            pack_warehouse_packet(b"\x00" * 10)

    def test_unpack_errors(self):
        packet = pack_warehouse_packet(empty_warehouse())
        with self.assertRaises(ProtocolError):
            unpack_warehouse_packet(packet[:10])
        wrong_code = bytearray(packet)
        struct.pack_into("<i", wrong_code, 4, 0)
        with self.assertRaises(ProtocolError):
            unpack_warehouse_packet(bytes(wrong_code))
        wrong_size = bytearray(packet)
        struct.pack_into("<i", wrong_size, WAREHOUSE_PACKET_HEADER_SIZE - 4, 1)
        with self.assertRaises(ProtocolError):
            unpack_warehouse_packet(bytes(wrong_size))
        tampered = bytearray(packet)
        tampered[WAREHOUSE_PACKET_HEADER_SIZE] ^= 0xFF
        with self.assertRaises(ProtocolError):
            unpack_warehouse_packet(bytes(tampered))


class WarehouseSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = DropLedger(Path(self._tmp.name) / "drops.jsonl")
        self.protocol = GameProtocol(
            ServerConfig(),
            GameStorage(Path(self._tmp.name)),
            drop_ledger=self.ledger,
        )
        self.protocol.state.character = "Hero"
        self.protocol.state.authenticated = True
        keeper = self.protocol.state.world.spawn(
            NpcDefinition("Keeper", "keeper.ini", warehouse=True),
            (0, 0, 0),
        )
        self.protocol.state.dialogue.npc_serial = keeper.serial

    def tearDown(self):
        self._tmp.cleanup()

    def save_packet(
        self, data, user_money=0, warehouse_total=0
    ) -> bytes:
        mask = warehouse_checksum(data) ^ SM_TRANSCODE_WAREHOUSE

        def signed(value):
            value &= 0xFFFFFFFF
            return value if value < 0x80000000 else value - 0x100000000

        return pack_warehouse_packet(
            data,
            warehouse_money=signed(warehouse_total ^ mask),
            user_money=signed(user_money ^ mask),
        )

    def test_open_and_save(self):
        data = WarehousePacketTests().sample()
        self.assertTrue(
            self.protocol.storage.save_warehouse("Hero", data)
        )
        replies = self.protocol.handle_packet(
            p.pack_command(SM_TRANSCODE_OPEN_WAREHOUSE)
        )
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            unpack_warehouse_packet(replies[0]).data, data
        )
        modified = bytearray(data)
        struct.pack_into("<i", modified, ITEM_PRICE_OFFSET, 99)
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(bytes(modified))
            ),
            [],
        )
        self.assertEqual(
            self.protocol.storage.load_warehouse("Hero"),
            bytes(modified),
        )

    def test_money_conservation(self):
        data = bytearray(empty_warehouse())
        struct.pack_into("<i", data, 78800, 2123)
        self.protocol.state.character_money = 1000
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(bytes(data), 900, 2123)
            ),
            [],
        )
        self.assertEqual(self.protocol.state.character_money, 900)
        self.assertEqual(
            warehouse_money(
                self.protocol.storage.load_warehouse("Hero")
            ),
            2123,
        )
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(bytes(data), 2000, 2123)
            ),
            [],
        )
        self.assertEqual(self.protocol.state.character_money, 900)
        withdrawn = bytearray(data)
        struct.pack_into("<i", withdrawn, 78800, 1923)
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(bytes(withdrawn), 1100, 1923)
            ),
            [],
        )
        self.assertEqual(self.protocol.state.character_money, 1100)

    def test_money_mismatch_is_rejected(self):
        data = bytearray(empty_warehouse())
        struct.pack_into("<i", data, 78800, 100)
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(bytes(data), 0, 0)
            ),
            [],
        )
        self.assertIsNone(
            self.protocol.storage.load_warehouse("Hero")
        )

    def test_money_above_cap_is_rejected(self):
        self.protocol.state.character_money = MONEY_MAX + 1000
        self.assertTrue(
            self.protocol.storage.save_warehouse(
                "Hero", empty_warehouse()
            )
        )
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(
                    empty_warehouse(), MONEY_MAX + 1000, 0
                )
            ),
            [],
        )
        self.assertEqual(
            warehouse_money(
                self.protocol.storage.load_warehouse("Hero")
            ),
            0,
        )

    def test_save_logs_warehouse_movements(self):
        self.protocol.state.character_money = 1000
        self.assertTrue(
            self.protocol.storage.save_warehouse(
                "Hero", empty_warehouse()
            )
        )
        data = bytearray(WarehousePacketTests().sample())
        struct.pack_into("<i", data, 78800, 100)
        self.protocol.handle_packet(self.save_packet(bytes(data), 900, 100))
        records = [
            record
            for record in self.ledger.entries()
            if record.source.startswith("warehouse")
        ]
        self.assertEqual(len(records), 2)
        item = next(
            record for record in records if record.item_code == 0x01010100
        )
        self.assertEqual(
            (item.item_head, item.count, item.source),
            (111, 1, "warehouse"),
        )
        self.assertEqual(item.npc_name, "Keeper")
        self.assertEqual(item.value, 60)
        money = next(
            record for record in records if record.item_code == 0x05010000
        )
        self.assertEqual((money.value, money.source), (100, "warehouse"))
        self.protocol.handle_packet(
            self.save_packet(empty_warehouse(), 1000, 0)
        )
        records = [
            record
            for record in self.ledger.entries()
            if record.source.startswith("warehouse")
        ]
        self.assertEqual(len(records), 4)
        withdrawals = [
            record
            for record in records
            if record.source == "warehouse_withdraw"
        ]
        self.assertEqual(len(withdrawals), 2)

    def test_save_rejects_invalid_packet(self):
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_command(SM_TRANSCODE_WAREHOUSE)
            ),
            [],
        )
        self.assertIsNone(
            self.protocol.storage.load_warehouse("Hero")
        )

    def test_chat_menu_opens_warehouse_only_for_warehouse_npc(self):
        self.protocol.state.world.spawn(
            NpcDefinition("Guard", "guard.ini", warehouse=True),
            (0, 0, 0),
        )
        self.protocol.state.world.spawn(
            NpcDefinition("Buma", "buma.ini"), (10, 0, 0)
        )
        self.protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "npc Guard")
        )
        replies = self.protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "6")
        )
        self.assertEqual(len(replies), 2)
        self.assertEqual(
            struct.unpack_from("<i", replies[1], 4)[0],
            SM_TRANSCODE_WAREHOUSE,
        )
        self.protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "npc Buma")
        )
        replies = self.protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "6")
        )
        self.assertEqual(len(replies), 1)


    def test_warehouse_requires_active_warehouse_npc(self):
        self.protocol.state.dialogue.reset()
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_command(SM_TRANSCODE_OPEN_WAREHOUSE)
            ),
            [],
        )
        self.assertEqual(
            self.protocol.handle_packet(
                self.save_packet(empty_warehouse())
            ),
            [],
        )


class WarehouseStorageTests(unittest.TestCase):
    def test_save_and_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = GameStorage(Path(tmp))
            data = WarehousePacketTests().sample()
            self.assertTrue(storage.save_warehouse("Hero", data))
            self.assertEqual(storage.load_warehouse("Hero"), data)
            self.assertTrue(storage.warehouse_path("Hero").is_file())
            with self.assertRaises(ValueError):
                storage.save_warehouse("../bad", data)
            with self.assertRaises(ValueError):
                storage.save_warehouse("Hero", b"\x00" * 10)
            self.assertIsNone(storage.load_warehouse("../bad"))
            storage.warehouse_path("Hero").write_bytes(b"short")
            self.assertIsNone(storage.load_warehouse("Hero"))


if __name__ == "__main__":
    unittest.main()
