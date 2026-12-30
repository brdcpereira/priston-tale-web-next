import random
import struct
import unittest
from types import SimpleNamespace

from server.skill_damage import (
    attack_skill,
    buffed,
    cast_buff,
    resist_part,
    resisted,
    skill_allowed,
    skill_damage,
    skill_element,
    Strike,
)
from server import protocol as p
from server.world import NpcDefinition
from tests.python import test_server_session as session_tests


def code(skill: int, rank: int = 1, param: int = 0) -> int:
    return skill | rank << 8 | param << 12


def strike(skill_code: int, **given):
    values = dict(
        attack=(100, 100), weapon=(30, 60), spirit=80,
        character_level=100, rng=random.Random(1),
    )
    values.update(given)
    return attack_skill(skill_code, 100, 20, **values)


def area(skill_code: int, **given):
    values = dict(attack=(100, 100), targets=1)
    values.update(given)
    return skill_damage(skill_code, 80, (30, 60), 100, random.Random(1), **values)


class SkillDamageTest(unittest.TestCase):
    def test_each_class_uses_its_original_numbers(self) -> None:
        self.assertEqual(strike(code(0x23), job=1), Strike(113, 20))  # Raving +13%
        self.assertEqual(strike(code(0x13), job=4), Strike(100, 35))  # Critical Hit
        self.assertEqual(area(code(0x16), job=4), (120, 0))  # Tornado +20%
        self.assertEqual(area(code(0x50, 10), job=6), (290, 0))  # Sword of Justice
        self.assertEqual(area(code(0xE6), job=5), (180, 180))  # Galaxy Coup
        self.assertEqual(area(code(0x02), job=2)[0], area(code(0x02), job=2)[1])
        self.assertEqual(strike(code(0xA5, 10), job=9), Strike(520, 20))  # Storm
        self.assertEqual(area(code(0x99), job=9), (155, 155))  # Beat Up
        self.assertEqual(strike(code(0xC7), job=11), Strike(113, 25))  # Twister Kick
        low, high = 7 + 80 // 8 + 30, 20 + 80 // 6 + 60  # Dark Bolt
        self.assertTrue(low <= strike(code(0xB3), job=10).power <= high)
        holy = strike(code(0x72), job=8)
        self.assertTrue(10 + 10 + 10 <= holy.power <= 22 + 13 + 20)
        self.assertEqual(holy.critical, 0)

    def test_what_must_not_land(self) -> None:
        self.assertIsNone(strike(code(0x23), job=7))  # another class's skill
        self.assertIsNone(strike(code(0x71), job=8))  # Healing
        self.assertIsNone(strike(0x23))  # no rank
        self.assertIsNone(area(code(0x27), job=1))  # Roar only stuns
        self.assertIsNone(area(code(0x2F), job=1, targets=7))
        self.assertIsNone(area(code(0x9F), job=9, targets=7))
        self.assertFalse(skill_allowed(code(0x2D), 58))
        self.assertTrue(skill_allowed(code(0x2D), 59))
        # a code the server does not list stays the weapon blow
        self.assertEqual(strike(code(0xC0)), Strike(100, 20))

    def test_buffs_feed_the_formulas_until_they_run_out(self) -> None:
        buffs: dict = {}
        self.assertIsNone(strike(code(0x46), job=3, buffs=buffs))
        cast_buff(buffs, code(0x46), 0, 3, 0.0)  # Falcon
        self.assertTrue(10 <= strike(code(0x46), job=3, buffs=buffs).power <= 36)
        self.assertIsNone(strike(code(0x46), job=3, buffs=buffs, now=60.0))
        cast_buff(buffs, code(0xDB), 0, 4, 0.0)  # Amplified +30%
        self.assertEqual(buffed(Strike(100, 0), buffs, 0, 4, 1.0).power, 130)
        cast_buff(buffs, code(0x2E), 0, 7, 0.0)  # not a magician's buff
        self.assertNotIn(0x2E, buffs)

    def test_element_and_share_of_resistance(self) -> None:
        self.assertEqual(skill_element(code(0x84)), "fire")
        self.assertIsNone(skill_element(code(0x4B)))
        self.assertEqual(skill_element(code(0x4B), around=True), "fire")
        self.assertEqual(skill_element(code(0x15), around=True), "ice")
        monster = SimpleNamespace(resist_fire=50)
        self.assertEqual(resisted(200, monster, "fire", resist_part(0x80, 200)), 150)
        fire = strike(code(0x68), job=5)
        self.assertEqual(fire.power, 100 + fire.part + 33)

    def test_hostile_codes_never_raise(self) -> None:
        rng = random.Random(0)
        buffs: dict = {}
        for skill in range(256):
            for rank in range(16):
                for param in (0, 1, 15):
                    value = code(skill, rank, param)
                    weapon = (rng.randint(0, 32767), rng.randint(0, 32767))
                    cast_buff(buffs, value, rng.randint(-5, 500), 0, 0.0)
                    one = strike(value, weapon=weapon, buffs=buffs)
                    if one is not None:
                        buffed(one, buffs, value, 0, 0.0)
                    area(value, targets=rng.randint(0, 42), buffs=buffs)
                    skill_element(value, True)


class SkillPacketTest(session_tests.GameProtocolTestBase):
    """The packets reach the formulas through the session."""

    def setUp(self) -> None:
        super().setUp()
        state = self.protocol.state
        state.authenticated = True
        state.object_serial = 77
        state.character_level = 100
        state.character_job = 2  # Mechanician
        state.world.spawn(
            NpcDefinition("Mob", "m.ini", monster=True, life_max=5000, level=100),
            (0, 0, 0),
            serial=6,
        )

    def life(self) -> int:
        return self.protocol.state.world.get(6).life

    def test_buff_then_strike_then_area(self) -> None:
        spark = bytearray(session_tests.attack_damage_packet(77, 6, 5, 5))
        struct.pack_into("<i", spark, 52, code(0x0B))
        self.protocol.handle_packet(bytes(spark))
        self.assertEqual(self.life(), 5000)  # no Spark Shield running
        self.protocol.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_PROCESS_SKILL2, wparam=code(0x0B), sparam=1
            )
        )
        spark = bytearray(session_tests.attack_damage_packet(77, 6, 5, 5))
        struct.pack_into("<i", spark, 52, code(0x0B))
        self.protocol.handle_packet(bytes(spark))
        self.assertTrue(5000 - 24 <= self.life() <= 5000 - 9)  # 30% of Spark 1

        before = self.life()
        area = bytearray(100)  # Grand Smash is single; Spark is the area one
        struct.pack_into("<2i", area, 0, 100, p.SM_TRANSCODE_RANGE_DAMAGE)
        struct.pack_into("<I", area, 8, 77)
        struct.pack_into("<iIi", area, 48, code(0x08), 10**9, 10**9)
        struct.pack_into("<i", area, 92, 1)
        struct.pack_into("<I", area, 96, 6)
        self.protocol.handle_packet(bytes(area))
        self.assertTrue(before - 102 <= self.life() <= before - 50)


if __name__ == "__main__":
    unittest.main()
