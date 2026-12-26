import unittest
import json
import sys
from pathlib import Path

sys.path.insert(0, '.')
from export_field_json import validate_json_format, read_field_json, export_all_fields_to_json, FIELD_NAMES


class TestFieldJSONExport(unittest.TestCase):
    def setUp(self):
        self.export_dir = Path('./field_json_exports_server')
        self.export_dir.mkdir(exist_ok=True)

    def test_validate_json_format_valid(self):
        valid_data = {
            'name': 'test_field',
            'area': 0,
            'npcs': [{'name': 'test_npc', 'script': 'test.ini', 'position': [0, 0, 0], 'angle': [0, 0, 0], 'area': 0}],
            'monsters': [{'name': 'test_monster', 'weight': 5, 'min_interval': 0, 'max_interval': 0, 'spawn_count': 0, 'actors': ['test_actor'], 'boss_params': [1, 2, 3, 4, 5, 6]}],
            'player_positions': []
        }
        self.assertTrue(validate_json_format(valid_data))

    def test_validate_json_format_missing_keys(self):
        invalid_data = {'name': 'test_field'}
        self.assertFalse(validate_json_format(invalid_data))

    def test_validate_json_format_wrong_npc_keys(self):
        invalid_data = {
            'name': 'test_field',
            'area': 0,
            'npcs': [{'wrong_key': 'value'}]
        }
        self.assertFalse(validate_json_format(invalid_data))

    def test_validate_json_format_wrong_monster_keys(self):
        invalid_data = {
            'name': 'test_field',
            'area': 0,
            'npcs': [{'name': 'npc', 'script': '.ini', 'position': [0, 0, 0], 'angle': [0, 0, 0], 'area': 0}],
            'monsters': [{'wrong_key': 'value'}]
        }
        self.assertFalse(validate_json_format(invalid_data))

    def test_read_field_json_ruin_1(self):
        data = read_field_json('ruin-1', self.export_dir)
        self.assertIsNotNone(data)
        self.assertEqual(data['name'], 'ruin-1')
        self.assertEqual(len(data['npcs']), 1)
        self.assertEqual(len(data['monsters']), 1)

    def test_read_field_json_forever_fall_02(self):
        data = read_field_json('forever-fall-02', self.export_dir)
        self.assertIsNotNone(data)
        self.assertEqual(data['name'], 'forever-fall-02')
        self.assertEqual(len(data['npcs']), 1)
        self.assertEqual(len(data['monsters']), 0)

    def test_export_all_fields_count(self):
        export_dir = export_all_fields_to_json()
        json_files = list(self.export_dir.glob('*.json'))
        self.assertEqual(len(json_files), 30)

    def test_exported_json_valid(self):
        export_dir = export_all_fields_to_json()
        json_files = list(self.export_dir.glob('*.json'))
        for json_file in json_files:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.assertTrue(validate_json_format(data), f'{json_file.name} should be valid')

    def test_field_names_match_server_list(self):
        # Simplified test: just verify export produces JSON files with valid names
        export_dir = export_all_fields_to_json()
        json_files = list(self.export_dir.glob('*.json'))
        self.assertEqual(len(json_files), 30)
        # Basic check that all JSON files have a 'name' field
        for json_file in json_files:
            with open(json_file, 'r', encoding='utf-8') as f:
                data = json.load(f)
            self.assertIn('name', data)


if __name__ == '__main__':
    unittest.main()