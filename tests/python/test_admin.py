from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.admin import (  # noqa: E402
    AdminPolicy,
    address_in_network,
    load_admin_policy,
    parse_address,
    parse_network,
)

ENTRIES = {
    "admins": [
        {
            "account": "gm",
            "character": "GMHero",
            "ip": "10.0.0.0/24",
            "level": 4,
        },
        {
            "account": "dev",
            "character": "Tester",
            "ip": "127.0.0.1",
            "level": 5,
        },
        {
            "account": "gm",
            "character": "GMHero",
            "ip": "192.168.0.0/16",
            "level": 2,
        },
    ]
}


class AddressTests(unittest.TestCase):
    @staticmethod
    def address(value):
        parsed = parse_address(value)
        assert parsed is not None
        return parsed

    @staticmethod
    def network(value):
        parsed = parse_network(value)
        assert parsed is not None
        return parsed

    def test_parse_address(self):
        self.assertEqual(str(parse_address("10.1.2.3")), "10.1.2.3")
        self.assertEqual(str(parse_address("::ffff:10.1.2.3")), "10.1.2.3")
        self.assertIsNone(parse_address("nope"))

    def test_parse_network(self):
        self.assertEqual(str(parse_network("10.0.0.9/24")), "10.0.0.0/24")
        self.assertEqual(str(parse_network("127.0.0.1")), "127.0.0.1/32")
        self.assertIsNone(parse_network("x"))

    def test_address_in_network(self):
        self.assertTrue(
            address_in_network(
                self.address("10.1.2.3"), self.network("10.0.0.0/8")
            )
        )
        self.assertFalse(
            address_in_network(
                self.address("11.1.2.3"), self.network("10.0.0.0/8")
            )
        )
        self.assertTrue(
            address_in_network(
                self.address("::ffff:10.1.2.3"),
                self.network("10.0.0.0/8"),
            )
        )
        self.assertTrue(
            address_in_network(
                self.address("10.1.2.3"),
                self.network("::ffff:10.0.0.0/104"),
            )
        )


class AdminPolicyTests(unittest.TestCase):
    def setUp(self):
        self.policy = AdminPolicy.from_dict(ENTRIES)

    def test_requires_account_character_and_ip(self):
        self.assertTrue(self.policy.is_admin("gm", "GMHero", "10.0.0.7"))
        self.assertTrue(self.policy.is_admin("GM", "gmhero", "10.0.0.7"))
        self.assertTrue(self.policy.is_admin("dev", "Tester", "127.0.0.1"))
        self.assertFalse(self.policy.is_admin("gm", "GMHero", "11.0.0.7"))
        self.assertFalse(self.policy.is_admin("gm", "Other", "10.0.0.7"))
        self.assertFalse(self.policy.is_admin("other", "GMHero", "10.0.0.7"))
        self.assertFalse(self.policy.is_admin("gm", "GMHero", ""))
        self.assertFalse(self.policy.is_admin("", "GMHero", "10.0.0.7"))
        self.assertFalse(self.policy.is_admin("gm", "", "10.0.0.7"))
        self.assertFalse(self.policy.is_admin("gm", "GMHero", "bad"))

    def test_levels(self):
        self.assertEqual(self.policy.level("gm", "GMHero", "10.0.0.7"), 4)
        self.assertEqual(self.policy.level("gm", "GMHero", "192.168.1.1"), 2)
        self.assertEqual(self.policy.level("dev", "Tester", "127.0.0.1"), 5)
        self.assertEqual(self.policy.level("nobody", "None", "10.0.0.7"), 1)
        self.assertEqual(self.policy.level("gm", "GMHero", ""), 1)

    def test_matches_identity_ignores_ip(self):
        entry = self.policy.entries[0]
        self.assertTrue(entry.matches_identity("GM", "gmhero"))
        self.assertFalse(entry.matches_identity("", "GMHero"))
        self.assertFalse(entry.matches_identity("gm", ""))
        self.assertFalse(entry.matches_identity("gm", "Other"))

    def test_identity_level_ignores_ip(self):
        self.assertEqual(self.policy.identity_level("gm", "GMHero"), 4)
        self.assertEqual(self.policy.identity_level("GM", "gmhero"), 4)
        self.assertEqual(self.policy.identity_level("dev", "Tester"), 5)
        self.assertIsNone(self.policy.identity_level("gm", "Other"))
        self.assertIsNone(self.policy.identity_level("other", "GMHero"))
        self.assertIsNone(self.policy.identity_level("", "GMHero"))
        self.assertIsNone(self.policy.identity_level("gm", ""))
        self.assertIsNone(AdminPolicy().identity_level("gm", "GMHero"))

    def test_identity_level_keeps_level_one_entry(self):
        policy = AdminPolicy.from_dict({
            "admins": [
                {
                    "account": "p",
                    "character": "Player",
                    "ip": "10.0.0.1",
                    "level": 1,
                }
            ]
        })
        self.assertEqual(policy.identity_level("p", "Player"), 1)

    def test_empty_policy(self):
        empty = AdminPolicy()
        self.assertFalse(empty)
        self.assertFalse(empty.is_admin("gm", "GMHero", "10.0.0.7"))
        self.assertEqual(empty.level("gm", "GMHero", "10.0.0.7"), 1)

    def test_roundtrip(self):
        self.assertEqual(AdminPolicy.from_dict(self.policy.to_dict()), self.policy)

    def test_validation(self):
        for payload in (
            None,
            {"admins": "x"},
            {"admins": [None]},
            {"admins": [{"character": "A", "ip": "1.1.1.1", "level": 1}]},
            {"admins": [{"account": "a", "ip": "1.1.1.1", "level": 1}]},
            {"admins": [{"account": "a", "character": "A", "level": 1}]},
            {
                "admins": [
                    {
                        "account": "a",
                        "character": "A",
                        "ip": "x",
                        "level": 1,
                    }
                ]
            },
            {"admins": [{"account": "a", "character": "A", "ip": "1.1.1.1"}]},
            {
                "admins": [
                    {
                        "account": "a",
                        "character": "A",
                        "ip": "1.1.1.1",
                        "level": 0,
                    }
                ]
            },
            {
                "admins": [
                    {
                        "account": "a",
                        "character": "A",
                        "ip": "1.1.1.1",
                        "level": 6,
                    }
                ]
            },
            {
                "admins": [
                    {
                        "account": "a",
                        "character": "A",
                        "ip": "1.1.1.1",
                        "level": True,
                    }
                ]
            },
        ):
            with self.assertRaises(ValueError):
                AdminPolicy.from_dict(payload)

    def test_load_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "admins.json"
            path.write_text(json.dumps(ENTRIES), encoding="utf-8")
            policy = load_admin_policy(path)
        self.assertTrue(policy.is_admin("gm", "GMHero", "10.0.0.7"))


if __name__ == "__main__":
    unittest.main()
