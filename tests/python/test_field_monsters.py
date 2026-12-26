import random
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.field_monsters import (  # noqa: E402
    MonsterCatalog,
    load_field_monsters,
)

FIELD_DIR = ROOT / "[project]" / "dist" / "server" / "GameServer" / "Field"
MONSTER_DIR = (
    ROOT / "[project]" / "dist" / "server" / "GameServer" / "Monster"
)
SPM_FILE = FIELD_DIR / "mine-1.ASE.spm"

DRAGON_INF = "\r\n".join(
    [
        "*속성\t\t적",
        '*모양파일\t\t"char\\monster\\Dragon\\dragon.ini"',
        '*이름\t\t\t"드래곤"',
        '*Name\t\t\t"Dragon"',
        "*레벨\t\t\t10",
        "*생명력\t\t100",
        "*경험치\t\t50",
        "",
    ]
)

GOBLIN_INF = "\r\n".join(
    [
        "*속성\t\t적",
        '*모양파일\t\t"char\\monster\\Goblin\\goblin.ini"',
        '*이름\t\t\t"고블린"',
        "*레벨\t\t\t5",
        "*생명력\t\t30",
        "",
    ]
)

SPM_TEXT = "\r\n".join(
    [
        "*최대동시출현수\t\t10",
        "*출현간격\t\t5\t15",
        "*출현수\t\t1",
        '*출연자\t\t"드래곤"\t3',
        '*출연자\t\t"고블린"\t1',
        '*출연자\t\t"없는 몬스터"\t2',
        '*출연자두목\t\t"드래곤"\t"고블린"\t2\t3 8',
        "",
    ]
)


class FieldMonstersTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.monsters = self.root / "Monster"
        self.monsters.mkdir()
        (self.monsters / "01_Dragon.inf").write_text(
            DRAGON_INF, encoding="cp949"
        )
        (self.monsters / "02_Goblin.inf").write_text(
            GOBLIN_INF, encoding="cp949"
        )
        (self.monsters / "notes.txt").write_text("x")
        self.spm = self.root / "test.spm"
        self.spm.write_bytes(SPM_TEXT.encode("cp949"))

    def tearDown(self):
        self._tmp.cleanup()

    def test_catalog_indexes_korean_and_english_names(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        self.assertEqual(len(catalog), 3)
        dragon = catalog.get("드래곤")
        assert dragon is not None
        self.assertEqual(dragon.name, "Dragon")
        self.assertIs(catalog.get("dragon"), dragon)
        self.assertIs(catalog.get("DRAGON"), dragon)
        self.assertIsNone(catalog.get("missing"))
        self.assertEqual(
            len(MonsterCatalog.from_directory(self.root / "none")),
            0,
        )

    def test_load_field_monsters(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        self.assertEqual(plan.spawn.limit_max, 10)
        self.assertEqual(
            (plan.spawn.interval_min, plan.spawn.interval_max), (5, 15)
        )
        self.assertEqual(plan.spawn.spawn_count, 1)
        self.assertEqual(len(plan.monsters), 3)
        self.assertEqual(
            [entry.name for entry in plan.monsters],
            ["드래곤", "고블린", "없는 몬스터"],
        )
        self.assertIsNone(plan.monsters[2].definition)
        self.assertEqual(plan.missing, ("없는 몬스터",))
        self.assertEqual(plan.total_frequency, 4)
        self.assertEqual(len(plan.leaders), 1)
        leader = plan.leaders[0]
        self.assertEqual(leader.name, "드래곤")
        self.assertIsNotNone(leader.definition)
        self.assertIsNotNone(leader.escort_definition)
        self.assertEqual(leader.escort_count, 2)
        self.assertEqual(leader.hours, (3, 8))

    def test_choose_is_weighted_and_deterministic(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        first = random.Random(7)
        second = random.Random(7)

        def picks(rng):
            results = []
            for _ in range(20):
                choice = plan.choose(rng)
                assert choice is not None
                results.append(choice.name)
            return results

        sequence = picks(first)
        self.assertEqual(sequence, picks(second))
        self.assertTrue(set(sequence) <= {"Dragon", "고블린"})
        self.assertGreater(sequence.count("Dragon"), sequence.count("Goblin"))
        empty = load_field_monsters(
            self.spm, MonsterCatalog()
        )
        self.assertIsNone(empty.choose(random.Random(1)))

    def test_counts(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        counts = dict(
            (definition.name, count)
            for definition, count in plan.counts()
        )
        self.assertEqual(sum(counts.values()), 10)
        self.assertEqual(counts, {"Dragon": 8, "고블린": 2})
        single = plan.counts(1)
        self.assertEqual(len(single), 1)
        self.assertEqual(single[0][0].name, "Dragon")
        self.assertEqual(sum(count for _d, count in plan.counts(3)), 3)

    def test_map_respawn_time_overrides_spawn_definitions(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        timed = replace(
            plan, spawn=replace(plan.spawn, respawn_seconds=45)
        )
        positions = ((1000, 200, 3000), (5000, 400, 7000))
        definitions = timed.spawn_definitions(positions=positions)
        self.assertTrue(definitions)
        self.assertTrue(
            all(entry.respawn_seconds == 45 for entry in definitions)
        )
        ring = timed.spawn_definitions()
        self.assertTrue(all(entry.respawn_seconds == 45 for entry in ring))

    def test_spawn_definitions(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        definitions = plan.spawn_definitions()
        self.assertEqual(len(definitions), 13)
        self.assertTrue(
            all(entry.respawn_seconds == 0 for entry in definitions)
        )
        offsets = [entry.spawn_offset for entry in definitions]
        self.assertEqual(len(set(offsets)), len(offsets))
        self.assertTrue(all(offset != (0, 0, 0) for offset in offsets))
        self.assertTrue(
            all(not entry.global_scope for entry in definitions)
        )
        names = [entry.name for entry in definitions]
        self.assertEqual(names.count("Dragon"), 9)
        self.assertEqual(names.count("고블린"), 4)

    def test_spawn_definitions_at_start_points(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        positions = (
            (1000, 200, 3000),
            (5000, 400, 7000),
            (-2000, 600, -9000),
            (11000, 800, 13000),
        )
        definitions = plan.spawn_definitions(positions=positions)
        self.assertEqual(len(definitions), 7)  # 4 regulares + líder + 2 escoltas
        self.assertTrue(all(entry.fixed_position for entry in definitions))
        self.assertTrue(all(not entry.global_scope for entry in definitions))
        self.assertEqual(
            [entry.spawn_offset for entry in definitions[:4]], list(positions)
        )
        # Quinto no mesmo ponto: offset ptItemSettingPosi[0] * 4 * fONE.
        self.assertEqual(
            definitions[4].spawn_offset,
            (1000, 200, 3000 - 24 * 4 * 256),
        )
        self.assertEqual(plan.spawn_definitions(positions=()), ())

        zero_limit = replace(
            plan, spawn=replace(plan.spawn, spawn_count=0)
        )
        expanded = zero_limit.spawn_definitions(positions=positions[:2])
        # OpenLimit padrão do C++ é 3 por ponto: 2 pontos * 3 = 6 regulares.
        self.assertEqual(len(expanded), 6 + 3)
        self.assertEqual(expanded[1].spawn_offset, positions[1])
        self.assertEqual(
            expanded[2].spawn_offset,
            (positions[0][0], positions[0][1], positions[0][2] - 24576),
        )

    def test_to_spawner(self):
        catalog = MonsterCatalog.from_directory(self.monsters)
        plan = load_field_monsters(self.spm, catalog)
        spawner = plan.to_spawner()
        self.assertEqual(spawner.limit_max, 10)
        self.assertEqual(
            (spawner.interval_min, spawner.interval_max), (5, 15)
        )
        self.assertEqual(spawner.batch, 1)
        self.assertEqual(spawner.total_weight(), 5)
        self.assertEqual(
            sorted(
                definition.name
                for definition, _weight in spawner.monsters
            ),
            ["Dragon", "Dragon", "고블린"],
        )

    def test_real_spm_file(self):
        catalog = MonsterCatalog.from_directory(MONSTER_DIR)
        plan = load_field_monsters(SPM_FILE, catalog)
        self.assertEqual(plan.spawn.limit_max, 120)
        self.assertEqual(len(plan.monsters), 8)
        self.assertEqual(len(plan.leaders), 1)
        self.assertEqual(
            sum(count for _definition, count in plan.counts()), 120
        )
        self.assertIsInstance(plan.missing, tuple)
        self.assertEqual(len(plan.spawn_definitions()), 124)


if __name__ == "__main__":
    unittest.main()
