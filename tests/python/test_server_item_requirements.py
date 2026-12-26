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
from server.item_requirements import (
    DEFAULT_OPEN_ITEM_ROOT,
    FAMILY_PREFIXES,
    ItemRequirementCatalog,
    can_class_use_weapon,
    item_code_from_name,
    item_code_name,
)
from server.session import GameProtocol
from server.storage import GameStorage


def using_items_packet(code, items):
    data = bytearray(12 + len(items) * p.TRANS_USINGITEM_ENTRY_SIZE)
    struct.pack_into("<iii", data, 0, p.TRANS_USINGITEM_SIZE, code, len(items))
    offset = 12
    for item_code, performance in items:
        struct.pack_into("<I8h", data, offset, item_code, *performance)
        offset += p.TRANS_USINGITEM_ENTRY_SIZE
    return bytes(data)


class ItemRequirementCatalogTests(unittest.TestCase):
    def setUp(self):
        self.catalog = ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT)

    def test_code_names(self):
        self.assertEqual(item_code_name(0x01010100), "WA101")
        self.assertEqual(item_code_name(0x03050B00), "OR211")
        self.assertEqual(item_code_name(0x02350100), "OS101")
        self.assertIsNone(item_code_name(0x0B010000))

    def test_code_from_name(self):
        self.assertEqual(item_code_from_name("pl101"), 0x04020100)
        self.assertEqual(item_code_from_name(" SP179 "), 0x08014F00)
        self.assertEqual(item_code_from_name("da102"), 0x02010200)
        for family, prefix in FAMILY_PREFIXES.items():
            for index in (0, 1, 0x7F, 0xFF):
                code = (family << 16) | (index << 8)
                name = item_code_name(code)
                self.assertIsNotNone(name)
                self.assertEqual(item_code_from_name(name or ""), code)
        for invalid in ("", "PL", "ZZ101", "PL1XX", "PL256"):
            self.assertIsNone(item_code_from_name(invalid))

    def test_parse_requirement(self):
        requirement = self.catalog.get(0x03050B00)
        self.assertIsNotNone(requirement)
        assert requirement is not None
        self.assertEqual(requirement.code_name, "OR211")
        self.assertEqual(requirement.level, 25)
        armor = self.catalog.get(0x02011200)
        self.assertIsNotNone(armor)
        assert armor is not None
        self.assertEqual((armor.code_name, armor.level, armor.strength), ("DA118", 80, 180))
        axe = self.catalog.get(0x01010100)
        self.assertIsNotNone(axe)
        assert axe is not None
        self.assertEqual((axe.name, axe.price), ("Stone Axe", 60))
        self.assertIsNone(self.catalog.get(0x0B010000))

    def test_potion_effects(self):
        life = self.catalog.get(0x04020100)
        mana = self.catalog.get(0x04010100)
        stamina = self.catalog.get(0x04030100)
        self.assertIsNotNone(life)
        self.assertIsNotNone(mana)
        self.assertIsNotNone(stamina)
        assert life is not None and mana is not None and stamina is not None
        self.assertEqual(
            (life.life_restore, life.mana_restore, life.stamina_restore),
            (60, 0, 0),
        )
        self.assertEqual(
            (mana.life_restore, mana.mana_restore, mana.stamina_restore),
            (0, 60, 0),
        )
        self.assertEqual(
            (
                stamina.life_restore,
                stamina.mana_restore,
                stamina.stamina_restore,
            ),
            (0, 0, 60),
        )

    def test_check_level_and_class(self):
        self.assertEqual(self.catalog.check(0x03050B00, 25, 4), ())
        self.assertEqual(
            self.catalog.check(0x03050B00, 24, 4),
            ("level:25>24:0x03050b00",),
        )
        self.assertEqual(
            self.catalog.check(
                0x02011200,
                80,
                4,
                {"strength": 179, "talent": 80},
            ),
            ("strength:180>179:0x02011200",),
        )
        self.assertEqual(
            self.catalog.check(
                0x02011200,
                80,
                4,
                {"strength": 180, "talent": 80},
            ),
            (),
        )
        self.assertFalse(can_class_use_weapon(8, 0x010A0100))
        self.assertTrue(can_class_use_weapon(9, 0x010A0100))
        self.assertFalse(can_class_use_weapon(11, 0x01010100))
        self.assertIn(
            "class:8:0x010a0100",
            self.catalog.check(0x010A0100, 99, 8),
        )
        self.assertEqual(self.catalog.check(0x010A0100, 99, 9), ())


class SessionEquipmentRequirementTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.protocol = GameProtocol(
            ServerConfig(),
            GameStorage(Path(self._tmp.name)),
            item_requirements=ItemRequirementCatalog(DEFAULT_OPEN_ITEM_ROOT),
        )
        self.protocol.state.authenticated = True

    def tearDown(self):
        self._tmp.cleanup()

    def equip(self, code, position, *, level, job, stats=None):
        self.protocol.state.character_level = level
        self.protocol.state.character_job = job
        if stats is not None:
            self.protocol.state.character_stats = dict(stats)
        packet = using_items_packet(
            p.SM_TRANSCODE_INVEN_POSITION,
            ((code, (position, 1, 1, 1, 1, 1, 0, 0)),),
        )
        self.assertEqual(self.protocol.handle_packet(packet), [])

    def test_equipment_issues_follow_level_and_job(self):
        self.equip(0x03050B00, 5, level=24, job=4)
        self.assertEqual(
            self.protocol.state.equipment_issues,
            ("level:25>24:0x03050b00",),
        )
        self.equip(0x03050B00, 5, level=25, job=4)
        self.assertEqual(self.protocol.state.equipment_issues, ())
        self.equip(0x010A0100, 1, level=25, job=8)
        self.assertIn(
            "class:8:0x010a0100", self.protocol.state.equipment_issues
        )
        self.equip(0x010A0100, 1, level=25, job=9)
        self.assertFalse(
            any(
                issue.startswith("class:")
                for issue in self.protocol.state.equipment_issues
            )
        )
        self.equip(
            0x02011200,
            3,
            level=80,
            job=4,
            stats={"strength": 179, "talent": 80},
        )
        self.assertIn(
            "strength:180>179:0x02011200",
            self.protocol.state.equipment_issues,
        )
        self.equip(
            0x02011200,
            3,
            level=80,
            job=4,
            stats={"strength": 180, "talent": 80},
        )
        self.assertFalse(
            any(
                issue.startswith("strength:")
                for issue in self.protocol.state.equipment_issues
            )
        )

    def test_invalid_equipment_does_not_add_stats(self):
        self.equip(0x03050B00, 5, level=24, job=4)
        self.assertTrue(
            all(
                value == 0
                for value in self.protocol._equipment_stats().values()
            )
        )
        self.equip(0x03050B00, 5, level=25, job=4)
        self.assertTrue(
            any(
                value > 0
                for value in self.protocol._equipment_stats().values()
            )
        )

    def test_potion_use_emits_effect_and_updates_vitals(self):
        self.protocol.state.object_serial = 77
        self.protocol.state.life = 10
        self.protocol.state.life_max = 100
        self.equip(0x04020100, 11, level=1, job=4)
        replies = self.protocol.handle_packet(
            p.pack_command(p.SM_TRANSCODE_USEITEM_CODE, wparam=0x04020100)
        )
        self.assertEqual(len(replies), 1)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_PARTY_POTION)
        self.assertEqual(
            (command.wparam, command.lparam, command.sparam, command.eparam),
            (60, 0, 0, 77),
        )
        self.assertEqual(self.protocol.state.life, 70)
        self.assertEqual(self.protocol.state.consumed_item_code, 0x04020100)
        self.protocol.state.mana = 10
        self.protocol.state.mana_max = 50
        self.equip(0x04010100, 12, level=1, job=4)
        command = p.unpack_command(
            self.protocol.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_USEITEM_CODE, wparam=0x04010100
                )
            )[0]
        )
        self.assertEqual((command.wparam, command.lparam), (0, 40))
        self.assertEqual(self.protocol.state.mana, 50)
        self.protocol.state.stamina = 45
        self.protocol.state.stamina_max = 50
        self.equip(0x04030100, 13, level=1, job=4)
        command = p.unpack_command(
            self.protocol.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_USEITEM_CODE, wparam=0x04030100
                )
            )[0]
        )
        self.assertEqual((command.wparam, command.sparam), (0, 5))
        self.assertEqual(self.protocol.state.stamina, 50)


if __name__ == "__main__":
    unittest.main()
