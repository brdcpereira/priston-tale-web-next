from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.config import ServerConfig
from server.drops import DropLedger
from server.inventory import InventoryState
from server.item_recovery import ItemRecoveryLog
from server.quest import QuestLog
from server.session import GameProtocol
from server.storage import GameStorage
from server.world import NpcDefinition


class QuestLogTests(unittest.TestCase):
    def test_accept_abandon_and_npc_completion(self):
        log = QuestLog()
        self.assertEqual([quest.quest_id for quest in log.available("Guard")], [1])
        self.assertIsNone(log.accept(1, "Buma"))
        quest = log.accept(1, "Guard")
        self.assertIsNotNone(quest)
        assert quest is not None
        self.assertEqual(quest.title, "A Word with Derik")
        self.assertEqual(log.available("Guard"), ())
        self.assertEqual([item.quest_id for item in log.active_quests()], [1])
        inventory = InventoryState()
        self.assertIsNone(log.complete(1, "Buma", inventory))
        self.assertIsNotNone(log.complete(1, "Derik", inventory))
        self.assertIn(1, log.completed)
        self.assertEqual(log.active_quests(), ())
        log.accept(2, "Buma")
        abandoned = log.abandon(2)
        self.assertIsNotNone(abandoned)
        assert abandoned is not None
        self.assertEqual(abandoned.quest_id, 2)
        self.assertIsNone(log.abandon(2))

    def test_item_requirement_is_consumed(self):
        log = QuestLog()
        inventory = InventoryState()
        inventory.apply_using_items(
            (p.UsingItem(0x04030100, (13, 0, 0, 0, 0, 0, 0, 0)),),
            "temp",
        )
        log.accept(2, "Buma")
        self.assertIsNone(log.complete(2, "Guard", inventory))
        self.assertEqual(inventory.count(), 1)
        self.assertIsNotNone(log.complete(2, "Buma", inventory))
        self.assertEqual(inventory.count(), 0)

    def test_required_quest_locks_available_until_completed(self):
        log = QuestLog()
        self.assertEqual(log.available("Derik"), ())
        self.assertIsNone(log.accept(3, "Derik"))
        log.accept(1, "Guard")
        log.complete(1, "Derik", InventoryState())
        self.assertEqual(
            [quest.quest_id for quest in log.available("Derik")], [3, 4]
        )
        self.assertIsNotNone(log.accept(3, "Derik"))

    def test_kill_quest_progress(self):
        log = QuestLog()
        log.accept(1, "Guard")
        log.complete(1, "Derik", InventoryState())
        self.assertIsNotNone(log.accept(4, "Derik"))
        self.assertEqual(log.progress(4), (0, 2))
        self.assertTrue(log.record_kill("Wild Buma"))
        self.assertEqual(log.progress(4), (1, 2))
        restored = QuestLog()
        restored.load_state(log.to_state())
        self.assertEqual(restored.progress(4), (1, 2))
        self.assertIsNone(log.complete(4, "Derik", InventoryState()))
        self.assertTrue(log.record_kill("wild buma"))
        self.assertFalse(log.record_kill("Guard"))
        self.assertIsNotNone(log.complete(4, "Derik", InventoryState()))
        self.assertEqual(log.progress(4), (0, 0))

    def test_state_roundtrip(self):
        log = QuestLog()
        log.accept(1, "Guard")
        log.complete(1, "Derik", InventoryState())
        log.accept(2, "Buma")
        restored = QuestLog()
        restored.load_state(log.to_state())
        self.assertEqual(sorted(restored.active), [2])
        self.assertEqual(restored.completed, {1})
        restored.load_state(
            {"active": [99, "bad"], "completed": [1, None]}
        )
        self.assertEqual(restored.active, {})
        self.assertEqual(restored.completed, {1})

    def test_storage_persists_quest_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = GameStorage(Path(tmp))
            state = {"active": [2], "completed": [1]}
            self.assertTrue(storage.save_quest_state("Hero", state))
            self.assertEqual(storage.load_quest_state("Hero"), state)
            self.assertTrue(storage.quest_path("Hero").is_file())
            self.assertIsNone(storage.load_quest_state("../bad"))
            storage.quest_path("Hero").write_text("not json", encoding="utf-8")
            self.assertIsNone(storage.load_quest_state("Hero"))


class QuestSessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.protocol = GameProtocol(
            ServerConfig(), GameStorage(Path(self._tmp.name))
        )
        self.protocol.state.authenticated = True
        self.guard = self.protocol.state.world.spawn(
            NpcDefinition("Guard", "guard.ini"), (0, 0, 0)
        )
        self.derik = self.protocol.state.world.spawn(
            NpcDefinition("Derik", "derik.ini"), (100, 0, 0)
        )
        self.protocol.state.object_serial = 77
        self.protocol.state.character = "Hero"
        self.protocol.state.life = 10
        self.protocol.state.life_max = 100

    def tearDown(self):
        self._tmp.cleanup()

    def chat(self, text):
        return self.protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, text)
        )

    def text(self, packet):
        return packet[12:].split(b"\x00", 1)[0]

    def test_chat_accept_and_complete_with_reward(self):
        replies = self.chat("quest accept 1")
        self.assertEqual(
            self.text(replies[0]), b"Quest accepted: A Word with Derik"
        )
        self.assertEqual(self.chat("quest complete 1")[0][12:].split(b"\x00", 1)[0], b"Quest cannot be completed here.")
        self.protocol.state.world_position = (100, 0, 0)
        replies = self.chat("quest complete 1")
        self.assertEqual(
            self.text(replies[0]),
            b"Quest complete: A Word with Derik (+50 gold)",
        )
        self.assertEqual(
            p.unpack_command(replies[1]).code,
            p.SM_TRANSCODE_PARTY_POTION,
        )
        self.assertEqual(self.protocol.state.character_money, 50)
        self.assertEqual(self.protocol.state.life, 60)
        self.assertIn(1, self.protocol.state.quests.completed)

    def test_quest_items_and_rewards_are_audited(self):
        ledger = DropLedger(Path(self._tmp.name) / "drops.jsonl")
        recovery = ItemRecoveryLog(Path(self._tmp.name) / "recovery.jsonl")
        self.protocol.drop_ledger = ledger
        self.protocol.recovery_log = recovery
        self.chat("quest accept 1")
        self.protocol.state.world_position = (100, 0, 0)
        self.chat("quest complete 1")
        self.chat("quest accept 3")
        self.protocol.state.shop_ledger.add(0x04020100, 1, 25)
        self.protocol.state.world_position = (0, 0, 0)
        self.chat("quest complete 3")
        provenance = [
            record for record in ledger.entries() if record.source == "quest"
        ]
        codes = {record.item_code for record in provenance}
        self.assertIn(0x05010000, codes)
        self.assertIn(0x04030100, codes)
        losses = [
            record
            for record in recovery.entries()
            if record.source == "quest"
        ]
        self.assertEqual(len(losses), 1)
        self.assertEqual(losses[0].item.code, 0x04020100)
        self.assertEqual(losses[0].item.count, 1)

    def test_quest_chain_and_item_reward(self):
        self.chat("quest accept 1")
        self.protocol.state.world_position = (100, 0, 0)
        self.chat("quest complete 1")
        replies = self.chat("quest accept 3")
        self.assertEqual(
            self.text(replies[0]),
            b"Quest accepted: Supplies for the Guard",
        )
        self.protocol.state.shop_ledger.add(0x04020100, 1, 25)
        self.protocol.state.world_position = (0, 0, 0)
        self.protocol.state.weight = 5
        replies = self.chat("quest complete 3")
        self.assertEqual(
            self.text(replies[0]),
            b"Quest complete: Supplies for the Guard (+40 gold)",
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04020100), 0
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04030100), 1
        )
        requirement = self.protocol.item_requirements.get(0x04030100)
        assert requirement is not None
        self.assertEqual(self.protocol.state.weight, 5)

    def test_quest_item_reward_respects_weight(self):
        self.chat("quest accept 1")
        self.protocol.state.world_position = (100, 0, 0)
        self.chat("quest complete 1")
        self.chat("quest accept 3")
        self.protocol.state.shop_ledger.add(0x04020100, 1, 25)
        self.protocol.state.world_position = (0, 0, 0)
        self.protocol.state.weight = 10
        self.protocol.state.weight_max = 9
        replies = self.chat("quest complete 3")
        self.assertEqual(
            self.text(replies[0]),
            b"Quest complete: Supplies for the Guard (+40 gold)",
        )
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04030100), 0
        )
        self.assertEqual(self.protocol.state.weight, 9)
        self.assertEqual(self.protocol.state.character_money, 90)

    def test_quest_progress_persists_immediately(self):
        self.chat("quest accept 1")
        self.assertEqual(
            self.protocol.storage.load_quest_state("Hero"),
            {"active": [1], "completed": [], "kills": {}},
        )
        self.protocol.state.world_position = (100, 0, 0)
        self.chat("quest complete 1")
        self.assertEqual(
            self.protocol.storage.load_quest_state("Hero"),
            {"active": [], "completed": [1], "kills": {}},
        )

    def test_list_shows_kill_progress(self):
        self.chat("quest accept 1")
        self.protocol.state.world_position = (100, 0, 0)
        self.chat("quest complete 1")
        self.chat("quest accept 4")
        self.assertIn(
            b"Buma Trouble (0/2)", self.text(self.chat("quest list")[0])
        )

    def test_list_and_usage(self):
        self.assertIn(b"A Word with Derik", self.text(self.chat("quest list")[0]))
        self.assertEqual(
            self.text(self.chat("quest accept")[0]),
            b"Usage: quest accept <id>",
        )
        self.protocol.state.world.clear()
        self.assertEqual(
            self.text(self.chat("quest accept 1")[0]),
            b"No NPC nearby.",
        )


if __name__ == "__main__":
    unittest.main()
