import random
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.world import NpcDefinition, WorldSpawner, WorldState  # noqa: E402

MOB = NpcDefinition("Mob", "m.ini", monster=True, life_max=10)
OTHER = NpcDefinition("Other", "o.ini", monster=True, life_max=10)
PLAYERS = ((1, (1000, 0, 2000)),)


class WorldSpawnerTests(unittest.TestCase):
    def test_validation(self):
        with self.assertRaises(ValueError):
            WorldSpawner(interval_min=5, interval_max=1)
        with self.assertRaises(ValueError):
            WorldSpawner(batch=0)
        with self.assertRaises(ValueError):
            WorldSpawner(radius_min=10, radius_max=5)
        with self.assertRaises(ValueError):
            WorldSpawner(monsters=((MOB, -1),))
        empty = WorldSpawner()
        self.assertEqual(empty.total_weight(), 0)
        self.assertIsNone(empty.choose(random.Random(1)))

    def test_choose_is_weighted_and_deterministic(self):
        spawner = WorldSpawner(monsters=((MOB, 3), (OTHER, 1)))
        self.assertEqual(spawner.total_weight(), 4)
        first = random.Random(5)
        second = random.Random(5)
        picks = [spawner.choose(first) for _ in range(100)]
        self.assertEqual(
            picks, [spawner.choose(second) for _ in range(100)]
        )
        self.assertGreater(picks.count(MOB), picks.count(OTHER))
        self.assertEqual(set(picks), {MOB, OTHER})
        zero = WorldSpawner(monsters=((MOB, 0), (OTHER, 0)))
        self.assertIsNotNone(zero.choose(random.Random(1)))

    def test_tick_respects_interval_and_limit(self):
        world = WorldState()
        world.spawner = WorldSpawner(
            monsters=((MOB, 1),),
            limit_max=2,
            interval_min=5,
            interval_max=5,
            batch=1,
        )
        rng = random.Random(1)
        self.assertEqual(len(world.tick_spawner(100, PLAYERS, rng=rng)), 1)
        self.assertEqual(world.tick_spawner(104, PLAYERS, rng=rng), ())
        self.assertEqual(len(world.tick_spawner(105, PLAYERS, rng=rng)), 1)
        self.assertEqual(world.tick_spawner(110, PLAYERS, rng=rng), ())
        self.assertEqual(len(world.snapshot()), 2)
        serial = world.snapshot()[0].serial
        world.damage_monster(serial, 999)
        self.assertEqual(len(world.tick_spawner(115, PLAYERS, rng=rng)), 1)

    def test_tick_without_players_or_spawner(self):
        world = WorldState()
        self.assertEqual(world.tick_spawner(0, PLAYERS), ())
        world.spawner = WorldSpawner(monsters=((MOB, 1),))
        self.assertEqual(world.tick_spawner(0, ()), ())

    def test_batch_and_positions(self):
        world = WorldState()
        world.spawner = WorldSpawner(
            monsters=((MOB, 1),),
            limit_max=0,
            interval_min=0,
            interval_max=0,
            batch=3,
            radius_min=100,
            radius_max=100,
        )
        spawned = world.tick_spawner(0, PLAYERS, rng=random.Random(3))
        self.assertEqual(len(spawned), 3)
        for npc in spawned:
            self.assertEqual(npc.position[1], 0)
            distance = (
                (npc.position[0] - 1000) ** 2
                + (npc.position[2] - 2000) ** 2
            )
            self.assertLessEqual(distance, 2 * 100 * 100)
        self.assertEqual(len(world.tick_spawner(0, PLAYERS)), 3)

    def test_area_and_forget(self):
        world = WorldState()
        world.spawner = WorldSpawner(
            monsters=((MOB, 1),),
            interval_min=0,
            interval_max=0,
        )
        spawned = world.tick_spawner(0, PLAYERS, area=5)
        self.assertEqual(spawned[0].area, 5)
        world.forget_area(5)
        self.assertEqual(world.snapshot(), ())
        self.assertNotEqual(
            world.tick_spawner(0, PLAYERS, area=5), ()
        )
        world.clear()
        self.assertEqual(world.snapshot(), ())
        self.assertNotEqual(world.tick_spawner(0, PLAYERS), ())


if __name__ == "__main__":
    unittest.main()
