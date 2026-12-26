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
from server.session import GameProtocol
from server.storage import GameStorage
from server.trade import TradePair, TradeRegistry
from server.world_hub import WorldHub


class TradeRegistryTests(unittest.TestCase):
    def test_request_accept_and_cancel(self):
        registry = TradeRegistry()
        self.assertTrue(registry.request(100, 200))
        self.assertTrue(registry.request(100, 200))
        self.assertFalse(registry.request(300, 200))
        self.assertEqual(
            registry.pending_pairs(), (TradePair(100, 200),)
        )
        self.assertTrue(registry.request(400, 500))
        self.assertEqual(
            registry.pending_pairs(),
            (TradePair(100, 200), TradePair(400, 500)),
        )
        self.assertIsNone(registry.partner(100))
        self.assertTrue(registry.accept(200, 100))
        self.assertEqual(
            registry.pending_pairs(), (TradePair(400, 500),)
        )
        self.assertEqual(registry.partner(100), 200)
        self.assertEqual(registry.partner(200), 100)
        self.assertEqual(registry.pairs(), (TradePair(100, 200),))
        self.assertEqual(registry.cancel(100), TradePair(100, 200))
        self.assertIsNone(registry.partner(200))
        self.assertEqual(registry.pairs(), ())
        self.assertEqual(
            registry.pending_pairs(), (TradePair(400, 500),)
        )

    def test_accept_requires_pending_and_free_pairs(self):
        registry = TradeRegistry()
        self.assertFalse(registry.accept(100, 200))
        self.assertTrue(registry.request(100, 200))
        self.assertTrue(registry.accept(200, 100))
        self.assertFalse(registry.request(100, 300))
        self.assertTrue(registry.cancel(200) is not None)
        self.assertFalse(registry.cancel(200))
        registry.reset()
        self.assertEqual(registry.pairs(), ())


class TradeSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp_a = tempfile.TemporaryDirectory()
        self._tmp_b = tempfile.TemporaryDirectory()
        self.hub = WorldHub()
        self.registry = TradeRegistry()
        self.ledger = DropLedger(Path(self._tmp_b.name) / "drops.jsonl")
        self.a = GameProtocol(
            ServerConfig(),
            GameStorage(Path(self._tmp_a.name)),
            world_hub=self.hub,
            trade_registry=self.registry,
        )
        self.b = GameProtocol(
            ServerConfig(),
            GameStorage(Path(self._tmp_b.name)),
            world_hub=self.hub,
            trade_registry=self.registry,
            drop_ledger=self.ledger,
        )
        for protocol, serial, name in (
            (self.a, 100, "Alpha"),
            (self.b, 200, "Beta"),
        ):
            protocol.state.object_serial = serial
            protocol.state.authenticated = True
            char_info = bytearray(p.SM_CHAR_INFO_SIZE)
            char_info[0:32] = p.encode_cstr(name, 32)
            self.hub.register(
                serial, name, bytes(char_info), (0, 0, 0)
            )
        self.hub.drain()

    def tearDown(self):
        self._tmp_a.cleanup()
        self._tmp_b.cleanup()

    def drain(self, serial):
        return self.hub.drain().get(serial, [])

    def potion_sum(self, count, checksum=0) -> int:
        value = (count & 0xFFFF) | (checksum << 16)
        return value ^ ((value >> 16) ^ 0x5CBC)

    def trade_key(
        self, sender, receiver, items=(), money=0
    ) -> bytes:
        data = bytearray(264)
        struct.pack_into(
            "<4i",
            data,
            0,
            264,
            p.SM_TRANSCODE_TRADE_ITEMKEY,
            sender,
            receiver,
        )
        for index, (code, key, checksum) in enumerate(items):
            struct.pack_into("<I", data, 20 + index * 4, code)
            struct.pack_into("<I", data, 100 + index * 4, key)
            struct.pack_into("<I", data, 180 + index * 4, checksum)
        struct.pack_into("<i", data, 260, money)
        return bytes(data)

    def open_trade(self) -> None:
        request = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=0,
            sparam=100,
        )
        self.a.handle_packet(request)
        self.drain(200)
        accept = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=100,
            lparam=1,
            sparam=200,
        )
        self.b.handle_packet(accept)
        self.drain(100)
        confirm = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=2,
            sparam=100,
        )
        self.a.handle_packet(confirm)
        self.drain(200)

    def test_request_handshake_relay_and_cancel(self):
        request = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=0,
            sparam=100,
        )
        self.assertEqual(self.a.handle_packet(request), [])
        self.assertEqual(self.drain(200), [request])

        accept = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=100,
            lparam=1,
            sparam=200,
        )
        self.assertEqual(self.b.handle_packet(accept), [])
        self.assertEqual(self.drain(100), [accept])

        confirm = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=2,
            sparam=100,
        )
        self.assertEqual(self.a.handle_packet(confirm), [])
        self.assertEqual(self.drain(200), [confirm])
        self.assertEqual(self.registry.partner(100), 200)

        trade = (
            struct.pack(
                "<4i", 20, p.SM_TRANSCODE_TRADEITEMS, 100, 200
            )
            + b"data"
        )
        self.assertEqual(self.a.handle_packet(trade), [])
        self.assertEqual(self.drain(200), [trade])

        wrong = (
            struct.pack(
                "<4i", 20, p.SM_TRANSCODE_TRADE_ITEMKEY, 100, 999
            )
            + b"data"
        )
        self.assertEqual(self.a.handle_packet(wrong), [])
        spoof = (
            struct.pack(
                "<4i", 20, p.SM_TRANSCODE_TRADE_ITEMKEY, 999, 200
            )
            + b"data"
        )
        self.assertEqual(self.a.handle_packet(spoof), [])
        self.assertEqual(self.drain(200), [])

        cancel = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=3,
            sparam=100,
        )
        self.assertEqual(self.a.handle_packet(cancel), [])
        self.assertEqual(self.drain(200), [cancel])
        self.assertIsNone(self.registry.partner(100))

    def test_item_key_validation(self):
        self.open_trade()
        self.a.state.character_money = 1000
        weapon = 0x01010100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=weapon,
                head=555,
                checksum=666,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        key = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=193 + 500
        )
        parsed = p.parse_trade_item_key(key)
        self.assertEqual((parsed.sender, parsed.receiver), (100, 200))
        self.assertEqual(parsed.money, 693)
        self.assertEqual(
            (parsed.items[0].code, parsed.items[0].key),
            (weapon, 555),
        )
        self.assertEqual(self.a.handle_packet(key), [])
        self.assertEqual(self.drain(200), [key])
        self.assertEqual(self.a.state.character_money, 500)
        self.assertEqual(self.a.state.record_items, ())
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.character_money, 500)
        self.assertEqual(len(self.b.state.record_items), 1)
        self.assertEqual(
            (
                self.b.state.record_items[0].code,
                self.b.state.record_items[0].head,
                self.b.state.record_items[0].checksum,
            ),
            (weapon, 555, 666),
        )
        self.assertEqual(self.b.state.weight, 5)
        self.assertEqual(self.a.handle_packet(key), [])
        self.assertEqual(self.drain(200), [key])
        self.assertEqual(self.a.state.character_money, 500)
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.character_money, 500)
        self.assertEqual(len(self.b.state.record_items), 1)

        too_much = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=193 + 2000
        )
        self.assertEqual(self.a.handle_packet(too_much), [])
        unknown = self.trade_key(
            100, 200, [(0x01020100, 1, 2)], money=0
        )
        self.assertEqual(self.a.handle_packet(unknown), [])
        self.assertEqual(self.drain(200), [])

        potion = 0x04030100
        self.a.state.shop_ledger.add(potion, 1, 25)
        potion_key = self.trade_key(
            100, 200, [(potion, 0, self.potion_sum(1))], money=0
        )
        self.assertEqual(self.a.handle_packet(potion_key), [])
        self.assertEqual(self.drain(200), [potion_key])
        self.assertEqual(self.a.state.shop_ledger.count(potion), 0)
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.shop_ledger.count(potion), 1)
        self.assertEqual(self.b.state.weight, 6)

    def test_cancel_rolls_back_unclaimed_transfer(self):
        self.open_trade()
        self.a.state.character_money = 1000
        weapon = 0x01010100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=weapon,
                head=555,
                checksum=666,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        self.a.state.weight = 5
        key = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=193 + 500
        )
        self.a.handle_packet(key)
        self.drain(200)
        self.assertEqual(self.a.state.character_money, 500)
        self.assertEqual(self.a.state.record_items, ())
        cancel = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=3,
            sparam=100,
        )
        self.a.handle_packet(cancel)
        self.drain(200)
        self.a.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.a.state.character_money, 1000)
        self.assertEqual(len(self.a.state.record_items), 1)
        self.assertEqual(self.a.state.weight, 5)
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.character_money, 0)
        self.assertEqual(self.b.state.record_items, ())

    def test_cancel_after_claim_keeps_transfer(self):
        self.open_trade()
        self.a.state.character_money = 1000
        weapon = 0x01010100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=weapon,
                head=555,
                checksum=666,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        key = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=193 + 500
        )
        self.a.handle_packet(key)
        self.drain(200)
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.character_money, 500)
        cancel = p.pack_command(
            p.SM_TRANSCODE_TRADE_REQUST,
            wparam=200,
            lparam=3,
            sparam=100,
        )
        self.a.handle_packet(cancel)
        self.drain(200)
        self.a.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.a.state.character_money, 500)
        self.assertEqual(len(self.b.state.record_items), 1)

    def test_claim_respects_weight_and_keeps_pending(self):
        self.open_trade()
        weapon = 0x01010100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=weapon,
                head=555,
                checksum=666,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        key = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=0
        )
        self.a.handle_packet(key)
        self.drain(200)
        self.b.state.weight = 100
        self.b.state.weight_max = 100
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.record_items, ())
        self.assertEqual(self.b.state.weight, 100)
        self.assertEqual(len(self.registry.credits[200].items), 1)
        self.b.state.weight = 0
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(len(self.b.state.record_items), 1)
        self.assertEqual(self.b.state.weight, 5)
        self.assertNotIn(200, self.registry.credits)

    def test_claim_respects_weight_for_potions(self):
        self.open_trade()
        potion = 0x04020100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=2,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=potion,
                head=111,
                checksum=222,
                price=25,
                weight=1,
                name="Mini Life Potion",
            ),
        )
        key = self.trade_key(
            100, 200, [(potion, 111, 0x5CBE)], money=0
        )
        self.a.handle_packet(key)
        self.drain(200)
        self.b.state.weight = 100
        self.b.state.weight_max = 100
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.shop_ledger.count(potion), 0)
        self.assertEqual(len(self.registry.credits[200].items), 1)
        self.b.state.weight = 0
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertEqual(self.b.state.shop_ledger.count(potion), 2)
        self.assertEqual(self.b.state.weight, 2)
        self.assertNotIn(200, self.registry.credits)

    def test_trade_records_provenance(self):
        self.open_trade()
        weapon = 0x01010100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=weapon,
                head=555,
                checksum=666,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        self.a.state.character_money = 1000
        key = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=193 + 100
        )
        self.a.handle_packet(key)
        self.drain(200)
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        records = [
            record
            for record in self.ledger.entries()
            if record.source == "trade"
        ]
        self.assertEqual(len(records), 2)
        money, item = records
        self.assertEqual(money.item_code, 0x05010000)
        self.assertEqual(money.value, 100)
        self.assertEqual(money.counterparty, "Alpha")
        self.assertEqual(item.item_code, weapon)
        self.assertEqual(item.item_head, 555)
        self.assertEqual(item.count, 1)
        self.assertEqual(item.value, 60)
        self.assertEqual(item.counterparty, "Alpha")

    def test_claim_deferred_during_record_sync(self):
        self.open_trade()
        weapon = 0x01010100
        self.a.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=1,
                info=b"",
                code=weapon,
                head=555,
                checksum=666,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        key = self.trade_key(
            100, 200, [(weapon, 555, 666)], money=0
        )
        self.a.handle_packet(key)
        self.drain(200)
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_RECORDDATA)
        )
        self.assertIn(200, self.registry.credits)
        self.assertEqual(self.b.state.record_items, ())
        self.b.handle_packet(
            p.pack_command(p.SM_TRANSCODE_NETWORK_QUALITY, wparam=0)
        )
        self.assertNotIn(200, self.registry.credits)
        self.assertEqual(len(self.b.state.record_items), 1)

    def test_disconnect_notifies_partner(self):
        self.registry.request(100, 200)
        self.registry.accept(200, 100)
        self.a.cleanup_trade()
        self.assertIsNone(self.registry.partner(200))
        packets = self.drain(200)
        self.assertEqual(len(packets), 1)
        command = p.unpack_command(packets[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_TRADE_REQUST)
        self.assertEqual(command.lparam, 3)
        self.assertEqual(command.wparam, 100)


if __name__ == "__main__":
    unittest.main()
