"""The monster sheet sent to the client carries its attack and defence."""
import struct
import unittest

from server.world import NpcDefinition, WorldState, pack_npc_player_info


class Tests(unittest.TestCase):
    def test_attack_and_defence_are_sent(self):
        npc = WorldState().spawn(
            NpcDefinition("Bug", "", monster=True, attack_power=15, defence=80),
            position=(0, 0, 0),
        )
        info = pack_npc_player_info(npc)[8:]
        self.assertEqual(struct.unpack_from("<2i", info, 216), (15, 15))
        self.assertEqual(struct.unpack_from("<i", info, 236), (80,))
        # without the enemy state the client neither animates nor sounds it
        self.assertEqual(struct.unpack_from("<i", info, 168), (1,))
