from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.drops import DropGroup  # noqa: E402
from server.npc_info import (  # noqa: E402
    decode_inf,
    load_monster_inf,
    load_npc_script,
    parse_inf_entries,
    parse_monster_inf,
    parse_npc_script,
    tokenize_inf_line,
)

BEE_DOG = (
    ROOT
    / "[project]"
    / "dist"
    / "server"
    / "GameServer"
    / "Monster"
    / "22_BeeDog.inf"
)
NPC_DIR = ROOT / "[project]" / "dist" / "server" / "GameServer" / "NPC"
SMITH = NPC_DIR / "ricarden-equip2.NPC"
WAREHOUSE = NPC_DIR / "yura-warehouse.npc"

SAMPLE = "\r\n".join(
    [
        "// comentário",
        "*속성\t\t적",
        r'*모양파일		"char\monster\Monbeedog\Monbeedog.ini"',
        '*이름\t\t"비독"',
        '*Name\t\t"Bee Dog"',
        "*레벨\t\t22",
        "*생명력\t\t250",
        "*공격력\t\t15 20 // faixa",
        "*방어력\t\t95",
        "*공격범위\t\t110",
        "*시야\t\t360",
        "*이동속도\t\t3",
        "*경험치\t\t2556",
        "",
    ]
)


class TokenizeInfLineTests(unittest.TestCase):
    def test_keeps_backslashes_and_spaces_inside_quotes(self):
        self.assertEqual(
            tokenize_inf_line(r'*Name	"Bee Dog" 10'),
            ["*Name", "Bee Dog", "10"],
        )

    def test_strips_inline_comment_only_outside_quotes(self):
        self.assertEqual(
            tokenize_inf_line('*Nome "a // b" // fim'),
            ["*Nome", "a // b"],
        )

    def test_empty_line(self):
        self.assertEqual(tokenize_inf_line("   "), [])


class ParseInfEntriesTests(unittest.TestCase):
    def test_groups_repeated_keys_in_order(self):
        entries = parse_inf_entries(
            "\n".join(
                [
                    "// ignorado",
                    "*아이템\t100\tma201",
                    "*아이템\t200\tpm101",
                    "*레벨\t7",
                    "linha sem chave",
                ]
            )
        )
        self.assertEqual(
            entries["아이템"], [["100", "ma201"], ["200", "pm101"]]
        )
        self.assertEqual(entries["레벨"], [["7"]])
        self.assertNotIn("ignorado", entries)


class ParseMonsterInfTests(unittest.TestCase):
    def test_full_sample(self):
        npc = parse_monster_inf(SAMPLE)
        self.assertEqual(npc.name, "Bee Dog")
        self.assertEqual(
            npc.model_name, r"char\monster\Monbeedog\Monbeedog.ini"
        )
        self.assertTrue(npc.monster)
        self.assertEqual(npc.level, 22)
        self.assertEqual(npc.life_max, 250)
        self.assertEqual(npc.attack_power, 20)
        self.assertEqual(npc.defence, 95)
        self.assertEqual(npc.stop_distance, 110)
        self.assertEqual(npc.aggro_radius, 360)
        self.assertEqual(npc.move_speed, 3)
        self.assertEqual(npc.exp_reward, 2556)
        self.assertEqual(npc.attack_interval, 0)
        self.assertEqual(npc.drops, ())

    def test_falls_back_to_korean_name(self):
        npc = parse_monster_inf('*이름\t"부마"\n*모양파일\t"buma.ini"')
        self.assertEqual(npc.name, "부마")

    def test_defaults_when_fields_are_missing(self):
        npc = parse_monster_inf("")
        self.assertEqual(npc.name, "Monster")
        self.assertEqual(npc.model_name, "")
        self.assertTrue(npc.monster)
        self.assertEqual(npc.level, 1)
        self.assertEqual(npc.life_max, 100)
        self.assertEqual(npc.attack_power, 0)

    def test_non_monster_kind(self):
        npc = parse_monster_inf('*속성\tNPC\n*이름\t"Guarda"')
        self.assertFalse(npc.monster)

    def test_ignores_invalid_numbers(self):
        npc = parse_monster_inf(
            "*레벨\tabc\n*공격력\tx 30 2\n*생명력\t-5"
        )
        self.assertEqual(npc.level, 1)
        self.assertEqual(npc.attack_power, 30)
        self.assertEqual(npc.life_max, -5)

    def test_first_value_wins_for_single_fields(self):
        npc = parse_monster_inf("*레벨\t7\n*레벨\t9")
        self.assertEqual(npc.level, 7)

    def test_optional_respawn_time_key(self):
        self.assertEqual(parse_monster_inf("").respawn_seconds, 0)
        npc = parse_monster_inf("*리스폰시간\t30\n*레벨\t7")
        self.assertEqual(npc.respawn_seconds, 30)
        english = parse_monster_inf("*RespawnTime\t45")
        self.assertEqual(english.respawn_seconds, 45)
        clamped = parse_monster_inf("*리젠시간\t-5")
        self.assertEqual(clamped.respawn_seconds, 0)

    def test_parses_drop_groups(self):
        npc = parse_monster_inf(
            "\n".join(
                [
                    "*아이템\t3500\t돈\t600\t340",
                    "*아이템\t10000\tpl101\tpl102\tpl101\tzz999",
                    "*아이템\t20000\tpl101",
                    "*아이템\tx\tpl101",
                ]
            )
        )
        self.assertEqual(
            npc.drop_groups,
            (
                DropGroup(
                    chance=3500, money_min=340, money_max=600
                ),
                DropGroup(
                    chance=10000,
                    items=(0x04020100, 0x04020200),
                ),
                DropGroup(chance=10000, items=(0x04020100,)),
            ),
        )


class LoadMonsterInfTests(unittest.TestCase):
    def test_decodes_cp949(self):
        text = '*이름\t"부마"\n*레벨\t4'
        self.assertEqual(decode_inf(text.encode("cp949")), text)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "buma.inf"
            path.write_bytes(text.encode("cp949"))
            npc = load_monster_inf(path)
        self.assertEqual(npc.name, "부마")
        self.assertEqual(npc.level, 4)

    def test_explicit_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "buma.inf"
            path.write_bytes('*이름\t"부마"'.encode("cp949"))
            npc = load_monster_inf(path, encoding="cp949")
        self.assertEqual(npc.name, "부마")

    @unittest.skipUnless(BEE_DOG.exists(), "BeeDog.inf ausente")
    def test_real_bee_dog(self):
        npc = load_monster_inf(BEE_DOG)
        self.assertEqual(npc.name, "Bee Dog")
        self.assertTrue(npc.monster)
        self.assertEqual(npc.level, 22)
        self.assertEqual(npc.life_max, 250)
        self.assertEqual(npc.attack_power, 20)
        self.assertEqual(npc.defence, 95)
        self.assertEqual(npc.stop_distance, 110)
        self.assertEqual(npc.aggro_radius, 360)
        self.assertEqual(npc.move_speed, 3)
        self.assertEqual(npc.exp_reward, 2556)
        self.assertGreaterEqual(len(npc.drop_groups), 2)
        self.assertEqual(
            npc.drop_groups[0],
            DropGroup(chance=3500, money_min=340, money_max=600),
        )
        self.assertEqual(npc.drop_groups[1].chance, 10000)
        self.assertEqual(npc.drop_groups[1].items[0], 0x04020100)
        self.assertEqual(
            len(npc.drop_groups[1].items),
            len(set(npc.drop_groups[1].items)),
        )


class ParseNpcScriptTests(unittest.TestCase):
    SAMPLE = "\r\n".join(
        [
            "*속성\t\tNPC",
            r'*모양파일		"char\npc\TN-004\TN-004.ini"',
            '*이름\t\t"대장장이 거스"',
            '*Name\t\t""',
            "*레벨\t\t100",
            "*무기판매\twa101 wa102\t없음",
            "*방어구판매\tda102",
            "*잡화판매\tPL101 se102 wa101",
            "*아이템보관",
            "",
        ]
    )

    def test_parses_shop_and_warehouse(self):
        npc = parse_npc_script(self.SAMPLE)
        self.assertEqual(npc.name, "대장장이 거스")
        self.assertEqual(npc.model_name, r"char\npc\TN-004\TN-004.ini")
        self.assertFalse(npc.monster)
        self.assertEqual(npc.level, 100)
        self.assertTrue(npc.warehouse)
        self.assertEqual(
            npc.shop_items,
            (
                0x01010100,
                0x01010200,
                0x02010200,
                0x04020100,
                0x03070200,
            ),
        )

    def test_defaults_without_fields(self):
        npc = parse_npc_script("")
        self.assertEqual(npc.name, "NPC")
        self.assertFalse(npc.monster)
        self.assertFalse(npc.warehouse)
        self.assertEqual(npc.shop_items, ())

    @unittest.skipUnless(SMITH.exists(), "ricarden-equip2.NPC ausente")
    def test_real_smith(self):
        npc = load_npc_script(SMITH)
        self.assertEqual(npc.name, "대장장이 거스")
        self.assertFalse(npc.warehouse)
        self.assertTrue(npc.shop_items)
        self.assertEqual(npc.shop_items[0], 0x01010100)

    @unittest.skipUnless(WAREHOUSE.exists(), "yura-warehouse.npc ausente")
    def test_real_warehouse(self):
        npc = load_npc_script(WAREHOUSE)
        self.assertEqual(npc.name, "창고지기 워렌트")
        self.assertEqual(npc.level, 100)
        self.assertTrue(npc.warehouse)
        self.assertEqual(npc.shop_items, ())


if __name__ == "__main__":
    unittest.main()
