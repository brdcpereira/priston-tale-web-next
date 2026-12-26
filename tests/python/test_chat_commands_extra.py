from __future__ import annotations

import struct
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

from server import protocol as p
from server.admin import AdminPolicy
from server.clan import ClanMember, ClanRegistry
from server.config import ServerConfig
from server.party import PartyRegistry
from server.session import GameProtocol
from server.storage import GameStorage
from server.world import NpcDefinition
from server.world_hub import WorldHub


def char_info(name: str, serial: int) -> bytes:
    data = bytearray(p.SM_CHAR_INFO_SIZE)
    data[0:32] = p.encode_cstr(name, 32)
    data[32:96] = p.encode_cstr(f"char\\tmABCD\\{name}.ini", 64)
    struct.pack_into("<I", data, 160, serial)
    return bytes(data)


def chat_text(packet: bytes) -> str:
    size, code, _dw_ip = struct.unpack_from("<iii", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_CHATMESSAGE
    return packet[12:].split(b"\x00", 1)[0].decode("utf-8", "replace")


class ChatCommandSuiteTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = GameStorage(Path(self._tmp.name))
        self.policy = AdminPolicy.from_dict(
            {
                "admins": [
                    {
                        "account": "ADMIN",
                        "character": "GMHero",
                        "ip": "127.0.0.1",
                        "level": 5,
                    },
                    {
                        "account": "player",
                        "character": "Hero",
                        "ip": "127.0.0.1",
                        "level": 1,
                    },
                ]
            }
        )
        self.hub = WorldHub()
        self.now = [1000]
        self.party_registry = PartyRegistry()

    def tearDown(self):
        self._tmp.cleanup()

    def make_protocol(
        self,
        serial=1,
        name="GMHero",
        account="ADMIN",
        *,
        position=(100, 200, 300),
        area=0,
        hub=None,
        clock=None,
        register=True,
        connect_time=100,
        party_registry=None,
        clan_registry=None,
        server=None,
        config=None,
    ):
        protocol = GameProtocol(
            config or ServerConfig(),
            self.storage,
            admin_policy=self.policy,
            world_hub=hub,
            party_registry=party_registry,
            clan_registry=clan_registry,
            remote_ip="127.0.0.1",
            clock=clock or (lambda: self.now[0]),
            server=server,
        )
        protocol.state.account = account
        protocol.state.character = name
        protocol.state.object_serial = serial
        protocol.state.world_position = position
        protocol.state.world_area = area
        protocol.state.authenticated = True
        protocol.state.in_world = True
        protocol._connected_at = connect_time
        if hub is not None and register:
            hub.register(
                serial,
                name,
                char_info(name, serial),
                position,
                area=area,
                connection=protocol,
                account=account,
                remote_ip="127.0.0.1",
                connect_time=connect_time,
            )
        return protocol

    def run_command(self, protocol, command):
        result = protocol._handle_chat_command(command)
        self.assertIsNotNone(result)
        assert result is not None
        return [
            chat_text(packet)
            for packet in result
            if len(packet) >= 8
            and struct.unpack_from("<i", packet, 4)[0]
            == p.SM_TRANSCODE_CHATMESSAGE
        ]

    def test_online_players_fallback_without_hub(self):
        protocol = self.make_protocol(hub=None)
        records = protocol._online_players()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0]["serial"], 1)
        self.assertEqual(records[0]["account"], "ADMIN")
        self.assertEqual(records[0]["ip"], "127.0.0.1")
        self.assertEqual(records[0]["connect_time"], 100)

    def test_online_players_uses_hub_and_overrides_self(self):
        self.hub.register(
            1,
            "GMHero",
            char_info("GMHero", 1),
            (100, 200, 300),
            account="",
            remote_ip="",
            connect_time=0,
        )
        self.hub.register(
            2,
            "Bravo",
            char_info("Bravo", 2),
            (110, 200, 300),
            account="bravo-acc",
            remote_ip="10.0.0.2",
            connect_time=400,
        )
        protocol = self.make_protocol(hub=self.hub)
        records = protocol._online_players()
        self.assertEqual([record["serial"] for record in records], [1, 2])
        self.assertEqual(records[0]["account"], "ADMIN")
        self.assertEqual(records[0]["ip"], "127.0.0.1")
        self.assertEqual(records[0]["connect_time"], 100)
        self.assertEqual(records[1]["account"], "bravo-acc")
        self.assertEqual(records[1]["ip"], "10.0.0.2")

    def test_format_player_record_minutes(self):
        protocol = self.make_protocol(hub=None)
        text = protocol._format_player_record(
            {
                "account": "ADMIN",
                "name": "GMHero",
                "ip": "127.0.0.1",
                "connect_time": 100,
            }
        )
        self.assertEqual(
            text,
            "Account( ADMIN ) Name( GMHero ) IP( 127.0.0.1 ) "
            "Online( 15 min )",
        )
        fallback = protocol._format_player_record({})
        self.assertEqual(
            fallback,
            "Account( ? ) Name( ? ) IP( ? ) Online( 0 min )",
        )

    def test_whisper_disable_enable_commands_and_delivery(self):
        first = self.make_protocol(hub=self.hub)
        second = self.make_protocol(
            2, "Bravo", "player", hub=self.hub, connect_time=200
        )
        self.hub.drain()
        self.assertEqual(
            self.run_command(second, b"/disable_whisper"),
            ["Whisper disabled."],
        )
        self.assertTrue(second.state.whisper_disabled)
        self.assertTrue(self.hub.whisper_disabled(2))
        self.assertFalse(self.hub.whisper_disabled(1))
        self.assertFalse(self.hub.whisper_disabled(999))
        replies = first.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, b"/:Bravo hello")
        )
        self.assertEqual(len(replies), 1)
        self.assertIn(b"Bravo is not accepting whispers.", replies[0])
        self.assertEqual(self.hub.drain(), {})
        self.assertEqual(
            self.run_command(second, b"/enable_whisper"),
            ["Whisper enabled."],
        )
        self.assertFalse(second.state.whisper_disabled)
        replies = first.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, b"/:Bravo hi")
        )
        self.assertEqual(len(replies), 1)
        pending = self.hub.drain()
        self.assertEqual(set(pending), {2})
        self.assertIn(b"From> GMHero: hi", pending[2][0])

    def test_whisper_disabled_flag_resets_on_state_reset(self):
        protocol = self.make_protocol(hub=None)
        protocol.state.whisper_disabled = True
        protocol.state.reset()
        self.assertFalse(protocol.state.whisper_disabled)

    def test_couple_command(self):
        protocol = self.make_protocol(hub=self.hub)
        self.make_protocol(2, "Bravo", "player", hub=self.hub)
        self.assertEqual(
            self.run_command(protocol, b"/couple"),
            ["Usage: /couple <name>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/couple Nobody"),
            ["Nobody is not online."],
        )
        self.assertEqual(
            self.run_command(protocol, b"/couple Bravo"),
            ["Couple ring not equipped."],
        )

    def test_party_command(self):
        protocol = self.make_protocol(
            hub=self.hub, party_registry=self.party_registry
        )
        self.assertEqual(
            self.run_command(protocol, b"/party"),
            ["Usage: /party <name>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/party Nobody"),
            ["Nobody is not online."],
        )
        self.make_protocol(2, "Bravo", "player", hub=self.hub)
        self.assertEqual(
            self.run_command(protocol, b"/party GMHero"),
            ["You cannot invite yourself to a party."],
        )
        self.hub.drain()
        self.assertEqual(
            self.run_command(protocol, b"/party Bravo"),
            ["Party request sent to Bravo."],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {2})
        request = pending[2][0]
        size, code, _zero, inviter, _zero2, name = struct.unpack(
            "<iiiii32s", request
        )
        self.assertEqual(size, len(request))
        self.assertEqual(code, p.SM_TRANSCODE_PARTY_REQUEST)
        self.assertEqual(inviter, 1)
        self.assertEqual(name.split(b"\x00", 1)[0], b"GMHero")
        self.assertEqual(
            self.run_command(protocol, b"/party Bravo"),
            ["Party request already sent to Bravo."],
        )
        self.hub.drain()
        self.party_registry.accept(1, 2)
        self.assertEqual(
            self.run_command(protocol, b"/party Bravo"),
            ["Cannot send party request to Bravo."],
        )

    def test_party_command_requires_registry_and_hub(self):
        protocol = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(protocol, b"/party Bravo"),
            ["Party system is unavailable."],
        )

    def test_trade_command(self):
        protocol = self.make_protocol(hub=self.hub)
        self.make_protocol(2, "Bravo", "player", hub=self.hub)
        self.hub.drain()
        self.assertEqual(
            self.run_command(protocol, b"/TRADE>"),
            ["Usage: /TRADE> <message>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/TRADE> selling sword"),
            ["[TRADE] GMHero: selling sword"],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {2})
        self.assertEqual(
            chat_text(pending[2][0]), "[TRADE] GMHero: selling sword"
        )

    def test_trade_command_without_hub(self):
        protocol = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(protocol, b"/TRADE> hello"),
            ["[TRADE] GMHero: hello"],
        )

    def test_clan_command(self):
        registry = ClanRegistry(self.storage)
        self.assertEqual(
            registry.create(
                actor="GMHero",
                account="ADMIN",
                level=50,
                job_code=1,
                clan_name="Dragons",
            ),
            1,
        )
        clan = registry.find_by_name("Dragons")
        assert clan is not None
        clan.members.append(ClanMember(name="Bravo", account="player"))
        protocol = self.make_protocol(
            hub=self.hub, clan_registry=registry
        )
        self.assertEqual(
            self.run_command(protocol, b"/CLAN>"),
            ["Usage: /CLAN> <message>"],
        )
        self.make_protocol(2, "Bravo", "player", hub=self.hub)
        outsider = self.make_protocol(
            3, "Charlie", "player", hub=self.hub
        )
        self.hub.drain()
        self.assertEqual(
            self.run_command(protocol, b"/CLAN> raid tonight"),
            ["[CLAN] GMHero: raid tonight"],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {2})
        self.assertEqual(
            chat_text(pending[2][0]), "[CLAN] GMHero: raid tonight"
        )
        self.assertEqual(
            self.run_command(outsider, b"/CLAN> hello"),
            ["You are not in a clan."],
        )

    def test_clan_command_without_registry(self):
        protocol = self.make_protocol(hub=self.hub)
        self.assertEqual(
            self.run_command(protocol, b"/CLAN> hello"),
            ["You are not in a clan."],
        )

    def test_area_users_command(self):
        protocol = self.make_protocol(hub=self.hub)
        self.make_protocol(2, "Bravo", "player", hub=self.hub)
        self.make_protocol(
            3, "Charlie", "player", hub=self.hub, area=7
        )
        self.assertEqual(
            self.run_command(protocol, b"/area_users"),
            ["> Area(0) Users(2)"],
        )
        no_hub = self.make_protocol(5, "Hero", "player", hub=None)
        self.assertEqual(
            self.run_command(no_hub, b"/area_users"),
            ["> Area(0) Users(1)"],
        )

    def test_userid_command(self):
        protocol = self.make_protocol(hub=self.hub, clock=lambda: 1000)
        self.make_protocol(
            2, "Bravo", "bravo-acc", hub=self.hub, connect_time=400
        )
        self.assertEqual(
            self.run_command(protocol, b"/userid"),
            ["Usage: /userid <account>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/userid bravo-acc"),
            ["Account( bravo-acc ) Name( Bravo ) IP( 127.0.0.1 ) "
             "Online( 10 min )"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/userid nobody"),
            ["No online player found."],
        )
        no_hub = self.make_protocol(5, "Hero", "player", hub=None)
        self.assertEqual(
            self.run_command(no_hub, b"/userid PLAYER"),
            ["Account( player ) Name( Hero ) IP( 127.0.0.1 ) "
             "Online( 15 min )"],
        )

    def test_username_command(self):
        protocol = self.make_protocol(hub=self.hub)
        self.assertEqual(
            self.run_command(protocol, b"/username"),
            ["Usage: /username <character>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/username GMHero"),
            ["Account( ADMIN ) Name( GMHero ) IP( 127.0.0.1 ) "
             "Online( 15 min )"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/username Nobody"),
            ["No online player found."],
        )

    def test_usercode_command_decimal_hex_and_invalid(self):
        protocol = self.make_protocol(hub=self.hub)
        self.assertEqual(
            self.run_command(protocol, b"/usercode"),
            ["Usage: /usercode <number>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/usercode nope"),
            ["Usage: /usercode <number>"],
        )
        expected = (
            "Account( ADMIN ) Name( GMHero ) IP( 127.0.0.1 ) "
            "Online( 15 min )"
        )
        self.assertEqual(
            self.run_command(protocol, b"/usercode 1"), [expected]
        )
        self.assertEqual(
            self.run_command(protocol, b"/usercode 0x1"), [expected]
        )
        self.assertEqual(
            self.run_command(protocol, b"/usercode 2"),
            ["No online player found."],
        )

    def test_get_player_info_command(self):
        protocol = self.make_protocol(hub=self.hub)
        self.make_protocol(
            2, "Bravo", "player", hub=self.hub,
            position=(110, 200, 300),
        )
        self.make_protocol(
            3, "Charlie", "player", hub=self.hub,
            position=(50000, 200, 300),
        )
        npc_world = self.hub.npc_world
        npc_world.spawn(
            NpcDefinition(name="Smith", model_name="Smith"),
            (120, 200, 300),
            serial=0x70000001,
        )
        npc_world.spawn(
            NpcDefinition(name="Wolf", model_name="Wolf", monster=True),
            (110, 200, 300),
            serial=0x70000002,
        )
        npc_world.spawn(
            NpcDefinition(name="FarSmith", model_name="FarSmith"),
            (50000, 200, 300),
            serial=0x70000003,
        )
        for command in (b"/get_player_info", b"/get_info_player"):
            lines = self.run_command(protocol, command)
            self.assertEqual(lines[0], "> Nearby NPCs (1):")
            self.assertEqual(
                lines[1],
                "> 0x70000001 Smith (120, 200, 300)",
            )
            self.assertEqual(lines[2], "> Nearby players (1):")
            self.assertEqual(
                lines[3], "> 0x00000002 Bravo (110, 200, 300)"
            )

    def test_get_player_info_empty(self):
        protocol = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(protocol, b"/get_player_info"),
            ["> No nearby NPCs.", "> No nearby players."],
        )

    def test_localtime_command(self):
        clock = lambda: 1_000_000_000
        protocol = self.make_protocol(hub=None, clock=clock)
        tm = time.localtime(clock())
        expected = (
            f"TIME [{ServerConfig().server_code}]> "
            f"{tm.tm_year}/{tm.tm_mon}/{tm.tm_mday} "
            f"( {tm.tm_hour}:{tm.tm_min}:{tm.tm_sec} )"
        )
        self.assertEqual(
            self.run_command(protocol, b"/localtime"), [expected]
        )

    def test_get_guid_command(self):
        protocol = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(protocol, b"/get_guid"),
            ["> Guid(  ) GpCode(  ) PCRno( 0 ) GpType( 0 )"],
        )

    def test_showmetheexp_keeps_argument(self):
        protocol = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(protocol, b"/ShowMeTheExp! 42"),
            ["Experience set to start of level 42"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/ShowMeTheExp!"),
            ["Usage: /GiveMeExp! <level>"],
        )
        self.assertEqual(
            self.run_command(protocol, b"/GiveMeExp! 10"),
            ["Experience set to start of level 10"],
        )

    def test_korean_gm_aliases(self):
        protocol = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(protocol, "/귓말거부".encode()),
            ["Whisper disabled."],
        )
        self.assertTrue(protocol.state.whisper_disabled)
        self.assertEqual(
            self.run_command(protocol, "/귓말허용".encode()),
            ["Whisper enabled."],
        )
        self.assertFalse(protocol.state.whisper_disabled)
        protocol.state.premium_items[2] = protocol.clock() + 600
        self.assertEqual(
            self.run_command(protocol, "/빌링아이템초기화 2".encode()),
            ["(EXP Potion)Item Init Success"],
        )
        self.assertNotIn(2, protocol.state.premium_items)
        self.assertEqual(
            self.run_command(protocol, "/성능설정 9".encode()),
            ["Items specialized to class 9 for 1 minute"],
        )
        self.assertEqual(
            self.run_command(protocol, "/특화설정 7".encode()),
            ["Items specialized to class 7 for 1 minute"],
        )
        self.assertEqual(
            self.run_command(protocol, "/에이징내맘대로 ws220 5 2".encode()),
            ["Aged item: ws220 grade=5 class=2"],
        )
        self.assertEqual(
            self.run_command(protocol, "/내경험치내놔! 42".encode()),
            ["Experience set to start of level 42"],
        )
        self.assertEqual(
            self.run_command(protocol, "/코드정보 1".encode()),
            [
                "Account( ADMIN ) Name( GMHero ) IP( 127.0.0.1 ) "
                "Online( 15 min )"
            ],
        )
        self.assertEqual(
            self.run_command(protocol, "/계정정보 ADMIN".encode()),
            [
                "Account( ADMIN ) Name( GMHero ) IP( 127.0.0.1 ) "
                "Online( 15 min )"
            ],
        )
        self.assertEqual(
            self.run_command(protocol, "/이름정보 GMHero".encode()),
            [
                "Account( ADMIN ) Name( GMHero ) IP( 127.0.0.1 ) "
                "Online( 15 min )"
            ],
        )
        self.assertEqual(
            self.run_command(protocol, "/접근 Nobody".encode()),
            ["Warped to Nobody"],
        )
        self.assertEqual(
            self.run_command(protocol, "/호출 Nobody".encode()),
            ["Nobody brought to you"],
        )
        self.assertEqual(
            self.run_command(protocol, "/위치 Tester".encode()),
            ["Tester location not tracked"],
        )
        self.assertEqual(
            self.run_command(protocol, "/소켓".encode()),
            ["Users: 1, Monsters: 0"],
        )
        player = self.make_protocol(2, "Hero", "player", hub=None)
        for command in (
            "/빌링아이템초기화 2",
            "/에이징내맘대로 ws220 5 2",
            "/접근 Nobody",
            "/호출 Nobody",
            "/위치 Tester",
        ):
            self.assertEqual(
                self.run_command(player, command.encode()),
                ["Access denied."],
                command,
            )

    def test_party_chat_commands(self):
        protocol = self.make_protocol(
            hub=self.hub, party_registry=self.party_registry
        )
        bravo = self.make_protocol(
            2,
            "Bravo",
            "player",
            hub=self.hub,
            party_registry=self.party_registry,
        )
        self.hub.drain()
        self.assertEqual(
            self.run_command(protocol, "//동료 Bravo".encode()),
            ["Party request sent to Bravo."],
        )
        packet = self.hub.drain()[2][0]
        self.assertEqual(
            struct.unpack_from("<4i", packet, 0)[1],
            p.SM_TRANSCODE_PARTY_REQUEST,
        )
        self.assertIsNotNone(self.party_registry.accept(1, 2))
        self.hub.drain()
        self.assertEqual(
            self.run_command(protocol, "//동료정보".encode()),
            [
                "Party: state=member, master(GMHero), "
                "members(GMHero/Bravo/)"
            ],
        )
        self.assertEqual(
            self.run_command(protocol, "//동료이임 Bravo".encode()),
            ["Party leadership transferred to Bravo."],
        )
        packets = self.hub.drain()
        self.assertEqual(set(packets), {1, 2})
        self.assertEqual(
            self.run_command(protocol, "//동료해산".encode()),
            ["Only the party master can disband the party."],
        )
        self.assertEqual(
            self.run_command(bravo, "//동료해산".encode()),
            ["Party disbanded."],
        )
        packets = self.hub.drain()
        for serial in (1, 2):
            codes = [
                struct.unpack_from("<i", item, 4)[0]
                for item in packets[serial]
            ]
            self.assertIn(p.SM_TRANSCODE_PARTY_RELEASE, codes)
        self.assertIsNone(self.party_registry.party_of(1))
        self.assertEqual(
            self.run_command(protocol, "//동료정보".encode()),
            ["Party: none"],
        )

        self.party_registry.invite(1, 2)
        self.party_registry.accept(1, 2)
        self.hub.drain()
        self.assertEqual(
            self.run_command(protocol, "//동료추방".encode()),
            ["Usage: //동료추방 <name>"],
        )
        self.assertEqual(
            self.run_command(protocol, "//동료추방 Nobody".encode()),
            ["Nobody is not online."],
        )
        self.assertEqual(
            self.run_command(protocol, "//동료추방 Bravo".encode()),
            ["Kicked Bravo from the party."],
        )
        self.assertIsNone(self.party_registry.party_of(2))
        packets = self.hub.drain()
        self.assertEqual(
            struct.unpack_from("<i", packets[2][0], 4)[0],
            p.SM_TRANSCODE_PARTY_RELEASE,
        )
        self.party_registry.invite(1, 2)
        self.party_registry.accept(1, 2)
        self.hub.drain()
        self.assertEqual(
            self.run_command(bravo, "//동료탈퇴".encode()),
            ["Left the party."],
        )
        self.assertIsNone(self.party_registry.party_of(2))
        self.assertEqual(self.party_registry.party_of(1).members, [1])
        packets = self.hub.drain()
        self.assertEqual(
            struct.unpack_from("<i", packets[2][0], 4)[0],
            p.SM_TRANSCODE_PARTY_RELEASE,
        )
        self.assertEqual(
            self.run_command(protocol, "//동료탈퇴".encode()),
            ["Left the party."],
        )
        self.assertIsNone(self.party_registry.party_of(1))
        self.assertEqual(
            self.run_command(protocol, "//동료탈퇴".encode()),
            ["You are not in a party."],
        )
        self.assertEqual(
            self.run_command(protocol, "//동료이임".encode()),
            ["You are not in a party."],
        )
        no_hub = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(no_hub, "//동료정보".encode()),
            ["Party system is unavailable."],
        )

    def test_connection_limit_client_codes_and_grant_admin(self):
        fake_server = SimpleNamespace(max_users=100)
        config = ServerConfig()
        admin = self.make_protocol(
            hub=self.hub, server=fake_server, config=config
        )
        target = self.make_protocol(
            2, "Bravo", "player", hub=self.hub, config=config
        )
        player = self.make_protocol(
            3, "Charlie", "player", hub=self.hub, config=config
        )
        self.hub.drain()

        self.assertEqual(
            self.run_command(admin, "/접속제한인원".encode()),
            ["Connection limit: 100."],
        )
        self.assertEqual(
            self.run_command(admin, "/접속제한인원 25".encode()),
            ["Connection limit set to 25."],
        )
        self.assertEqual(fake_server.max_users, 25)
        self.assertEqual(
            self.run_command(admin, "/접속제한인원 0".encode()),
            ["Connection limit must be >= 1."],
        )
        self.assertEqual(fake_server.max_users, 25)
        self.assertEqual(
            self.run_command(admin, "/접속제한인원 nope".encode()),
            ["Usage: /접속제한인원 [limit]"],
        )
        fallback = self.make_protocol(hub=None)
        self.assertEqual(
            self.run_command(fallback, "/접속제한인원".encode()),
            ["Connection limit: unlimited."],
        )
        self.assertEqual(
            self.run_command(fallback, "/접속제한인원 7".encode()),
            ["Connection limit set to 7."],
        )
        self.assertEqual(fallback.config.max_users, 7)
        for command in (
            "/접속제한인원 10".encode(),
            "/접속가능코드 1234".encode(),
            "/권한부여 Bravo".encode(),
        ):
            self.assertEqual(
                self.run_command(player, command), ["Access denied."]
            )

        self.assertEqual(admin.config.client_checksums, [])
        self.assertTrue(admin._client_check_allowed(0xDEAD))
        self.assertEqual(
            self.run_command(admin, "/접속가능코드 1234".encode()),
            ["Client check code 1 added (1234)."],
        )
        self.assertEqual(
            self.run_command(admin, "/접속가능코드 0x10".encode()),
            ["Client check code 2 added (16)."],
        )
        self.assertEqual(admin.config.client_checksums, [1234, 16])
        admin.config.client_checksums = list(range(32))
        self.assertEqual(
            self.run_command(admin, "/접속가능코드 99".encode()),
            ["Client check code list is full."],
        )
        self.assertEqual(
            self.run_command(admin, "/접속가능코드".encode()),
            ["Client check codes cleared."],
        )
        self.assertEqual(admin.config.client_checksums, [])
        self.assertEqual(
            self.run_command(admin, "/접속가능코드 abc".encode()),
            ["Usage: /접속가능코드 [code]"],
        )

        admin.config.client_checksums = [1234]
        self.assertTrue(admin._client_check_allowed(9999))
        self.assertTrue(target._client_check_allowed(1234))
        self.assertFalse(target._client_check_allowed(9999))
        packet = struct.pack(
            "<iiII",
            32,
            p.SM_TRANSCODE_PROCESSINFO,
            0x11112222,
            9999,
        ) + b"game.exe\x00"
        with self.assertLogs(
            "priston.server.session", level="WARNING"
        ) as logs:
            self.assertEqual(target._handle_process_info(packet), [])
        self.assertIn("checksum rejected", "\n".join(logs.output))
        with self.assertNoLogs("priston.server.session", level="WARNING"):
            self.assertEqual(
                target._handle_process_info(
                    struct.pack(
                        "<iiII",
                        32,
                        p.SM_TRANSCODE_PROCESSINFO,
                        0x11112222,
                        1234,
                    )
                    + b"game.exe\x00"
                ),
                [],
            )

        self.assertEqual(target._admin_level(), 1)
        self.assertEqual(
            self.run_command(admin, "/권한부여 Bravo".encode()),
            ["> Admin level 5 granted to Bravo."],
        )
        self.assertEqual(target.state.admin_grant_level, 5)
        self.assertEqual(target._admin_level(), 5)
        self.assertIn(
            "Position: x=100 y=200 z=300 area=0x00000000",
            self.run_command(target, b"/pos")[0],
        )
        packets = self.hub.drain()
        self.assertEqual(
            chat_text(packets[2][0]),
            "Admin level 5 granted to Bravo.",
        )
        target.state.reset()
        self.assertEqual(target.state.admin_grant_level, 0)
        self.assertEqual(target._admin_level(), 1)
        self.assertEqual(
            self.run_command(admin, "/권한부여 Nobody".encode()),
            ["Nobody is not online."],
        )
        self.assertEqual(
            self.run_command(admin, "/권한부여".encode()),
            ["Usage: /권한부여 <name>"],
        )

    def test_camera_wave_browser_commands(self):
        protocol = self.make_protocol(hub=None)
        for command in (b"/camera_wave_off", b"/camera_wave_on"):
            lines = self.run_command(protocol, command)
            self.assertIn("executed (client-side", lines[0])


if __name__ == "__main__":
    unittest.main()
