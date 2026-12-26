"""Tests for the admin spawn chat commands (/monster, /mymonster, /npc_spawn)."""

import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.admin import AdminPolicy  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.session import (  # noqa: E402
    GameProtocol,
    split_command_line,
    split_int_tail,
)
from server.storage import GameStorage  # noqa: E402
from server.world import NpcDefinition  # noqa: E402


def make_definition(name, *, monster=False, life=100, level=1):
    return NpcDefinition(
        name,
        f"model/{name}.ini",
        monster=monster,
        life_max=life,
        level=level,
    )


class SpawnCommandTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = GameStorage(Path(self._tmp.name))
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.protocol = self._make_protocol()

    def tearDown(self):
        self._tmp.cleanup()

    def _make_protocol(self, *, level=5, ip="10.0.0.5"):
        policy = AdminPolicy.from_dict(
            {
                "admins": [
                    {
                        "account": "gm",
                        "character": "GMHero",
                        "ip": "10.0.0.0/24",
                        "level": level,
                    }
                ]
            }
        )
        protocol = GameProtocol(
            config=self.config,
            storage=self.storage,
            clock=lambda: 123456,
            admin_policy=policy,
            remote_ip=ip,
        )
        protocol.state.authenticated = True
        protocol.state.account = "gm"
        protocol.state.character = "GMHero"
        protocol.state.object_serial = 77
        protocol.state.in_world = True
        protocol.state.world_position = (1000, 2000, 300)
        protocol.state.world_area = 7
        protocol.state.world.catalog = (
            make_definition("Buma", monster=False, life=80),
            make_definition("Lord Hopy", monster=True, life=120),
            make_definition("Goblin", monster=True, life=60),
        )
        return protocol

    @staticmethod
    def send(protocol, text):
        return protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, text.encode())
        )

    @staticmethod
    def chat_text(replies):
        return " ".join(
            reply[12:].split(b"\x00")[0].decode("utf-8", "replace")
            for reply in replies
        )

    def monsters(self):
        return [
            npc
            for npc in self.protocol.state.world.snapshot()
            if npc.definition.monster
        ]

    def npcs(self):
        return [
            npc
            for npc in self.protocol.state.world.snapshot()
            if not npc.definition.monster
        ]


class TokenizerTests(unittest.TestCase):
    def test_plain_tokens(self):
        self.assertEqual(split_command_line("a b c"), ["a", "b", "c"])

    def test_quoted_token_keeps_spaces(self):
        self.assertEqual(
            split_command_line('monster "Lord Hopy" 3 1 2 3'),
            ["monster", "Lord Hopy", "3", "1", "2", "3"],
        )

    def test_single_quoted_token(self):
        self.assertEqual(
            split_command_line("npc_spawn 'Big Ogre' 2 1 2 3"),
            ["npc_spawn", "Big Ogre", "2", "1", "2", "3"],
        )

    def test_apostrophe_inside_token_is_literal(self):
        self.assertEqual(
            split_command_line("whisper MrIm's100 hello"),
            ["whisper", "MrIm's100", "hello"],
        )

    def test_unmatched_quote_swallows_rest(self):
        self.assertEqual(
            split_command_line('monster "Lord Hopy 3 1 2 3'),
            ["monster", "Lord Hopy 3 1 2 3"],
        )

    def test_int_tail_with_negatives(self):
        self.assertEqual(
            split_int_tail(["Buma", "2", "-4224666", "100", "-2000"]),
            (["Buma"], [2, -4224666, 100, -2000]),
        )

    def test_int_tail_none(self):
        self.assertEqual(split_int_tail(["Buma", "x"]), (["Buma", "x"], []))


class MonsterSpawnTests(SpawnCommandTestBase):
    def test_spawn_at_explicit_coordinates(self):
        replies = self.send(self.protocol, "/monster Goblin 3 100 200 300")
        spawned = self.monsters()
        self.assertEqual(len(spawned), 3)
        for npc in spawned:
            self.assertEqual(npc.area, 7)
            self.assertTrue(npc.definition.monster)
        text = self.chat_text(replies)
        self.assertIn("Spawned 3x 'Goblin'", text)

    def test_spawn_defaults_to_player_position_and_one_unit(self):
        self.send(self.protocol, "/monster Goblin")
        spawned = self.monsters()
        self.assertEqual(len(spawned), 1)
        self.assertEqual(spawned[0].position, (1000, 2000, 300))

    def test_quoted_multiword_name(self):
        replies = self.send(self.protocol, '/monster "Lord Hopy" 2 1 2 3')
        spawned = self.monsters()
        self.assertEqual(len(spawned), 2)
        self.assertEqual({npc.definition.name for npc in spawned}, {"Lord Hopy"})
        self.assertIn("Lord Hopy", self.chat_text(replies))

    def test_unquoted_multiword_name_with_tail_coordinates(self):
        self.send(self.protocol, "/monster Lord Hopy 1 11 22 33")
        spawned = self.monsters()
        self.assertEqual(len(spawned), 1)
        self.assertEqual(spawned[0].definition.name, "Lord Hopy")
        self.assertEqual(spawned[0].position, (11, 22, 33))

    def test_count_is_capped_at_twenty(self):
        replies = self.send(self.protocol, "/monster Goblin 99 1 2 3")
        self.assertEqual(len(self.monsters()), 20)
        groups = [
            p.unpack_command(reply)
            for reply in replies
            if p.unpack_command(reply).code
            == p.SM_TRANSCODE_PLAYDATAGROUP
        ]
        self.assertEqual([group.lparam for group in groups], [8, 8, 4])

    def test_unknown_monster_reports_error(self):
        replies = self.send(self.protocol, "/monster NoSuchBeast 1 1 2 3")
        self.assertEqual(self.monsters(), [])
        self.assertIn("No monster named", self.chat_text(replies))

    def test_npc_name_for_monster_command_gets_hint(self):
        replies = self.send(self.protocol, "/monster Buma 1 1 2 3")
        self.assertEqual(self.monsters(), [])
        self.assertIn("/npc_spawn", self.chat_text(replies))

    def test_spawned_monsters_are_in_world_snapshot(self):
        self.send(self.protocol, "/monster Goblin 2 50 60 70")
        self.assertEqual(len(self.monsters()), 2)
        for npc in self.monsters():
            self.assertNotEqual(npc.serial, 0)

    def test_mymonster_marks_ally(self):
        replies = self.send(self.protocol, "/mymonster Goblin 1 5 6 7")
        self.assertIn("(ally)", self.chat_text(replies))

    def test_mymonster_spawns_monster(self):
        self.send(self.protocol, "/mymonster Goblin 2 5 6 7")
        self.assertEqual(len(self.monsters()), 2)

    def test_world_area_is_player_area(self):
        self.send(self.protocol, "/monster Goblin 1 1 2 3")
        self.assertEqual(self.monsters()[0].area, 7)


class NpcSpawnTests(SpawnCommandTestBase):
    def test_spawn_npc_at_exact_coordinates(self):
        replies = self.send(self.protocol, "/npc_spawn Buma 2 100 200 300")
        spawned = self.npcs()
        self.assertEqual(len(spawned), 2)
        for npc in spawned:
            self.assertEqual(npc.area, 7)
        self.assertIn("Spawned 2x 'Buma'", self.chat_text(replies))

    def test_spawn_npc_without_z_uses_player_z(self):
        self.send(self.protocol, "/npc_spawn Buma 1 100 200")
        spawned = self.npcs()
        self.assertEqual(len(spawned), 1)
        self.assertEqual(spawned[0].position[2], 300)

    def test_spawn_npc_requires_coords(self):
        replies = self.send(self.protocol, "/npc_spawn Buma 2 100")
        self.assertEqual(self.npcs(), [])
        self.assertIn("Usage: /npc_spawn", self.chat_text(replies))

    def test_monster_name_for_npc_command_gets_hint(self):
        replies = self.send(self.protocol, "/npc_spawn Goblin 1 1 2 3")
        self.assertEqual(self.npcs(), [])
        self.assertIn("/monster", self.chat_text(replies))

    def test_npc_spawn_requires_admin_level_2(self):
        protocol = self._make_protocol(level=1)
        replies = self.send(protocol, "/npc_spawn Buma 1 1 2 3")
        self.assertIn("Access denied.", self.chat_text(replies))
        self.assertEqual(protocol.state.world.snapshot(), ())

    def test_monster_spawn_allowed_at_level_1(self):
        protocol = self._make_protocol(level=1)
        replies = self.send(protocol, "/monster Goblin 1 1 2 3")
        self.assertEqual(len(protocol.state.world.snapshot()), 1)
        self.assertNotIn("Access denied.", self.chat_text(replies))


class ChatCommandParsingTests(SpawnCommandTestBase):
    def test_existing_commands_still_work(self):
        replies = self.send(self.protocol, "/time")
        self.assertIn("Server time:", self.chat_text(replies))

    def test_command_with_apostrophe_name_does_not_crash(self):
        replies = self.send(self.protocol, "/whisper MrIm's100 hello")
        self.assertIsNotNone(replies)


if __name__ == "__main__":
    unittest.main()
