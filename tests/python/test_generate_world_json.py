from __future__ import annotations

import contextlib
import io
import sys
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import generate_world_json  # noqa: E402

GAME_SERVER = (
    ROOT / "[project]" / "dist" / "server" / "GameServer"
)


class GenerateWorldJsonTests(unittest.TestCase):
    def test_real_fields_resolve_npcs_and_monsters(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(
            output
        ):
            catalog = generate_world_json.build_catalog(
                root=GAME_SERVER,
                field_names=("fore-3", "fore-2", "fore-1"),
            )
        fore = [entry for entry in catalog if entry.area == 2]
        self.assertEqual(len(fore), 76)
        self.assertTrue(all(not entry.global_scope for entry in fore))
        self.assertTrue(all(entry.model_name for entry in fore))

        stella = next(entry for entry in fore if entry.name == "스텔라")
        self.assertTrue(stella.fixed_position)
        self.assertEqual(
            stella.spawn_offset, (430482, 62464, -3560448)
        )
        self.assertEqual(stella.model_name, r"char\npc\stella\stella.INI")

        monsters = [entry for entry in fore if entry.monster]
        self.assertEqual(len(monsters), 75)
        self.assertTrue(all(entry.fixed_position for entry in monsters))
        counts = Counter(entry.name for entry in monsters)
        self.assertEqual(counts["HOPY"], 24)
        self.assertEqual(counts["HOPY KID"], 12)
        self.assertEqual(counts["Zzangpy"], 1)
        hopy = next(entry for entry in monsters if entry.name == "HOPY")
        self.assertEqual(hopy.model_name, r"char\monster\Hopy\hopy.INI")
        self.assertEqual(hopy.level, 4)
        self.assertEqual(hopy.life_max, 15)
        self.assertGreater(hopy.attack_power, 0)
        self.assertTrue(hopy.drop_groups)
        # Primeiro ponto ativo de fore-1.ase.spp: (3283, -13037) * fONE;
        # altura do chão no fore-1.smd (78875) menos 2*fONE do SetPosi.
        self.assertEqual(hopy.spawn_offset, (840448, 78363, -3337472))
        self.assertEqual(
            len({entry.spawn_offset for entry in monsters}), len(monsters)
        )

    def test_field_without_active_start_points_has_no_monsters(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(
            output
        ):
            catalog = generate_world_json.build_catalog(
                root=GAME_SERVER, field_names=("village-2",)
            )
        self.assertEqual(len(catalog), 36)
        self.assertTrue(all(not entry.monster for entry in catalog))
        self.assertTrue(all(entry.fixed_position for entry in catalog))

    def test_short_start_point_file_is_used(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(
            output
        ):
            catalog = generate_world_json.build_catalog(
                root=GAME_SERVER, field_names=("village-1",)
            )
        area = [entry for entry in catalog if entry.area == 9]
        self.assertEqual(len([e for e in area if not e.monster]), 15)
        self.assertGreater(len([e for e in area if e.monster]), 0)
        self.assertTrue(
            all(
                entry.fixed_position
                for entry in area
                if entry.monster
            )
        )

    def test_missing_files_are_reported_without_aborting(self):
        output = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(
            output
        ):
            catalog = generate_world_json.build_catalog(
                root=GAME_SERVER, field_names=("does-not-exist",)
            )
        self.assertEqual(catalog, ())
        self.assertIn("does-not-exist", output.getvalue())


if __name__ == "__main__":
    unittest.main()
