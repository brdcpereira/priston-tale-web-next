"""Tests for Skill system."""
from __future__ import annotations

import tempfile
import unittest

from server.admin import AdminPolicy
from server.config import ServerConfig
from server.session import GameProtocol
from server.skill_ledger import SkillLedger, SkillLedgerStore
from server.skills import (
    MAX_POINTS_PER_SKILL,
    MAX_SKILL_TIER,
    SkillDefinition,
    get_skill,
    register_skill,
)
from server.storage import GameStorage


class SkillDefinitionTests(unittest.TestCase):
    def test_register_and_get(self):
        skill = SkillDefinition(
            code=0x99990001,
            name="Test Skill",
            tier=2,
            level_required=10,
            sp_cost=3,
            cooldown_seconds=5,
            max_rank=5,
            damage_multiplier=1.5,
            description="A test skill",
        )
        register_skill(skill)
        got = get_skill(0x99990001)
        self.assertIsNotNone(got)
        self.assertEqual(got.name, "Test Skill")
        self.assertEqual(got.tier, 2)

    def test_invalid_tier(self):
        with self.assertRaises(ValueError):
            SkillDefinition(
                code=0x99990002,
                name="Bad",
                tier=99,
            )


class SkillLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.store = SkillLedgerStore(self.tmp)

    def test_learn_skill(self):
        ledger = self.store.get_or_create("Hero")
        ledger.add_skill_points(10)
        skill = SkillDefinition(
            code=0x10000001,
            name="TestSlash",
            tier=1,
            level_required=1,
            sp_cost=3,
            max_rank=10,
        )
        register_skill(skill)
        result = ledger.learn(0x10000001, character_level=50)
        self.assertTrue(result)
        self.assertEqual(ledger.skill_rank(0x10000001), 1)
        self.assertEqual(ledger.skill_points, 7)

    def test_cannot_learn_insufficient_points(self):
        ledger = self.store.get_or_create("Hero")
        skill = SkillDefinition(
            code=0x10000002,
            name="Expensive",
            tier=1,
            level_required=1,
            sp_cost=100,
            max_rank=10,
        )
        register_skill(skill)
        result = ledger.learn(0x10000002, character_level=50)
        self.assertFalse(result)

    def test_max_rank(self):
        ledger = self.store.get_or_create("Hero")
        ledger.add_skill_points(100)
        skill = SkillDefinition(
            code=0x10000003,
            name="MaxRank",
            tier=1,
            level_required=1,
            sp_cost=1,
            max_rank=1,
        )
        register_skill(skill)
        self.assertTrue(ledger.learn(0x10000003, character_level=50))
        self.assertFalse(ledger.learn(0x10000003, character_level=50))

    def test_cooldown(self):
        ledger = self.store.get_or_create("Hero")
        skill = SkillDefinition(
            code=0x10000004,
            name="Cooldown",
            tier=1,
            level_required=1,
            sp_cost=1,
            cooldown_seconds=10,
            max_rank=10,
        )
        register_skill(skill)
        ledger.add_skill_points(5)
        ledger.learn(0x10000004, character_level=50)
        now = 1000
        self.assertTrue(ledger.use_skill(0x10000004, now))
        self.assertFalse(ledger.use_skill(0x10000004, now + 5))
        self.assertTrue(ledger.use_skill(0x10000004, now + 10))


class SkillBudgetTests(unittest.TestCase):
    def test_top_up_level_budget_regular_and_tier5(self):
        ledger = SkillLedger(character="Budget")
        ledger.top_up_level_budget(1)
        self.assertEqual(ledger.skill_points, 0)
        ledger.top_up_level_budget(20)
        self.assertEqual(ledger.skill_points, 6)
        # Manual grants above the level budget are preserved.
        ledger.add_skill_points(5)
        ledger.top_up_level_budget(20)
        self.assertEqual(ledger.skill_points, 11)
        self.assertTrue(ledger.learn(0x01010101, 20))
        self.assertEqual(ledger.skill_points, 10)
        ledger.top_up_level_budget(20)
        self.assertEqual(ledger.skill_points, 10)
        ledger.top_up_level_budget(30)
        self.assertEqual(ledger.skill_points, 10)
        self.assertEqual(ledger.tier5_points, 0)
        ledger.top_up_level_budget(100)
        self.assertEqual(ledger.skill_points, 45)
        self.assertEqual(ledger.tier5_points, 21)
        self.assertTrue(ledger.learn(0x01010501, 100))
        self.assertEqual(ledger.tier5_points, 1)
        ledger.top_up_level_budget(100)
        self.assertEqual(ledger.tier5_points, 1)


class SkillCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.storage = GameStorage(self.tmp)
        self.policy = AdminPolicy.from_dict({
            "admins": [
                {"account": "ADMIN", "character": "GMHero", "ip": "127.0.0.1", "level": 5},
            ]
        })

    def _make_protocol(self):
        protocol = GameProtocol(
            config=ServerConfig(),
            storage=self.storage,
            admin_policy=self.policy,
            remote_ip="127.0.0.1",
        )
        protocol.state.account = "ADMIN"
        protocol.state.character = "GMHero"
        protocol.state.object_serial = 1
        protocol.state.character_level = 50
        protocol.state.authenticated = True
        protocol.state.in_world = True
        return protocol

    def test_skills_empty(self):
        protocol = self._make_protocol()
        result = protocol._handle_chat_command(b"/skills")
        self.assertIsNotNone(result)
        text = result[0][12:].split(b"\x00")[0].decode("utf-8", "replace")
        self.assertIn("Skills:", text)

    def test_skill_info(self):
        protocol = self._make_protocol()
        skill = SkillDefinition(
            code=0x10000005,
            name="CmdTest",
            tier=1,
            level_required=1,
            sp_cost=1,
            max_rank=10,
        )
        register_skill(skill)
        result = protocol._handle_chat_command(b"/skill 0x10000005")
        self.assertIsNotNone(result)
        text = result[0][12:].split(b"\x00")[0].decode("utf-8", "replace")
        self.assertIn("CmdTest", text)

    def test_learnskill(self):
        protocol = self._make_protocol()
        skill = SkillDefinition(
            code=0x10000006,
            name="LearnTest",
            tier=1,
            level_required=1,
            sp_cost=1,
            max_rank=10,
        )
        register_skill(skill)
        protocol.skill_ledger_store.get_or_create("GMHero").add_skill_points(5)
        result = protocol._handle_chat_command(b"/learnskill 0x10000006")
        self.assertIsNotNone(result)
        text = result[0][12:].split(b"\x00")[0].decode("utf-8", "replace")
        self.assertIn("Learned", text)


if __name__ == "__main__":
    unittest.main()