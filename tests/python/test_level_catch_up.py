"""Stuck experience turns into levels on the next character save."""
import struct
import unittest

from tests.python import test_premium_buffs as base
from server import protocol as p
from server.world import NpcDefinition


class LevelCatchUpTests(unittest.TestCase):
    setUp = base.PremiumBuffSessionTests.setUp
    tearDown = base.PremiumBuffSessionTests.tearDown

    def record(self, level, exp, next_exp):
        data = bytearray(p.build_record(size=16384, name="Hero", level=level))
        struct.pack_into("<i", data, p.CHAR_EXP_OFFSET, exp)
        struct.pack_into("<i", data, p.CHAR_NEXT_EXP_OFFSET, next_exp)
        return bytes(data)

    def test_only_pending_experience_levels(self):
        self.hub.npc_world.spawn(
            NpcDefinition("Npc", "n.ini"), (100, 0, 0), serial=500
        )
        catch_up = self.protocol._level_catch_up
        self.assertEqual(catch_up(self.record(6, 10, 29925)), [])
        self.assertEqual(catch_up(self.record(200, 100812100, 29925)), [])
        packets = catch_up(self.record(6, 100812100, 29925))
        self.assertEqual(len(packets), 50)
        size, code, lparam, wparam, sparam, _ = struct.unpack("<6i", packets[0])
        self.assertEqual((code, lparam, wparam), (p.SM_TRANSCODE_ADDEXP, 500, 0))
        self.assertEqual(sparam, 500 * 13 * 2002)

    def test_waits_for_a_nearby_entity(self):
        self.assertEqual(
            self.protocol._level_catch_up(self.record(6, 100812100, 29925)), []
        )


if __name__ == "__main__":
    unittest.main()
