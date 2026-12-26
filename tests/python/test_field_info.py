from __future__ import annotations

import struct
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.field_info import (  # noqa: E402
    FIXED_NPC_MAX,
    FIXED_NPC_SIZE,
    START_POINT_MAX,
    START_POINT_SIZE,
    load_fixed_npcs,
    load_monster_spawn_config,
    load_start_points,
    parse_fixed_npcs,
    parse_monster_spawn_text,
    parse_start_points,
)

FIELD_DIR = ROOT / "[project]" / "dist" / "server" / "GameServer" / "Field"
SPM_FILE = FIELD_DIR / "mine-1.ASE.spm"
SPP_FILE = FIELD_DIR / "dun-1.ase.spp"
SPC_FILE = FIELD_DIR / "village-2.ase.spc"
SPC_SINGLE_FILE = FIELD_DIR / "fore-1.ase.spc"

SPM_SAMPLE = "\r\n".join(
    [
        "// comentário",
        "*최대동시출현수\t\t50",
        "*출현간격\t\t5\t30",
        "*출현수\t\t2",
        '*출연자\t\t"언데드 마이너"\t15',
        '*출연자\t\t"마인 고렘"\t 5',
        '*출연자두목\t"툴라"\t"씰 크래셔"\t3\t3 8 13',
        "",
    ]
)


class MonsterSpawnTests(unittest.TestCase):
    def test_parse_sample(self):
        config = parse_monster_spawn_text(SPM_SAMPLE)
        self.assertEqual(config.limit_max, 50)
        self.assertEqual(config.interval_min, 5)
        self.assertEqual(config.interval_max, 30)
        self.assertEqual(config.spawn_count, 2)
        self.assertEqual(config.respawn_seconds, 0)
        self.assertEqual(
            [(entry.name, entry.frequency) for entry in config.monsters],
            [("언데드 마이너", 15), ("마인 고렘", 5)],
        )
        leader = config.leaders[0]
        self.assertEqual(leader.name, "툴라")
        self.assertEqual(leader.escort, "씰 크래셔")
        self.assertEqual(leader.escort_count, 3)
        self.assertEqual(leader.hours, (3, 8, 13))

    def test_defaults_and_invalid_numbers(self):
        config = parse_monster_spawn_text(
            "*출현간격\t7\n*출현수\tx\n*출연자\t\"Só nome\"\n"
        )
        self.assertEqual(config.interval_min, 7)
        self.assertEqual(config.interval_max, 7)
        self.assertEqual(config.spawn_count, 0)
        self.assertEqual(config.respawn_seconds, 0)
        self.assertEqual(config.monsters, ())
        timed = parse_monster_spawn_text(
            "*리스폰시간\t120\n*RespawnTime\t30"
        )
        self.assertEqual(timed.respawn_seconds, 30)
        self.assertEqual(
            parse_monster_spawn_text("*리스폰시간\t-4").respawn_seconds,
            0,
        )

    @unittest.skipUnless(SPM_FILE.exists(), "mine-1.ASE.spm ausente")
    def test_real_mine_spawn_file(self):
        config = load_monster_spawn_config(SPM_FILE)
        self.assertEqual(config.limit_max, 120)
        self.assertEqual((config.interval_min, config.interval_max), (5, 30))
        self.assertEqual(config.spawn_count, 2)
        self.assertEqual(len(config.monsters), 8)
        self.assertEqual(sum(m.frequency for m in config.monsters), 100)
        self.assertEqual(config.leaders[0].name, "툴라")
        self.assertEqual(config.leaders[0].escort_count, 3)


class StartPointTests(unittest.TestCase):
    def make_data(self, entries):
        data = bytearray(START_POINT_MAX * START_POINT_SIZE)
        for index, (state, x, z) in entries.items():
            struct.pack_into("<3i", data, index * START_POINT_SIZE, state, x, z)
        return bytes(data)

    def test_active_points_only(self):
        data = self.make_data(
            {0: (1, 100, -200), 5: (2, -300, 400), 199: (1, 7, 8)}
        )
        points = parse_start_points(data)
        self.assertEqual(
            [(p.state, p.x, p.z) for p in points],
            [(1, 100, -200), (2, -300, 400), (1, 7, 8)],
        )

    def test_short_file_raises_only_without_full_record(self):
        with self.assertRaises(ValueError):
            parse_start_points(b"\x00" * 11)
        partial = self.make_data({0: (1, 10, 20), 1: (0, 0, 0), 2: (2, 30, 40)})
        points = parse_start_points(partial[: START_POINT_SIZE * 2])
        self.assertEqual(
            [(p.state, p.x, p.z) for p in points], [(1, 10, 20)]
        )

    @unittest.skipUnless(SPP_FILE.exists(), "dun-1.ase.spp ausente")
    def test_real_start_points(self):
        points = load_start_points(SPP_FILE)
        self.assertTrue(points)
        self.assertTrue(all(point.state for point in points))

    @unittest.skipUnless(
        (FIELD_DIR / "village-1.ase.spp").exists(),
        "village-1.ase.spp ausente",
    )
    def test_real_short_start_point_file(self):
        points = load_start_points(FIELD_DIR / "village-1.ase.spp")
        self.assertEqual(len(points), 19)
        self.assertTrue(all(point.state for point in points))


class FixedNpcTests(unittest.TestCase):
    def make_data(self, records):
        data = bytearray(FIXED_NPC_MAX * FIXED_NPC_SIZE)
        for index, values in records.items():
            offset = index * FIXED_NPC_SIZE
            struct.pack_into("<2i", data, offset, FIXED_NPC_SIZE, 0x48470070)
            data[offset + 8 : offset + 8 + len(values["name"])] = values[
                "name"
            ].encode("cp949")
            data[
                offset + 40 : offset + 40 + len(values["model"])
            ] = values["model"].encode("ascii")
            data[
                offset + 104 : offset + 104 + len(values["script"])
            ] = values["script"].encode("ascii")
            if "char_info" in values:
                struct.pack_into(
                    "<i",
                    data,
                    offset + 8 + 188,
                    values["char_info"].get("strength", 0),
                )
                struct.pack_into(
                    "<I",
                    data,
                    offset + 8 + 156,
                    values["char_info"].get("model_code2", 0),
                )
                data[offset + 8 + 400 : offset + 8 + 404] = values[
                    "char_info"
                ].get("temp", b"\x00" * 4)
            struct.pack_into("<I", data, offset + 472, values["serial"])
            struct.pack_into("<3i", data, offset + 476, *values["position"])
            struct.pack_into("<3i", data, offset + 488, *values["angle"])
            struct.pack_into("<i", data, offset + 500, values["state"])
        return bytes(data)

    def test_parses_active_records_and_skips_empty(self):
        data = self.make_data(
            {
                0: {
                    "name": "대장장이",
                    "model": r"char\npc\TN-005\TN-005.INI",
                    "script": r"GameServer\npc\Stella.npc",
                    "serial": 0x1234,
                    "position": (1, 2, 3),
                    "angle": (4, 5, 6),
                    "state": 0,
                    "char_info": {
                        "strength": 321,
                        "model_code2": 0x1234,
                        "temp": b"ABCD",
                    },
                },
                7: {
                    "name": "Guarda",
                    "model": r"char\npc\TN-006\TN-006.INI",
                    "script": r"GameServer\npc\guard.npc",
                    "serial": 0x5678,
                    "position": (-10, 0, 20),
                    "angle": (0, 90, 0),
                    "state": 1,
                },
            }
        )
        npcs = parse_fixed_npcs(data)
        self.assertEqual(len(npcs), 2)
        first, second = npcs
        self.assertEqual(first.name, "대장장이")
        self.assertEqual(first.model_name, r"char\npc\TN-005\TN-005.INI")
        self.assertEqual(first.script, r"GameServer\npc\Stella.npc")
        self.assertEqual(first.serial, 0x1234)
        self.assertEqual(first.position, (1, 2, 3))
        self.assertEqual(first.angle, (4, 5, 6))
        self.assertEqual(first.state, 0)
        self.assertEqual(len(first.char_info), 464)
        self.assertEqual(
            struct.unpack_from("<i", first.char_info, 188)[0], 321
        )
        self.assertEqual(
            struct.unpack_from("<I", first.char_info, 156)[0], 0x1234
        )
        self.assertEqual(first.char_info[400:404], b"ABCD")
        self.assertEqual(second.name, "Guarda")
        self.assertEqual(second.position, (-10, 0, 20))
        self.assertEqual(second.state, 1)

    def test_short_file_raises(self):
        with self.assertRaises(ValueError):
            parse_fixed_npcs(b"\x00" * FIXED_NPC_SIZE)

    @unittest.skipUnless(SPC_FILE.exists(), "village-2.ase.spc ausente")
    def test_real_village_npcs(self):
        npcs = load_fixed_npcs(SPC_FILE)
        self.assertEqual(len(npcs), 36)
        first = npcs[0]
        self.assertEqual(first.name, "대장장이 거스")
        self.assertEqual(first.script, r"GameServer\npc\ricarden-equip2.NPC")
        self.assertEqual(
            first.position, (-254481, 45936, -4441006)
        )
        self.assertEqual(len(first.char_info), 464)
        self.assertEqual(
            struct.unpack_from("<I", first.char_info, 180)[0], 8
        )
        self.assertEqual(
            struct.unpack_from("<i", first.char_info, 184)[0], 100
        )

    @unittest.skipUnless(SPC_SINGLE_FILE.exists(), "fore-1.ase.spc ausente")
    def test_real_single_npc(self):
        npcs = load_fixed_npcs(SPC_SINGLE_FILE)
        self.assertEqual(len(npcs), 1)
        self.assertEqual(
            npcs[0].model_name, r"CHAR\NPC\TN-005\TN-005.INI"
        )


if __name__ == "__main__":
    unittest.main()
