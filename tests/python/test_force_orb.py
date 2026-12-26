"""Tests for Force Orb system."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from server.admin import AdminPolicy
from server.config import ServerConfig
from server.force_orb import ForceOrb, ForceOrbLedger
from server.session import GameProtocol
from server.storage import GameStorage


class ForceOrbLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.ledger = ForceOrbLedger(self.tmp)

    def test_create_and_get(self):
        orb = self.ledger.set_or_create("Hero", seconds=3600)
        self.assertTrue(orb.active)
        self.assertGreater(orb.seconds_left, 3500)

        got = self.ledger.get("Hero")
        self.assertIsNotNone(got)
        self.assertEqual(got.character, "Hero")

    def test_expired_orb(self):
        orb = self.ledger.set_or_create("Hero", seconds=1)
        import time
        time.sleep(1.1)
        got = self.ledger.get("Hero")
        self.assertIsNone(got)

    def test_add_seconds(self):
        orb1 = self.ledger.set_or_create("Hero", seconds=100)
        expiry1 = orb1.expiry_epoch
        orb2 = self.ledger.add_seconds("Hero", seconds=200)
        self.assertGreater(orb2.expiry_epoch, expiry1)


class ForceOrbCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.storage = GameStorage(self.tmp)
        self.policy = AdminPolicy.from_dict({
            "admins": [
                {"account": "ADMIN", "character": "GMHero", "ip": "127.0.0.1", "level": 5},
            ]
        })

    def _make_protocol(self):
        protocol = GameProtocol(
            config=ServerConfig(),
            storage=self.storage,
            admin_policy=self.policy,
            remote_ip="127.0.0.1",
        )
        protocol.state.account = "ADMIN"
        protocol.state.character = "GMHero"
        protocol.state.object_serial = 1
        protocol.state.authenticated = True
        protocol.state.in_world = True
        return protocol

    def test_get_forceorb_not_active(self):
        protocol = self._make_protocol()
        result = protocol._handle_chat_command(b"/get_forceorb")
        self.assertIsNotNone(result)
        text = result[0][12:].split(b"\x00")[0].decode("utf-8", "replace")
        self.assertIn("not active", text)

    def test_leeforce_activates(self):
        protocol = self._make_protocol()
        result = protocol._handle_chat_command(b"/LeeForce")
        self.assertIsNotNone(result)
        text = result[0][12:].split(b"\x00")[0].decode("utf-8", "replace")
        self.assertIn("Force orb refilled", text)
        self.assertIn("damage", text)

    def test_get_forceorb_active(self):
        protocol = self._make_protocol()
        protocol._handle_chat_command(b"/LeeForce")
        result = protocol._handle_chat_command(b"/get_forceorb")
        self.assertIsNotNone(result)
        text = result[0][12:].split(b"\x00")[0].decode("utf-8", "replace")
        self.assertIn("Force orb: active", text)


if __name__ == "__main__":
    unittest.main()