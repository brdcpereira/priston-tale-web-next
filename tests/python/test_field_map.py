import tempfile
import unittest
from pathlib import Path

from server.field_map import (
    FIELD_NAMES,
    field_area,
    field_files,
    field_name,
    map_name,
    read_field_names,
)

ROOT = Path(__file__).resolve().parents[2]
FIELD_CPP = ROOT / "[project]" / "src" / "field.cpp"


class FieldMapTests(unittest.TestCase):
    def test_table_matches_field_cpp(self):
        self.assertEqual(read_field_names(FIELD_CPP), FIELD_NAMES)
        self.assertEqual(len(FIELD_NAMES), 94)

    def test_known_areas(self):
        self.assertEqual(field_area("village-2"), 3)
        self.assertEqual(field_area("VILLAGE-1"), 9)
        self.assertEqual(field_area("sod-1"), 30)
        self.assertEqual(field_area("mine-1"), 72)
        self.assertEqual(field_area("72"), 72)
        self.assertEqual(field_area(72), 72)
        self.assertEqual(field_name(3), "village-2")
        self.assertEqual(field_name(30), "sod-1")
        for area in (0, 3, 72, len(FIELD_NAMES) - 1):
            self.assertEqual(field_area(FIELD_NAMES[area]), area)
            self.assertEqual(field_area(area), area)

    def test_paths_and_map_name(self):
        self.assertEqual(map_name(r"Mine\mine-1.ASE"), "mine-1")
        self.assertEqual(map_name("village-2.ase.spm"), "village-2")
        self.assertEqual(map_name("Boss.ASE.spp"), "Boss")
        self.assertEqual(map_name("fore-3"), "fore-3")
        self.assertEqual(field_area("Field/village-2.ase.spc"), 3)
        self.assertEqual(field_area(r"Sod\sod-2.ASE.spp"), 73)

    def test_unknown(self):
        self.assertIsNone(field_area("nope"))
        self.assertIsNone(field_area(-1))
        self.assertIsNone(field_area(len(FIELD_NAMES)))
        self.assertIsNone(field_area(True))
        self.assertIsNone(field_name(-1))
        self.assertIsNone(field_name(len(FIELD_NAMES)))

    def test_field_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self.assertEqual(field_files(root, 3), {})
            field = root / "Field"
            field.mkdir()
            (field / "Village-2.ase.spc").write_bytes(b"")
            (field / "village-2.ASE.spm").write_bytes(b"")
            (field / "village-2.ase.spp").write_bytes(b"")
            (field / "o_village-2.ase.spc").write_bytes(b"")
            (field / "village-2.ase.ase").write_bytes(b"")
            files = field_files(root, 3)
            self.assertEqual(sorted(files), ["spc", "spm", "spp"])
            self.assertEqual(files["spc"].name, "Village-2.ase.spc")
            self.assertEqual(files["spm"].name, "village-2.ASE.spm")
            self.assertEqual(files["spp"].name, "village-2.ase.spp")
            self.assertEqual(field_files(root, len(FIELD_NAMES)), {})


if __name__ == "__main__":
    unittest.main()
