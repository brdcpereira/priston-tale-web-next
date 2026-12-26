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
from server.dialogue import MENU_TEXT, TALK_RADIUS, NpcDialogue
from server.drops import DropLedger
from server.inventory import InventoryState
from server.item_info import item_info_from_requirement, sell_price
from server.item_requirements import (
    DEFAULT_OPEN_ITEM_ROOT,
    ItemRequirementCatalog,
)
from server.quest import QuestLog
from server.session import GameProtocol
from server.storage import GameStorage
from server.world import NpcDefinition, WorldState


class NpcDialogueTests(unittest.TestCase):
    def setUp(self):
        self.world = WorldState(serial_base=100)
        self.buma = self.world.spawn(
            NpcDefinition(
                "Buma", "buma.ini", shop_items=(0x04030100,)
            ),
            (0, 0, 0),
        )
        self.guard = self.world.spawn(
            NpcDefinition("Guard", "guard.ini"), (1000, 0, 0)
        )
        self.dialogue = NpcDialogue()

    def test_menu_selects_nearest_and_handles_options(self):
        exchange = self.dialogue.handle(self.world, (0, 0, 0), "npc")
        self.assertIsNotNone(exchange)
        assert exchange is not None
        npc, text = exchange
        self.assertEqual(npc.serial, self.buma.serial)
        self.assertEqual(text, MENU_TEXT)
        exchange = self.dialogue.handle(self.world, (0, 0, 0), "1")
        self.assertIsNotNone(exchange)
        assert exchange is not None
        npc, text = exchange
        self.assertEqual(npc.serial, self.buma.serial)
        self.assertIn("Buma welcomes you", text)
        self.assertEqual(
            self.dialogue.handle(self.world, (0, 0, 0), "9"),
            (self.buma, "Choose 1-6, or 0 to close."),
        )
        self.assertEqual(
            self.dialogue.handle(self.world, (0, 0, 0), "0"),
            (self.buma, "Farewell."),
        )
        self.assertIsNone(self.dialogue.npc_serial)
        self.assertIsNone(self.dialogue.handle(self.world, (0, 0, 0), "1"))

    def test_monsters_are_not_dialogue_targets(self):
        monster = self.world.spawn(
            NpcDefinition("Hound", "h.ini", monster=True), (0, 0, 0)
        )
        self.assertEqual(monster.state, 1)
        self.assertIsNone(
            self.dialogue.handle(self.world, (0, 0, 0), "npc Hound")
        )
        self.dialogue.npc_serial = monster.serial
        self.assertIsNone(
            self.dialogue.handle(self.world, (0, 0, 0), "1")
        )
        self.assertIsNone(self.dialogue.npc_serial)

    def test_select_by_name_and_serial(self):
        exchange = self.dialogue.handle(self.world, (0, 0, 0), "npc Guard")
        self.assertIsNotNone(exchange)
        assert exchange is not None
        npc, _ = exchange
        self.assertEqual(npc.serial, self.guard.serial)
        exchange = self.dialogue.handle(self.world, (0, 0, 0), "npc 100")
        self.assertIsNotNone(exchange)
        assert exchange is not None
        npc, _ = exchange
        self.assertEqual(npc.serial, self.buma.serial)
        self.assertIsNone(
            self.dialogue.handle(self.world, (0, 0, 0), "npc Missing")
        )

    def test_moving_away_closes_menu(self):
        self.dialogue.handle(self.world, (0, 0, 0), "npc")
        self.assertIsNone(
            self.dialogue.handle(
                self.world, (TALK_RADIUS + 1, 0, 0), "1"
            )
        )
        self.assertIsNone(self.dialogue.npc_serial)

    def test_status_uses_snapshot(self):
        self.dialogue.handle(self.world, (0, 0, 0), "npc")
        exchange = self.dialogue.handle(
            self.world,
            (0, 0, 0),
            "5",
            status={
                "level": 12,
                "job": 4,
                "life": 20,
                "life_max": 100,
                "mana": 30,
                "mana_max": 80,
                "stamina": 40,
                "stamina_max": 90,
                "weight": 10,
                "weight_max": 50,
                "potion_space": 3,
                "money": 123,
                "attributes": {"strength": 11},
                "equipment": {"damage": 10, "defence": 5},
                "issues": ("level:99>1:0x01010100",),
            },
        )
        self.assertIsNotNone(exchange)
        assert exchange is not None
        _, text = exchange
        self.assertIn("Level 12", text)
        self.assertIn("HP 20/100", text)
        self.assertIn("MP 30/80", text)
        self.assertIn("Weight 10/50", text)
        self.assertIn("Potion space 3", text)
        self.assertIn("Gold 123", text)
        self.assertIn("STR 11", text)
        self.assertIn("DAMAGE +10", text)
        self.assertIn("Issues: level:99>1:0x01010100", text)
        self.assertEqual(
            self.dialogue.handle(self.world, (0, 0, 0), "5"),
            (self.buma, "Status is unavailable."),
        )

    def test_quest_menu_accept_and_complete(self):
        quests = QuestLog()
        inventory = InventoryState()
        rewards = []
        derik = self.world.spawn(
            NpcDefinition("Derik", "derik.ini"), (10, 0, 0)
        )
        self.dialogue.handle(self.world, (0, 0, 0), "npc Guard")
        exchange = self.dialogue.handle(
            self.world, (0, 0, 0), "3", quests=quests
        )
        self.assertIsNotNone(exchange)
        assert exchange is not None
        self.assertIn("A Word with Derik", exchange[1])
        exchange = self.dialogue.handle(
            self.world, (0, 0, 0), "accept 1", quests=quests
        )
        self.assertIsNotNone(exchange)
        assert exchange is not None
        self.assertEqual(exchange[1], "Quest accepted: A Word with Derik")
        self.assertIn(1, quests.active)
        self.dialogue.handle(self.world, (10, 0, 0), "npc Derik")
        exchange = self.dialogue.handle(
            self.world,
            (10, 0, 0),
            "complete 1",
            quests=quests,
            inventory=inventory.consume,
            on_quest_complete=rewards.append,
        )
        self.assertEqual(
            exchange, (derik, "Quest complete: A Word with Derik")
        )
        self.assertEqual([quest.quest_id for quest in rewards], [1])
        self.assertIn(1, quests.completed)

    def test_shop_lists_names_and_prices(self):
        catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)
        self.dialogue.handle(self.world, (0, 0, 0), "npc Buma")
        exchange = self.dialogue.handle(
            self.world, (0, 0, 0), "4", catalog
        )
        self.assertIsNotNone(exchange)
        assert exchange is not None
        npc, text = exchange
        self.assertEqual(npc.serial, self.buma.serial)
        self.assertIn("Mini Stamina Potion (", text)
        self.assertIn("gold)", text)
        self.assertEqual(self.dialogue.shop_serial, self.buma.serial)
        self.assertEqual(
            self.dialogue.shop_npc(self.world, (0, 0, 0), 0x04030100),
            self.buma,
        )
        self.assertIsNone(
            self.dialogue.shop_npc(self.world, (0, 0, 0), 0x01010100)
        )
        merchant = self.world.spawn(
            NpcDefinition("Merchant", "merchant.ini"), (10, 0, 0)
        )
        self.dialogue.handle(self.world, (0, 0, 0), "npc Merchant")
        self.assertEqual(
            self.dialogue.handle(self.world, (0, 0, 0), "4", catalog),
            (merchant, "I have nothing to sell."),
        )


class SessionDialogueTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.ledger = DropLedger(Path(self._tmp.name) / "drops.jsonl")
        self.protocol = GameProtocol(
            ServerConfig(),
            GameStorage(Path(self._tmp.name)),
            drop_ledger=self.ledger,
        )
        self.protocol.state.authenticated = True

    def tearDown(self):
        self._tmp.cleanup()

    def chat(self, message):
        return self.protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, message)
        )

    def item_info(self, code: int, head: int = 1234):
        requirement = self.protocol.item_requirements.get(code)
        self.assertIsNotNone(requirement)
        assert requirement is not None
        return item_info_from_requirement(requirement, head=head)

    def buy(
        self, code: int, count: int = 1, price: int | None = None
    ) -> bytes:
        info = self.item_info(code)
        s_item = bytearray(788)
        offset = p.BUY_SHOP_ITEM_INFO_OFFSET - 8
        s_item[offset:] = info.to_bytes()
        if price is not None:
            struct.pack_into("<i", s_item, offset + 64, price)
        return p.pack_buy_shop_item(bytes(s_item), count)

    def test_chat_menu_returns_npc_whisper(self):
        npc = self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard", "guard.ini", shop_items=(0x04020100,)
            ),
            (0, 0, 0),
        )
        replies = self.chat("npc Guard")
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            struct.unpack_from("<i", replies[0], 4)[0],
            p.SM_TRANSCODE_WHISPERMESSAGE,
        )
        self.assertEqual(struct.unpack_from("<I", replies[0], 12)[0], npc.serial)
        self.assertEqual(replies[0][16:].split(b"\x00", 1)[0], MENU_TEXT.encode())
        replies = self.chat("1")
        self.assertIn(b"field is quiet", replies[0])
        replies = self.chat("4")
        self.assertIn(b"For sale:", replies[0])
        replies = self.chat("5")
        self.assertIn(b"Level 0", replies[0])
        replies = self.chat("0")
        self.assertIn(b"Farewell", replies[0])
        self.assertEqual(self.chat("1"), [])
        self.protocol.state.dialogue.npc_serial = npc.serial
        self.protocol.state.reset()
        self.assertIsNone(self.protocol.state.dialogue.npc_serial)

    def test_chat_without_npc_has_no_reply(self):
        self.assertEqual(self.chat("npc"), [])

    def test_shop_list_and_buy(self):
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard",
                "guard.ini",
                shop_items=(0x04020100, 0x04010100),
            ),
            (0, 0, 0),
        )
        self.protocol.state.character_money = 10000
        self.chat("npc Guard")
        replies = self.chat("4")
        lists = [
            reply
            for reply in replies
            if struct.unpack_from("<i", reply, 4)[0]
            == p.SM_TRANSCODE_SHOP_ITEMLIST
        ]
        self.assertEqual(len(lists), 1)
        size, code, kind, count, *extra = struct.unpack_from(
            "<8i", lists[0], 0
        )
        self.assertEqual(size, len(lists[0]))
        self.assertEqual(code, p.SM_TRANSCODE_SHOP_ITEMLIST)
        self.assertEqual((kind, count, extra), (3, 2, [0, 0, 0, 0]))
        requirement = self.protocol.item_requirements.get(0x04020100)
        assert requirement is not None
        packet = self.buy(0x04020100, 2)
        self.assertEqual(self.protocol.handle_packet(packet), [packet])
        self.assertEqual(
            self.protocol.state.character_money,
            10000 - requirement.price * 2,
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04020100), 2
        )
        purchase = self.protocol.state.last_shop_purchase
        self.assertIsNotNone(purchase)
        assert purchase is not None
        self.assertEqual(purchase.count, 2)

    def test_shop_buy_rejections(self):
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard",
                "guard.ini",
                shop_items=(0x04020100, 0x02350100),
            ),
            (0, 0, 0),
        )
        self.chat("npc Guard")
        self.chat("4")
        self.protocol.state.character_money = 0
        self.assertEqual(
            self.protocol.handle_packet(self.buy(0x04020100)), []
        )
        self.protocol.state.character_money = 10000
        self.protocol.state.weight = 1
        self.protocol.state.weight_max = 1
        self.assertEqual(
            self.protocol.handle_packet(self.buy(0x04020100)), []
        )
        self.protocol.state.weight = 0
        self.assertEqual(
            self.protocol.handle_packet(
                self.buy(0x04020100, price=1)
            ),
            [],
        )
        self.assertEqual(
            self.protocol.handle_packet(self.buy(0x04030100)), []
        )
        self.assertEqual(
            self.protocol.handle_packet(
                self.buy(0x04020100, count=0)
            ),
            [],
        )
        self.assertEqual(self.protocol.state.character_money, 10000)
        self.assertEqual(self.protocol.state.shop_ledger.slots, 0)
        self.protocol.state.character_level = 1
        self.protocol.state.weight_max = 0
        self.assertEqual(
            self.protocol.handle_packet(self.buy(0x02350100)), []
        )
        self.protocol.state.character_level = 5
        packet = self.buy(0x02350100)
        self.assertEqual(self.protocol.handle_packet(packet), [packet])

    def test_shop_list_heads_are_stable(self):
        npc = self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard", "guard.ini", shop_items=(0x04020100,)
            ),
            (0, 0, 0),
        )
        first = self.protocol._shop_item_packets(npc)
        second = self.protocol._shop_item_packets(npc)
        self.assertEqual(first, second)
        self.assertEqual(len(self.protocol.state.shop_item_heads), 1)

    def test_shop_buy_and_sell(self):
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard",
                "guard.ini",
                shop_items=(0x04020100, 0x01010100),
            ),
            (0, 0, 0),
        )
        self.protocol.state.character_money = 10000
        self.protocol.state.weight = 0
        self.protocol.state.weight_max = 1000
        self.chat("npc Guard")
        self.chat("4")
        info = self.item_info(0x01010100)
        requirement = self.protocol.item_requirements.get(0x01010100)
        assert requirement is not None
        self.protocol.handle_packet(self.buy(0x01010100))
        money_after_buy = 10000 - requirement.price
        self.assertEqual(
            self.protocol.state.character_money, money_after_buy
        )
        self.assertEqual(
            self.protocol.state.weight, requirement.weight
        )
        provenance = [
            record
            for record in self.ledger.entries()
            if record.source == "shop"
        ]
        self.assertEqual(len(provenance), 1)
        record = provenance[0]
        self.assertEqual(record.item_code, 0x01010100)
        self.assertEqual(record.item_head, 1234)
        self.assertEqual(record.count, 1)
        self.assertEqual(record.npc_name, "Guard")
        self.assertEqual(record.spot, (0, 0, 0))
        self.assertEqual(record.value, requirement.price)
        forged = self.item_info(0x01010100, head=9999)
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_sell_shop_item(
                    forged.to_bytes(),
                    item_count=1,
                    money=money_after_buy,
                )
            ),
            [],
        )
        self.assertEqual(
            self.protocol.state.character_money, money_after_buy
        )
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_sell_shop_item(
                    info.to_bytes(),
                    item_count=0,
                    money=money_after_buy,
                )
            ),
            [],
        )
        self.assertEqual(
            self.protocol.state.character_money, money_after_buy
        )
        replies = self.protocol.handle_packet(
            p.pack_sell_shop_item(
                info.to_bytes(), item_count=1, money=money_after_buy
            )
        )
        durability = struct.unpack_from("<2h", info.to_bytes(), 20)
        expected_price = sell_price(
            requirement.price, durability[0], durability[1]
        )
        self.assertEqual(len(replies), 1)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_SHOP_SELLITEM)
        self.assertEqual(command.wparam, 0x01010100)
        self.assertEqual(command.lparam, 1234)
        self.assertEqual(command.sparam, info.seal(1234))
        self.assertEqual(command.eparam, expected_price)
        self.assertEqual(
            self.protocol.state.character_money,
            money_after_buy + expected_price,
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x01010100), 0
        )
        self.assertEqual(self.protocol.state.weight, 0)
        sells = [
            record
            for record in self.ledger.entries()
            if record.source == "shop_sell"
        ]
        self.assertEqual(len(sells), 1)
        self.assertEqual(sells[0].item_code, 0x01010100)
        self.assertEqual(sells[0].item_head, 1234)
        self.assertEqual(sells[0].npc_name, "Guard")
        self.assertEqual(sells[0].value, expected_price)

    def test_shop_sell_rejections_and_money_sync(self):
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard",
                "guard.ini",
                shop_items=(0x04020100,),
            ),
            (0, 0, 0),
        )
        self.chat("npc Guard")
        self.chat("4")
        potion = self.item_info(0x04020100)
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_sell_shop_item(potion.to_bytes())
            ),
            [],
        )
        weapon = self.item_info(0x01010100)
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_sell_shop_item(weapon.to_bytes())
            ),
            [],
        )
        forged = bytearray(weapon.to_bytes())
        forged[64:68] = struct.pack("<i", 1)
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_sell_shop_item(bytes(forged))
            ),
            [],
        )
        self.protocol.state.character_money = 777
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_SAVETHROWMONEY, wparam=777
                )
            ),
            [],
        )
        self.assertEqual(self.protocol.state.character_money, 777)
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_SAVETHROWMONEY, wparam=1
                )
            ),
            [],
        )
        self.assertEqual(self.protocol.state.character_money, 777)

    def test_shop_potion_space(self):
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Guard", "guard.ini", shop_items=(0x04020100,)
            ),
            (0, 0, 0),
        )
        self.protocol.state.character_money = 1000
        self.protocol.state.weight_max = 1000
        self.protocol.state.potion_space = 2
        self.chat("npc Guard")
        self.chat("4")
        packet = self.buy(0x04020100, 2)
        self.assertEqual(self.protocol.handle_packet(packet), [packet])
        self.assertEqual(
            self.protocol.handle_packet(self.buy(0x04020100)), []
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04020100), 2
        )
        requirement = self.protocol.item_requirements.get(0x04020100)
        assert requirement is not None
        self.protocol.state.life = 0
        self.protocol.state.life_max = 100
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_USEITEM_CODE,
                    wparam=0x04020100,
                    lparam=9999,
                )
            ),
            [],
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04020100), 2
        )
        self.assertEqual(self.protocol.state.life, 0)
        replies = self.protocol.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_USEITEM_CODE, wparam=0x04020100
            )
        )
        self.assertEqual(
            p.unpack_command(replies[0]).code,
            p.SM_TRANSCODE_PARTY_POTION,
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04020100), 1
        )
        self.assertEqual(
            self.protocol.state.life,
            min(requirement.life_restore, 100),
        )
        self.assertEqual(
            self.protocol.state.weight, requirement.weight
        )

    def test_quest_consumes_purchased_potion(self):
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Buma", "buma.ini", shop_items=(0x04030100,)
            ),
            (0, 0, 0),
        )
        self.protocol.state.character_money = 1000
        self.protocol.state.weight_max = 1000
        self.protocol.state.potion_space = 5
        self.protocol.state.mana = 0
        self.protocol.state.mana_max = 100
        self.chat("npc Buma")
        self.chat("4")
        self.protocol.handle_packet(self.buy(0x04030100))
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04030100), 1
        )
        self.chat("3")
        self.chat("accept 2")
        replies = self.chat("complete 2")
        self.assertIn(b"Quest complete: Tonic for Buma", replies[0])
        self.assertIn(2, self.protocol.state.quests.completed)
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04030100), 0
        )
        self.assertEqual(self.protocol.state.mana, 30)
        self.assertEqual(self.protocol.state.character_money, 1005)

    def test_dialogue_quest_completion_applies_reward(self):
        self.protocol.state.world.spawn(
            NpcDefinition("Guard", "guard.ini"), (0, 0, 0)
        )
        self.protocol.state.world.spawn(
            NpcDefinition("Derik", "derik.ini"), (100, 0, 0)
        )
        self.protocol.state.object_serial = 77
        self.protocol.state.life = 10
        self.protocol.state.life_max = 100
        self.chat("npc Guard")
        self.chat("accept 1")
        self.protocol.state.world_position = (100, 0, 0)
        self.chat("npc Derik")
        replies = self.chat("complete 1")
        self.assertIn(b"Quest complete: A Word with Derik", replies[0])
        self.assertEqual(
            p.unpack_command(replies[1]).code,
            p.SM_TRANSCODE_PARTY_POTION,
        )
        self.assertEqual(self.protocol.state.character_money, 50)
        self.assertEqual(self.protocol.state.life, 60)


if __name__ == "__main__":
    unittest.main()
