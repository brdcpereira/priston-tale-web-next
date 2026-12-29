import unittest

from tests.python import test_premium_buffs as base
from server.world import NpcDefinition


class Tests(unittest.TestCase):
    setUp = base.PremiumBuffSessionTests.setUp
    tearDown = base.PremiumBuffSessionTests.tearDown
    attack_packet = base.PremiumBuffSessionTests.attack_packet

    def test_debounce_is_per_npc(self):
        world = self.hub.npc_world
        world.clear()
        for serial in (500, 501):
            npc = NpcDefinition("Npc", "n.ini", messages=("Hi",))
            world.spawn(npc, (12000, 0, 0), serial=serial)
        self.mono[0] += 2
        click = lambda s, n: self.protocol.handle_packet(self.attack_packet(s, n))
        self.assertTrue(click(500, 1))
        self.assertTrue(click(501, 2))
        self.assertEqual(click(501, 3), [])
