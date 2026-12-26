import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server.config import (  # noqa: E402
    DEFAULT_CLAN_SERVER_NAME,
    ServerConfig,
    load_config,
    parse_config,
)
from server.protocol import TCP_SERVPORT  # noqa: E402


class ConfigTests(unittest.TestCase):
    def test_defaults(self):
        config = ServerConfig()
        self.assertFalse(config.offline_mode)
        self.assertFalse(config.offline_passwords)
        self.assertEqual(config.server_code, 0)
        self.assertEqual(config.server_name, "")
        self.assertEqual(config.max_users, 0)
        self.assertEqual(config.clan_make_level, 40)
        self.assertEqual(config.clan_make_money, 500000)
        self.assertEqual(config.clan_min_count, 6)
        self.assertEqual(config.clan_remove_days, 10)
        self.assertEqual(config.clan_max_vices, 5)
        self.assertEqual(config.sod_level, 80)
        self.assertEqual(config.sod_rookie_level, 40)
        self.assertEqual(config.sod_fee_per_level, 300)
        self.assertEqual(config.sod_announce, 1)
        self.assertEqual(config.server_mode, "")
        self.assertEqual(config.event_hardcore, 0)
        self.assertEqual(config.game_servers, [])
        self.assertEqual(config.clan_servers, [])
        self.assertEqual(config.client_checksums, [])
        self.assertEqual(config.option("*NOPE"), [])

    def test_parse_flags_and_values(self):
        config = parse_config(
            """
            // comment line
            *MODE SERVER
            *EVENT_HARDCORE 2
            *OFFLINE_MODE
            *OFFLINE_PASSWORDS // inline comment
            *SERVER_AUTOPLAY
            *SERVER_RECORD_MEM
            *ENABLE_PARTYITEM
            *GM_CHEATS
            *DISABLE_BLACKLIST
            *CLAN_INGAME
            *CLAN_MARK_VICE
            *SERVER_CODE 7
            *SERVER_NAME "My Server"
            *MAX_USERS 123
            *ENABLE_CHRISTMAS 0
            *CLAN_MAKE_LEVEL 5
            *CLAN_MAKE_MONEY 10
            *CLAN_MIN_COUNT 2
            *CLAN_REMOVE_DAYS 3
            *CLAN_MAX_OWNERS 4
            *CLAN_MAX_VICES 1
            *CLAN_MAX_MEMBERS 99
            *SOD_ROOKIE 0
            *SOD_LEVEL 70
            *SOD_ROOKIE_LEVEL 30
            *SOD_FEE_PER_LEVEL 50
            *SOD_ROOKIE_FEE_PER_LEVEL 25
            *SOD_ANNOUNCE 0
            *UNKNOWN_KEY a b
            """
        )
        self.assertTrue(config.offline_mode)
        self.assertTrue(config.offline_passwords)
        self.assertTrue(config.server_autoplay)
        self.assertTrue(config.server_record_mem)
        self.assertTrue(config.enable_partyitem)
        self.assertTrue(config.gm_cheats)
        self.assertTrue(config.disable_blacklist)
        self.assertTrue(config.clan_ingame)
        self.assertTrue(config.clan_mark_vice)
        self.assertEqual(config.server_code, 7)
        self.assertEqual(config.server_name, "My Server")
        self.assertEqual(config.max_users, 123)
        self.assertFalse(config.enable_christmas)
        self.assertEqual(config.clan_make_level, 5)
        self.assertEqual(config.clan_make_money, 10)
        self.assertEqual(config.clan_min_count, 2)
        self.assertEqual(config.clan_remove_days, 3)
        self.assertEqual(config.clan_max_owners, 4)
        self.assertEqual(config.clan_max_vices, 1)
        self.assertEqual(config.clan_max_members, 99)
        self.assertFalse(config.sod_rookie)
        self.assertEqual(config.sod_level, 70)
        self.assertEqual(config.sod_rookie_level, 30)
        self.assertEqual(config.sod_fee_per_level, 50)
        self.assertEqual(config.sod_rookie_fee_per_level, 25)
        self.assertEqual(config.sod_announce, 0)
        self.assertEqual(config.option("*UNKNOWN_KEY"), ["a", "b"])
        self.assertEqual(config.server_mode, "SERVER")
        self.assertEqual(config.event_hardcore, 2)
        self.assertEqual(config.option("unknown_key"), ["a", "b"])
        self.assertEqual(len(config.game_servers), 0)
        self.assertEqual(len(config.clan_servers), 1)
        self.assertEqual(config.clan_servers[0].name, DEFAULT_CLAN_SERVER_NAME)

    def test_mode_and_event_hardcore_defaults(self):
        config = parse_config("*MODE server\n*EVENT_HARDCORE\n")
        self.assertEqual(config.server_mode, "SERVER")
        self.assertEqual(config.event_hardcore, 1)
        config = parse_config("*MODE\n*EVENT_HARDCORE 0\n")
        self.assertEqual(config.server_mode, "")
        self.assertEqual(config.event_hardcore, 0)

    def test_parse_optional_flags_and_clamps(self):
        config = parse_config(
            """
            *ENABLE_CHRISTMAS
            *SOD_ROOKIE
            *CLAN_MAKE_LEVEL 0
            *CLAN_MAKE_MONEY -3
            *CLAN_MIN_COUNT -1
            *CLAN_REMOVE_DAYS 0
            *CLAN_MAX_OWNERS 0
            *CLAN_MAX_VICES -5
            *CLAN_MAX_MEMBERS -5
            *SOD_LEVEL 0
            *SOD_ROOKIE_LEVEL 0
            *SOD_FEE_PER_LEVEL -1
            *SOD_ROOKIE_FEE_PER_LEVEL -2
            *SOD_ANNOUNCE -4
            *SERVER_CODE notanint
            *MAX_USERS 10x
            """
        )
        self.assertTrue(config.enable_christmas)
        self.assertTrue(config.sod_rookie)
        self.assertEqual(config.clan_make_level, 1)
        self.assertEqual(config.clan_make_money, 0)
        self.assertEqual(config.clan_min_count, 0)
        self.assertEqual(config.clan_remove_days, 1)
        self.assertEqual(config.clan_max_owners, 1)
        self.assertEqual(config.clan_max_vices, 0)
        self.assertEqual(config.clan_max_members, 0)
        self.assertEqual(config.sod_level, 1)
        self.assertEqual(config.sod_rookie_level, 1)
        self.assertEqual(config.sod_fee_per_level, 0)
        self.assertEqual(config.sod_rookie_fee_per_level, 0)
        self.assertEqual(config.sod_announce, 0)
        self.assertEqual(config.server_code, 0)
        self.assertEqual(config.max_users, 0)

    def test_parse_game_and_clan_servers(self):
        config = parse_config(
            """
            *GAME_SERVER WebPT 127.0.0.1 127.0.0.2 127.0.0.3
            *GAME_SERVER Second 10.0.0.1
            *CLAN_SERVER 1.2.3.4 1001 1.2.3.5 1002 1.2.3.6 1003
            """
        )
        self.assertEqual(len(config.game_servers), 2)
        first = config.game_servers[0]
        self.assertEqual(first.name, "WebPT")
        self.assertEqual((first.ip1, first.ip2, first.ip3), ("127.0.0.1", "127.0.0.2", "127.0.0.3"))
        self.assertEqual((first.port1, first.port2, first.port3), (TCP_SERVPORT,) * 3)
        second = config.game_servers[1]
        self.assertEqual(second.name, "Second")
        self.assertEqual((second.ip1, second.ip2, second.ip3), ("10.0.0.1", "", ""))
        self.assertEqual((second.port1, second.port2, second.port3), (TCP_SERVPORT, 0, 0))
        self.assertEqual(len(config.clan_servers), 1)
        clan = config.clan_servers[0]
        self.assertEqual(clan.name, "Clan")
        self.assertEqual((clan.ip1, clan.ip2, clan.ip3), ("1.2.3.4", "1.2.3.5", "1.2.3.6"))
        self.assertEqual((clan.port1, clan.port2, clan.port3), (1001, 1002, 1003))

    def test_clan_server_defaults_and_limit(self):
        config = parse_config("*CLAN_INGAME\n*GAME_SERVER One 1 2 3\n")
        self.assertEqual(len(config.clan_servers), 1)
        self.assertEqual(config.clan_servers[0].ip1, "ingame")
        self.assertEqual(config.clan_servers[0].port1, 80)

        explicit = parse_config(
            "*CLAN_INGAME\n*CLAN_SERVER 1.1.1.1 1 2.2.2.2 2 3.3.3.3 3\n"
        )
        self.assertEqual(len(explicit.clan_servers), 1)
        self.assertEqual(explicit.clan_servers[0].ip1, "1.1.1.1")

        full = parse_config(
            "\n".join(f"*GAME_SERVER S{i} 1 2 3" for i in range(8))
            + "\n*CLAN_INGAME\n"
        )
        self.assertEqual(len(full.game_servers), 8)
        self.assertEqual(len(full.clan_servers), 0)
        ignored = parse_config(
            "\n".join(f"*GAME_SERVER S{i} 1 2 3" for i in range(8))
            + "\n*CLAN_SERVER 1 1 1 1 1 1\n*GAME_SERVER Extra 1 2 3\n"
        )
        self.assertEqual(len(ignored.game_servers), 8)
        self.assertEqual(len(ignored.clan_servers), 0)

    def test_empty_or_malformed_lines(self):
        config = parse_config(
            "\n\t\nnot a key\n*GAME_SERVER\n*GAME_SERVER \"\" \n*SERVER_NAME\n*CLAN_SERVER\n"
        )
        self.assertEqual(config.server_name, "")
        self.assertEqual(config.game_servers, [])
        self.assertEqual(len(config.clan_servers), 1)
        self.assertEqual(config.clan_servers[0].ip1, "")
        self.assertEqual(config.clan_servers[0].port1, 0)
        # Unterminated quotes are ignored by the tokenizer.
        self.assertEqual(parse_config('*SERVER_NAME "oops').server_name, "")

    def test_load_config_from_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "server.ini"
            path.write_text(
                "*OFFLINE_MODE\n*SERVER_NAME Test\n*GAME_SERVER WebPT 1.2.3.4 1.2.3.4 1.2.3.4\n",
                encoding="utf-8",
            )
            config = load_config(path)
            self.assertTrue(config.offline_mode)
            self.assertEqual(config.server_name, "Test")
            self.assertEqual(len(config.game_servers), 1)

    def test_repository_sample_ini(self):
        sample = ROOT / "[project]" / "dist" / "server" / "server.ini"
        if not sample.is_file():
            self.skipTest("sample server.ini not present")
        config = load_config(sample)
        self.assertTrue(config.offline_mode)
        self.assertTrue(config.offline_passwords)
        self.assertEqual(config.server_mode, "SERVER")
        self.assertEqual(config.event_hardcore, 2)
        self.assertEqual(config.server_name, "WebPT")
        self.assertEqual(config.max_users, 1000)
        self.assertTrue(config.enable_christmas)
        self.assertTrue(config.clan_ingame)
        self.assertTrue(config.clan_mark_vice)
        self.assertEqual(len(config.game_servers), 1)
        self.assertEqual(config.game_servers[0].name, "WebPT")
        self.assertEqual(len(config.clan_servers), 1)


if __name__ == "__main__":
    unittest.main()
