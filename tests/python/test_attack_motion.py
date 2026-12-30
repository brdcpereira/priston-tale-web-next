import random
import struct
import tempfile
import unittest
from pathlib import Path

from server.protocol import parse_play_data
from server.npc_info import parse_monster_inf
from server.session import level_gap_exp
from server.skill_damage import critical_hit, monster_takes, skill_damage
from server.protocol import parse_range_damage
from server.world import NpcDefinition, attack_motions, facing, monster_motions, motion_hit_delay, pack_attack_motion


class AttackMotionTest(unittest.TestCase):
    def test_reads_attack_motions_from_model(self) -> None:
        data = bytearray(396 + 512 * 172)
        for index, state in ((10, 0x50), (12, 0x100), (15, 0x100), (20, 0x120)):
            struct.pack_into("<I", data, 396 + index * 172, state)
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "char" / "Monster"
            folder.mkdir(parents=True)
            (folder / "Imp.inx").write_bytes(data)
            self.assertEqual(
                attack_motions("char\\monster\\imp.INI", Path(root)), (12, 15)
            )
            self.assertEqual(
                attack_motions("char\\monster\\imp.INI", Path(root), 0x120), (20,)
            )
            self.assertEqual(attack_motions("char\\none.ini", Path(root)), ())

    def test_motion_comes_from_the_model_or_its_second_file(self) -> None:
        own, other = bytearray(396 + 512 * 172), bytearray(396 + 512 * 172)
        struct.pack_into("<I", own, 396 + 30 * 172, 0x120)
        struct.pack_into("<I", other, 396 + 10 * 172, 0x120)
        linked = bytearray(396 + 512 * 172)
        linked[128:145] = b"char\\die.INI\0\0\0\0\0"
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "char"
            folder.mkdir()
            (folder / "own.inx").write_bytes(own)
            (folder / "die.inx").write_bytes(other)
            (folder / "linked.inx").write_bytes(linked)
            self.assertEqual(monster_motions("char\\own.ini", 0x120, Path(root)), ((30, 0),))
            self.assertEqual(
                monster_motions("char\\linked.ini", 0x120, Path(root)), ((10, 1 << 24),)
            )
            self.assertEqual(monster_motions("char\\none.ini", 0x120, Path(root)), ())

    def test_facing_matches_the_client_angles(self) -> None:
        for target, turn in (((0, 0, 9), 0), ((9, 0, 0), 1024), ((0, 0, -9), 2048)):
            self.assertEqual(facing((0, 0, 0), target), (0, turn, 0))
        self.assertEqual(facing((0, 0, 0), (-9, 0, 0)), (0, 3072, 0))

    def test_blow_lands_on_the_motion_event_frame(self) -> None:
        data = bytearray(396 + 512 * 172)
        struct.pack_into("<I", data, 396 + 10 * 172 + 20, 2800)
        with tempfile.TemporaryDirectory() as root:
            folder = Path(root) / "char"
            folder.mkdir()
            (folder / "own.inx").write_bytes(data)
            self.assertEqual(
                motion_hit_delay("char\\own.ini", 10, 0, Path(root)), 0.5
            )

    def test_stun_chance_comes_from_the_monster_file(self) -> None:
        head = '*속성 적\n*이름 "a"\n'
        for extra, percent in (("", 100), ("*스턴률 30\n", 30), ("*두목\n", 0)):
            definition = parse_monster_inf(head + extra)
            self.assertEqual(definition.stun_percent, percent)
            saved = NpcDefinition.from_dict(definition.to_dict())
            self.assertEqual(saved.stun_percent, percent)

    def test_mage_skills_use_the_original_formulas(self) -> None:
        rng = random.Random(1)
        # Meteo 1 with no bonuses: its own table, around only
        splash, main = skill_damage(0x80 | 1 << 8, 0, (0, 0), 0, rng)
        self.assertTrue(116 <= splash <= 146 and main == 0)
        # Fire Ball 10: the aimed one takes it all, the others 70%
        splash, main = skill_damage(0x84 | 10 << 8, 120, (0, 0), 100, rng)
        self.assertTrue(62 + 70 <= main <= 113 + 80)
        self.assertEqual(splash, main * 70 // 100)
        self.assertIsNone(skill_damage(0, 0, (0, 0), 1, rng))
        self.assertIsNone(skill_damage(0x80, 0, (0, 0), 1, rng))

    def test_area_packet_lists_every_target(self) -> None:
        data = bytearray(96 + 8 + 16)
        struct.pack_into("<2i", data, 0, len(data), 0x50322010)
        struct.pack_into("<i", data, 48, 0x80 | 1 << 8)
        struct.pack_into("<i", data, 92, 2)
        struct.pack_into("<2I", data, 96, 7, 9)
        parsed = parse_range_damage(bytes(data))
        self.assertEqual((parsed.targets, parsed.skill_code), ((7, 9), 0x180))

    def test_far_levels_give_less_experience(self) -> None:
        self.assertEqual(
            [level_gap_exp(100, gap) for gap in (0, -10, 11, -25, 40)],
            [100, 100, 85, 70, 55],
        )

    def test_monster_absorbs_and_resists(self) -> None:
        rng = random.Random(1)
        monster = NpcDefinition(
            name="a", model_name="m", level=10, life_max=1000,
            absorption=10, resist_fire=50,
        )
        self.assertEqual(monster_takes(100, monster, 50, None, rng), 90)
        self.assertEqual(monster_takes(100, monster, 50, "fire", rng), 45)
        # a higher monster loses at most a quarter of its life per blow
        self.assertTrue(125 <= monster_takes(9000, monster, 5, None, rng) <= 250)
        self.assertEqual(critical_hit(100, 0, 1, 1, rng), 100)
        self.assertIn(critical_hit(100, 70, 1, 1, random.Random(1)), (100, 170))

    def test_packet_carries_motion_index(self) -> None:
        packet = pack_attack_motion(7, 1, (10, 20, 30), (0, 90, 0), 12, 50, 99)
        size, _, count, _ = struct.unpack_from("<iiiI", packet)
        self.assertEqual((size, count), (len(packet), 1))
        parsed = parse_play_data(packet[16:-24])
        self.assertEqual([b.angle[3] for b in parsed.buffs], [12, 12])


if __name__ == "__main__":
    unittest.main()

