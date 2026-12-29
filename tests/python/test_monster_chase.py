"""A monster that walked up to the player must be able to hit."""
import unittest

from server.world import NpcDefinition, WorldState


class Tests(unittest.TestCase):
    def test_chasing_monster_ends_in_attack_range(self):
        for player in ((100_000, 3_000, 70_000), (-100_000, -3_000, -70_000), (90_001, 17, -33_333)):
            world = WorldState()
            world.spawn(
                NpcDefinition(
                    "Bug", "", monster=True, attack_power=5, attack_interval=2,
                    aggro_radius=1_000_000, move_speed=24_576, stop_distance=6_400,
                ),
                position=(0, 0, 0),
            )
            players = ((1, player),)
            for now in range(1, 60):
                world.tick_monsters(now, players)
            self.assertEqual(len(world.monster_attacks(60, players)), 1, player)


if __name__ == "__main__":
    unittest.main()
