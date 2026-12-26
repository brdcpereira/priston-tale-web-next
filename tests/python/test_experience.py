from __future__ import annotations

import contextlib
import io
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.experience import (  # noqa: E402
    DEFAULT_LEVEL_TABLE,
    ExperienceTable,
    main,
    parse_level_table,
    table_row,
)

HAVE_TABLE = DEFAULT_LEVEL_TABLE.exists()


class LevelTableParseTests(unittest.TestCase):
    def test_parse_ignores_comments_and_blank_lines(self):
        text = "0,// 1\n1000,// 2\n\n2500,\n// fim\n"
        self.assertEqual(parse_level_table(text), (0, 1000, 2500))

    def test_empty_table_raises(self):
        with self.assertRaises(ValueError):
            parse_level_table("// nada aqui\n")


class TableRowTests(unittest.TestCase):
    def test_maps_five_levels_per_row(self):
        expected = {
            1: 1,
            5: 1,
            6: 2,
            10: 2,
            11: 3,
            200: 40,
            201: 41,
            995: 199,
            996: 200,
            1000: 200,
            1001: 200,
            0: 1,
            -3: 1,
        }
        for level, row in expected.items():
            self.assertEqual(table_row(level), row, level)


class ExperienceTableTests(unittest.TestCase):
    def test_required_uses_mapped_row(self):
        table = ExperienceTable(range(201))
        self.assertEqual(table.required(1), 0)
        self.assertEqual(table.required(5), 0)
        self.assertEqual(table.required(6), 1)
        self.assertEqual(table.required(10), 1)
        self.assertEqual(table.required(11), 2)
        self.assertEqual(table.required(1000), 199)
        self.assertEqual(table.required(1001), 199)

    def test_empty_rows_raise(self):
        with self.assertRaises(ValueError):
            ExperienceTable(())

    @unittest.skipUnless(HAVE_TABLE, "LevelTable.h ausente")
    def test_real_level_table(self):
        table = ExperienceTable.load()
        self.assertEqual(len(table.rows), 201)
        self.assertEqual(table.rows[0], 0)
        self.assertEqual(table.rows[-1], 166436406392728)
        self.assertEqual(table.required(1000), 157015477728989)
        values = [table.required(level) for level in range(1, 1001)]
        self.assertEqual(values, sorted(values))
        self.assertEqual(table.required(1), 0)

    @unittest.skipUnless(HAVE_TABLE, "LevelTable.h ausente")
    def test_main(self):
        buffer = io.StringIO()
        with contextlib.redirect_stdout(buffer):
            self.assertEqual(main(["1000"]), 0)
        self.assertIn(
            "level=1000 row=200 exp=157015477728989",
            buffer.getvalue(),
        )
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(main([]), 2)


if __name__ == "__main__":
    unittest.main()
