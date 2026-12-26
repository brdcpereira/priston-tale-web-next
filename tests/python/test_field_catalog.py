from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.field_catalog import (  # noqa: E402
    PlacedNpc,
    load_field_npcs,
    merge_fixed_npc,
    placed_definitions,
    resolve_script,
)
from server.field_info import FixedNpc  # noqa: E402
from server.world import NpcDefinition  # noqa: E402

GAME_SERVER = ROOT / "[project]" / "dist" / "server" / "GameServer"
VILLAGE = GAME_SERVER / "Field" / "village-2.ase.spc"


def fixed_npc(**overrides):
    values = {
        "name": "대장장이 거스",
        "model_name": r"char\npc\TN-004\TN-004.ini",
        "script": r"GameServer\npc\ricarden-equip2.NPC",
        "serial": 1,
        "position": (10, 20, 30),
        "angle": (0, 90, 0),
        "state": 0,
    }
    values.update(overrides)
    return FixedNpc(**values)


class ResolveScriptTests(unittest.TestCase):
    def test_case_insensitive_resolution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "npc").mkdir()
            script = root / "npc" / "Stella.npc"
            script.write_text("*이름\t\"Stella\"", encoding="cp949")
            self.assertEqual(
                resolve_script(root, r"GameServer\NPC\stella.NPC"),
                script,
            )
            self.assertEqual(resolve_script(root, "NPC/Stella.npc"), script)

    def test_rejects_traversal_absolute_and_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "npc").mkdir()
            (root / "npc" / "a.npc").write_text("x", encoding="utf-8")
            self.assertIsNone(resolve_script(root, r"GameServer\..\a.npc"))
            self.assertIsNone(resolve_script(root, "/etc/passwd"))
            self.assertIsNone(resolve_script(root, r"GameServer\npc\missing.npc"))
            self.assertIsNone(resolve_script(root, ""))


class MergeFixedNpcTests(unittest.TestCase):
    def test_fallback_without_script(self):
        definition = merge_fixed_npc(fixed_npc(name="Guarda"), None)
        self.assertEqual(definition.name, "Guarda")
        self.assertEqual(definition.model_name, r"char\npc\TN-004\TN-004.ini")
        self.assertEqual(definition.shop_items, ())
        self.assertFalse(definition.warehouse)

    def test_script_fields_win_and_model_falls_back(self):
        script = NpcDefinition(
            "NPC",
            "",
            level=100,
            shop_items=(0x01010100,),
            warehouse=True,
        )
        template = b"\x01" * 464
        definition = merge_fixed_npc(
            fixed_npc(char_info=template), script
        )
        self.assertEqual(definition.name, "대장장이 거스")
        self.assertEqual(definition.model_name, r"char\npc\TN-004\TN-004.ini")
        self.assertEqual(definition.level, 100)
        self.assertEqual(definition.shop_items, (0x01010100,))
        self.assertTrue(definition.warehouse)
        self.assertEqual(definition.char_info, template)
        fallback = merge_fixed_npc(
            fixed_npc(char_info=template), None
        )
        self.assertEqual(fallback.char_info, template)


class LoadFieldNpcsTests(unittest.TestCase):
    def test_placed_definitions_use_absolute_positions(self):
        placed = [
            PlacedNpc(
                NpcDefinition(
                    "Smith", "s.ini", shop_items=(1,), warehouse=True
                ),
                (5, 6, 7),
                (0, 90, 0),
            )
        ]
        definitions = placed_definitions(placed)
        self.assertEqual(len(definitions), 1)
        definition = definitions[0]
        self.assertTrue(definition.fixed_position)
        self.assertEqual(definition.spawn_offset, (5, 6, 7))
        self.assertEqual(definition.angle, (0, 90, 0))
        self.assertEqual(definition.area, 0)
        self.assertEqual(definition.shop_items, (1,))
        self.assertTrue(definition.warehouse)
        tagged = placed_definitions(placed, area=3)
        self.assertEqual(tagged[0].area, 3)
        self.assertFalse(definition.global_scope)
        self.assertFalse(tagged[0].global_scope)

    @unittest.skipUnless(VILLAGE.exists(), "village-2.ase.spc ausente")
    def test_real_village(self):
        npcs = load_field_npcs(VILLAGE, GAME_SERVER)
        self.assertEqual(len(npcs), 36)
        first = npcs[0]
        self.assertEqual(first.definition.name, "대장장이 거스")
        self.assertEqual(first.position, (-254481, 45936, -4441006))
        self.assertEqual(first.definition.shop_items[0], 0x01010100)
        warehouses = [
            npc for npc in npcs if npc.definition.warehouse
        ]
        self.assertEqual(len(warehouses), 1)
        self.assertEqual(warehouses[0].definition.name, "창고지기 아렌트")
        self.assertEqual(
            len([npc for npc in npcs if npc.definition.shop_items]), 5
        )


if __name__ == "__main__":
    unittest.main()
