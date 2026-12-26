from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from tools.config_to_json import (  # noqa: E402
    convert_paths,
    infer_value,
    key_doc,
    main,
    parse_config,
    read_text,
    tokenize,
)


class ParseConfigTests(unittest.TestCase):
    def test_tokenize_keeps_backslashes_and_quotes(self):
        raw = r'"char\monster\Buma\buma.ini" 10 "a b"'
        self.assertEqual(
            tokenize(raw),
            [r"char\monster\Buma\buma.ini", "10", "a b"],
        )

    def test_infer_value(self):
        self.assertEqual(infer_value("10"), 10)
        self.assertEqual(infer_value("-3"), -3)
        self.assertEqual(infer_value("1.5"), 1.5)
        self.assertEqual(infer_value("007"), "007")
        self.assertEqual(infer_value("Neutral"), "Neutral")

    def test_parse_star_keys_sections_and_comments(self):
        text = "\n".join(
            [
                "// cabeçalho",
                "*MODE\t\tSERVER",
                r'*모양파일 "x\y.ini"',
                r'*모양파일 "z.ini"',
                "",
                "[Sec]",
                "Name = Hero",
                "linha solta",
                "*OFFLINE_MODE",
            ]
        )
        parsed = parse_config(text)
        self.assertEqual(len(parsed.entries), 5)
        first, second, third, fourth, fifth = parsed.entries
        self.assertEqual(first["name"], "MODE")
        self.assertEqual(first["canonical"], "mode")
        self.assertEqual(first["values"], ["SERVER"])
        self.assertEqual(first["comments"], ["cabeçalho"])
        self.assertEqual(second["values"], [r"x\y.ini"])
        self.assertEqual(third["values"], ["z.ini"])
        self.assertEqual(fourth["section"], "Sec")
        self.assertEqual(fourth["key"], "Name")
        self.assertEqual(fourth["values"], ["Hero"])
        self.assertEqual(fifth["values"], [])
        self.assertEqual(parsed.sections, ["Sec"])
        self.assertEqual(
            parsed.loose_lines, [{"line": 8, "text": "linha solta"}]
        )

    def test_key_doc(self):
        self.assertEqual(key_doc("생명력")[0], "life")
        self.assertEqual(key_doc("offline_mode")[0], "offline_mode")
        self.assertEqual(key_doc("SEM_DOC"), (None, None))

    def test_read_text_detects_korean_encoding(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "a.ini"
            path.write_bytes("*이름 teste\n".encode("euc-kr"))
            text, encoding = read_text(path)
        self.assertEqual(text, "*이름 teste\n")
        self.assertIn(encoding, ("cp949", "euc-kr"))


class ConvertPathsTests(unittest.TestCase):
    def test_converts_tree_and_builds_index_and_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            source.mkdir()
            (source / "a.ini").write_text(
                "*생명력 10\n*UNKNOWN_KEY 1 2\n", encoding="utf-8"
            )
            (source / "b.npc").write_bytes(
                '*이름 "테스트"\n'.encode("cp949")
            )
            (source / "ignored.txt").write_text("x", encoding="utf-8")
            output = root / "out"
            result = convert_paths([source], output)
            self.assertTrue((output / "a.ini.json").is_file())
            self.assertTrue((output / "b.npc.json").is_file())
            self.assertFalse((output / "ignored.txt.json").exists())
            self.assertTrue((output / "index.json").is_file())
            self.assertTrue((output / "schema.json").is_file())
            document = json.loads(
                (output / "a.ini.json").read_text(encoding="utf-8")
            )
            self.assertEqual(document["format"], "ini")
            self.assertEqual(document["entries"][0]["values"], [10])
            index = result.index
            self.assertEqual(result.totals["files"], 2)
            self.assertEqual(result.totals["entries"], 3)
            self.assertEqual(index["totals"], result.totals)
            keys = {entry.key: entry for entry in result.keys}
            self.assertTrue(keys["생명력"].documented)
            self.assertFalse(keys["UNKNOWN_KEY"].documented)

    def test_dry_run_writes_nothing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            source.mkdir()
            (source / "a.ini").write_text("*MODE SERVER\n", encoding="utf-8")
            output = root / "out"
            result = convert_paths([source], output, dry_run=True)
            self.assertFalse(output.exists())
            self.assertEqual(result.totals["files"], 1)

    def test_multiple_inputs_keep_directories_apart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first = root / "one"
            second = root / "two"
            first.mkdir()
            second.mkdir()
            (first / "a.ini").write_text("*A 1\n", encoding="utf-8")
            (second / "a.ini").write_text("*B 2\n", encoding="utf-8")
            output = root / "out"
            convert_paths([first, second], output)
            self.assertTrue((output / "one" / "a.ini.json").is_file())
            self.assertTrue((output / "two" / "a.ini.json").is_file())

    def test_main_converts_with_limit(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "src"
            source.mkdir()
            (source / "a.ini").write_text("*A 1\n", encoding="utf-8")
            (source / "b.ini").write_text("*B 2\n", encoding="utf-8")
            output = root / "out"
            code = main(
                [
                    "--input",
                    str(source),
                    "--output",
                    str(output),
                    "--limit",
                    "1",
                ]
            )
            self.assertEqual(code, 0)
            self.assertTrue((output / "a.ini.json").is_file())
            self.assertFalse((output / "b.ini.json").exists())


if __name__ == "__main__":
    unittest.main()
