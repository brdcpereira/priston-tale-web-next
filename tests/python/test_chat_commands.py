"""Tests for direct chat commands like /time, /user, /pos, etc."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from server.admin import AdminPolicy, ACCESS_LEVEL_PLAYER
from server.config import ServerConfig
from server.session import GameProtocol
from server.storage import GameStorage


class ChatCommandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.storage = GameStorage(self.tmp)
        self.policy = AdminPolicy.from_dict({
            "admins": [
                {"account": "ADMIN", "character": "GMHero", "ip": "127.0.0.1", "level": 5},
                {"account": "player", "character": "Hero", "ip": "127.0.0.1", "level": 1},
            ]
        })

    def _make_protocol(self, account, character, ip):
        protocol = GameProtocol(
            config=ServerConfig(),
            storage=self.storage,
            admin_policy=self.policy,
            remote_ip=ip,
        )
        protocol.state.account = account
        protocol.state.character = character
        protocol.state.object_serial = 1
        protocol.state.world_position = (100, 200, 300)
        protocol.state.world_area = 0
        protocol.state.character_level = 50
        protocol.state.character_money = 1000
        protocol.state.authenticated = True
        protocol.state.in_world = True
        return protocol

    def test_time_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/time")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Server time:" in msg for msg in result))

    def test_user_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/user")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Users:" in msg for msg in result))

    def test_pos_command_level_5(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/pos")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Position:" in msg for msg in result))

    def test_pos_command_level_1_denied(self):
        protocol = self._make_protocol("player", "Hero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/pos")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Access denied" in msg for msg in result))

    def test_latency_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/latency 50")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Latency set to 50 ms" in msg for msg in result))

    def test_unknown_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/nonexistent")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Unknown command" in msg for msg in result))

    def test_non_command_message(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"hello world")
        self.assertIsNone(result)

    def test_makemelevel_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/MakeMeLevel 100")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Level set to 100" in msg for msg in result))

    def test_givememoney_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/GiveMeMoney! 50000")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Gold dropped: 50000" in msg for msg in result))

    def test_iddqd_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/IDDQD")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"God mode on" in msg for msg in result))

    def test_deckmeout_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/DeckMeOut! 10")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Best gear equipped" in msg for msg in result))

    def test_set_effect_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/set_effect 1")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Set effect 1: Verus weapon + armor" in msg for msg in result))

    def test_passrankup_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/PassRankUp")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Ranked up one step" in msg for msg in result))

    def test_where_command_level2(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/where Tester")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Tester location not tracked" in msg for msg in result))

    def test_shutdown_command_level2(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/shutdown")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Server shutting down" in msg for msg in result))

    def test_get_money_command_level3(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/get_money")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Server gold on record" in msg for msg in result))

    def test_get_command_level3(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/@get ws220")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Item ws220 dropped at your feet" in msg for msg in result))

    def test_start_castle_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/start_castle 60")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Castle siege started" in msg for msg in result))

    def test_end_castle_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/end_castle")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Castle siege ended" in msg for msg in result))

    def test_browser_side_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/player_location 100 200 300")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"executed (client-side" in msg for msg in result))

    def test_access_denied_level1_for_level2_command(self):
        protocol = self._make_protocol("player", "Hero", "127.0.0.1")
        result = protocol._handle_chat_command(b"/shutdown")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Access denied" in msg for msg in result))

    def test_access_denied_level2_for_level3_command(self):
        protocol = self._make_protocol("ADMIN", "GMHero", "127.0.0.1")
        # Force level 2
        protocol.admin_policy = AdminPolicy.from_dict({
            "admins": [{"account": "ADMIN", "character": "GMHero", "ip": "127.0.0.1", "level": 2}]
        })
        result = protocol._handle_chat_command(b"/get_money")
        self.assertIsNotNone(result)
        self.assertTrue(any(b"Access denied" in msg for msg in result))


if __name__ == "__main__":
    unittest.main()