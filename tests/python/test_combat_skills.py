"""Tests for combat with Force Orb and Skill damage bonuses."""
from __future__ import annotations

import tempfile
import unittest

from server.admin import AdminPolicy
from server.config import ServerConfig
from server.force_orb import ForceOrbLedger
from server.session import GameProtocol
from server.skill_ledger import SkillLedgerStore
from server.skills import (
    SkillDefinition,
    get_skill,
    register_skill,
)
from server.storage import GameStorage


class CombatBonusTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.storage = GameStorage(self.tmp)
        self.policy = AdminPolicy.from_dict({
            "admins": [
                {"account": "ADMIN", "character": "GMHero", "ip": "127.0.0.1", "level": 5},
            ]
        })
        self.orb_ledger = ForceOrbLedger(self.tmp)
        self.skill_store = SkillLedgerStore(self.tmp)

    def _make_protocol(self):
        protocol = GameProtocol(
            config=ServerConfig(),
            storage=self.storage,
            admin_policy=self.policy,
            force_orb_ledger=self.orb_ledger,
            skill_ledger_store=self.skill_store,
            remote_ip="127.0.0.1",
        )
        protocol.state.account = "ADMIN"
        protocol.state.character = "GMHero"
        protocol.state.object_serial = 1
        protocol.state.character_level = 50
        protocol.state.authenticated = True
        protocol.state.in_world = True
        protocol.state.world_position = (0, 0, 0)
        return protocol

    def test_force_orb_damage_bonus(self):
        protocol = self._make_protocol()
        # Activate force orb
        protocol.force_orb_ledger.set_or_create("GMHero", seconds=3600)
        damage = protocol._apply_attack_bonuses(100)
        # Force orb adds 25%: 100 * 1.25 = 125
        self.assertEqual(damage, 125)

    def test_skill_damage_bonus(self):
        protocol = self._make_protocol()
        # Register a skill with 2.0 multiplier
        skill = SkillDefinition(
            code=0x20000001,
            name="PowerSlash",
            tier=1,
            level_required=1,
            sp_cost=1,
            damage_multiplier=2.0,
            max_rank=10,
        )
        register_skill(skill)
        # Learn skill rank 5
        ledger = self.skill_store.get_or_create("GMHero")
        ledger.add_skill_points(10)
        ledger.learn(0x20000001, character_level=50)
        ledger.skills[0x20000001].rank = 5
        self.skill_store.save(ledger)

        damage = protocol._apply_attack_bonuses(100)
        # Skill bonus: (2.0 - 1.0) * 5 / 10 = 0.5, so 100 * 1.5 = 150
        self.assertEqual(damage, 150)

    def test_combined_bonuses(self):
        protocol = self._make_protocol()
        # Force orb + skill
        protocol.force_orb_ledger.set_or_create("GMHero", seconds=3600)
        skill = SkillDefinition(
            code=0x20000002,
            name="MegaSlash",
            tier=1,
            level_required=1,
            sp_cost=1,
            damage_multiplier=2.0,
            max_rank=10,
        )
        register_skill(skill)
        ledger = self.skill_store.get_or_create("GMHero")
        ledger.add_skill_points(10)
        ledger.learn(0x20000002, character_level=50)
        ledger.skills[0x20000002].rank = 10
        self.skill_store.save(ledger)

        damage = protocol._apply_attack_bonuses(100)
        # Force orb: 100 * 1.25 = 125
        # Skill rank 10: (2.0 - 1.0) * 10 / 10 = 1.0, so 125 * 2.0 = 250
        self.assertEqual(damage, 250)

    def test_no_bonus_without_orb_or_skills(self):
        protocol = self._make_protocol()
        damage = protocol._apply_attack_bonuses(100)
        self.assertEqual(damage, 100)


if __name__ == "__main__":
    unittest.main()