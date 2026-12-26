"""Tests for high-priority admin commands (level 1)."""
from __future__ import annotations

import tempfile
import unittest

from server.admin import AdminPolicy
from server.config import ServerConfig
from server.session import GameProtocol
from server.storage import GameStorage
from server.world import NpcDefinition


class HighPriorityCommandTests(unittest.TestCase):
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
        protocol.state.world_position = (1000, 2000, 100)
        protocol.state.world_area = 0
        protocol.state.character_level = 50
        protocol.state.authenticated = True
        protocol.state.in_world = True
        protocol.state.world.catalog = (
            NpcDefinition("LordHopy", "m/lordhopy.ini", monster=True, life_max=100),
            NpcDefinition("Goblin", "m/goblin.ini", monster=True, life_max=60),
            NpcDefinition("Buma", "n/buma.ini", monster=False, life_max=80),
            NpcDefinition("WildBuma", "m/wildbuma.ini", monster=True, life_max=90),
        )
        return protocol

    def _run_cmd(self, protocol, cmd):
        if isinstance(cmd, str):
            cmd = cmd.encode("utf-8")
        result = protocol._handle_chat_command(cmd)
        if result is None:
            return None
        # collect text from every reply packet (skip the binary play-data group,
        # which has no NUL-terminated UTF-8 payload either)
        chunks = []
        for packet in result:
            payload = packet[12:].split(b"\x00")[0]
            try:
                chunks.append(payload.decode("utf-8"))
            except UnicodeDecodeError:
                continue
        return " ".join(chunks)

    def test_monster_spawn(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/monster LordHopy 5")
        self.assertIsNotNone(text)
        self.assertIn("Spawned 5x", text)
        self.assertIn("LordHopy", text)

    def test_monster_default_count(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/monster WildBuma")
        self.assertIsNotNone(text)
        self.assertIn("Spawned 1x", text)

    def test_mymonster_spawn(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b'/mymonster "Goblin" 3')
        self.assertIsNotNone(text)
        self.assertIn("Spawned 3x", text)
        self.assertIn("(ally)", text)
        self.assertIn("Goblin", text)

    def test_event_monster(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b'/event_monster "Dragon" 60 500')
        self.assertIsNotNone(text)
        self.assertIn("Event monster", text)
        self.assertIn("Dragon", text)

    def test_area_monster(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/area_monster")
        self.assertIsNotNone(text)
        self.assertIn("Field", text)

    def test_arena_monster(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/arena_monster")
        self.assertIsNotNone(text)
        self.assertIn("Arena monster", text)

    def test_specific_class(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/specific 9")
        self.assertIsNotNone(text)
        self.assertIn("specialized to class 9", text)

    def test_itemdaysrevision(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/itemdaysrevision 15")
        self.assertIsNotNone(text)
        self.assertIn("shifted by 15 days", text)

    def test_get_primitem(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/get_primitem")
        self.assertIsNotNone(text)
        self.assertIn("Premium items", text)

    def test_get_currency(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/get_currency")
        self.assertIsNotNone(text)
        self.assertIn("Gold spent", text)

    def test_get_potion(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/get_potion")
        self.assertIsNotNone(text)
        self.assertIn("Potion monitor", text)

    def test_get_expgametime(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/get_expgametime")
        self.assertIsNotNone(text)
        self.assertIn("experience bonus", text)

    def test_get_event_level(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/get_event_level")
        self.assertIsNotNone(text)
        self.assertIn("event level", text)

    def test_get_bosstime(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/get_bosstime")
        self.assertIsNotNone(text)
        self.assertIn("Boss spawn", text)

    def test_dm_info(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/dm_info")
        self.assertIsNotNone(text)
        self.assertIn("Damage limits", text)

    def test_netlog(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/netlog")
        self.assertIsNotNone(text)
        self.assertIn("Network log", text)

    def test_comic_player(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/comic_player Tester 10")
        self.assertIsNotNone(text)
        self.assertIn("big head", text)

    def test_player_sight(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/player_sight far")
        self.assertIsNotNone(text)
        self.assertIn("Siege sight", text)

    def test_sod_view(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/sod_view")
        self.assertIsNotNone(text)
        self.assertIn("Bellatra", text)

    def test_sod_enter(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/sod_enter 3")
        self.assertIsNotNone(text)
        self.assertIn("Entered Bellatra round 3", text)

    def test_show_blackuser(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/show_blackuser")
        self.assertIsNotNone(text)
        self.assertIn("Blocked players", text)

    def test_reset_blackuser(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/reset_blackuser")
        self.assertIsNotNone(text)
        self.assertIn("Block list cleared", text)

    def test_free_blackuser(self):
        protocol = self._make_protocol()
        text = self._run_cmd(protocol, b"/free_blackuser Tester")
        self.assertIsNotNone(text)
        self.assertIn("Tester unblocked", text)

    def test_access_denied_level1_for_level2_command(self):
        policy = AdminPolicy.from_dict({
            "admins": [
                {"account": "player", "character": "Hero", "ip": "127.0.0.1", "level": 1},
            ]
        })
        protocol = GameProtocol(
            config=ServerConfig(),
            storage=self.storage,
            admin_policy=policy,
            remote_ip="127.0.0.1",
        )
        protocol.state.account = "player"
        protocol.state.character = "Hero"
        protocol.state.object_serial = 1
        protocol.state.world_position = (1000, 2000, 100)
        protocol.state.world_area = 0
        protocol.state.character_level = 50
        protocol.state.authenticated = True
        protocol.state.in_world = True
        text = self._run_cmd(protocol, b"/kill Tester")
        self.assertIsNotNone(text)
        self.assertIn("Access denied", text)


if __name__ == "__main__":
    unittest.main()