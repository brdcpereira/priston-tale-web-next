import base64
import itertools
import json
import random
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.admin import AdminPolicy  # noqa: E402
from server.anticheat import (  # noqa: E402
    AnticheatConfig,
    MovementLedger,
    RateAuditLog,
    RateTracker,
    ShadowTracker,
)
from server.compression import encode_compress  # noqa: E402
from server.config import ServerConfig, ServerEndpoint  # noqa: E402
from server.currency import CURRENCY_UNIT  # noqa: E402
from server.drops import DropEntry, DropGroup, DropLedger  # noqa: E402
from server.item_info import (  # noqa: E402
    ITEM_INFO_MONEY_OFFSET,
    MONEY_ITEM_CODE,
    ItemInfo,
    item_checksum,
)
from server.item_recovery import ItemRecoveryLog, ItemSnapshot  # noqa: E402
from server.passwords import OfflinePasswordStore  # noqa: E402
from server.party import PartyRegistry  # noqa: E402
from server.progress import PrestigeLedger, PrestigeState  # noqa: E402
from server.session import GameProtocol, SessionState  # noqa: E402
from server.session import MONEY_MAX  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.world import (  # noqa: E402
    MOTION_STATE_DEAD,
    MonsterDamage,
    NpcDefinition,
    WorldSpawner,
)
from server.world_hub import WorldHub  # noqa: E402


def login_packet(user_id, password=""):
    return p.pack_char_command2(
        p.SM_TRANSCODE_ID_GETUSERINFO,
        user_id=user_id,
        name=password,
    )


def char_packet(code, name, *, lparam=0, wparam=0, sparam=0, user_id=""):
    return p.pack_char_command2(
        code,
        lparam=lparam,
        wparam=wparam,
        sparam=sparam,
        user_id=user_id,
        name=name,
    )


def make_player_info_packet(
    *,
    name="Hero",
    serial=77,
    outer_serial=0,
    x=10,
    y=20,
    z=30,
    ax=1,
    ay=2,
    az=3,
    state=4,
):
    data = bytearray(504)
    struct.pack_into("<ii", data, 0, 504, p.SM_TRANSCODE_PLAYERINFO)
    data[8:40] = p.encode_cstr(name, 32)
    data[40:104] = p.encode_cstr("m1", 64)
    data[104:164] = p.encode_cstr("m2", 60)
    struct.pack_into("<I", data, 8 + 160, serial)
    struct.pack_into("<I7i", data, 8 + p.SM_CHAR_INFO_SIZE,
                     outer_serial, x, y, z, ax, ay, az, state)
    return bytes(data)



_ATTACK_SEQUENCE = itertools.count(1)


def attack_damage_packet(
    attacker,
    target,
    power_low=1,
    power_high=1,
    attack_count=None,
    attack_time=None,
):
    if attack_count is None:
        attack_count = next(_ATTACK_SEQUENCE)
    if attack_time is None:
        attack_time = attack_count
    data = bytearray(p.TRANS_ATTACK_DAMAGE_SIZE)
    struct.pack_into(
        "<iiIII",
        data,
        0,
        p.TRANS_ATTACK_DAMAGE_SIZE,
        p.SM_TRANSCODE_ATTACK_DAMAGE,
        0,
        attacker,
        target,
    )
    struct.pack_into("<5i", data, 20, 0, 0, 0, 0, 0)
    struct.pack_into("<2h", data, 40, power_low, power_high)
    struct.pack_into("<I", data, 56, attack_time)
    struct.pack_into("<i", data, 60, attack_count)
    return bytes(data)


def make_clan_mark_bmp():
    data = bytearray(p.CLAN_MARK_FILE_SIZE)
    data[0:2] = b"BM"
    struct.pack_into("<I", data, 10, 54)
    struct.pack_into("<I", data, 14, 40)
    struct.pack_into("<ii", data, 18, 32, 32)
    struct.pack_into("<HH", data, 26, 1, 24)
    struct.pack_into("<I", data, 30, 0)
    return bytes(data)


class SessionStateTests(unittest.TestCase):
    def test_allocate_and_reset(self):
        state = SessionState()
        self.assertEqual(state.allocate_object_serial(), 1)
        self.assertEqual(state.allocate_object_serial(), 1)
        state.account = "player"
        state.character = "Hero"
        state.authenticated = True
        state.object_serial = 77
        state.in_world = True
        state.world_position = (1, 2, 3)
        state.world_angle = (4, 5, 6)
        state.world_state = 7
        state.process_ip = 8
        state.process_check_sum = 9
        state.process_path = "game.exe"
        state.play_timer_max = 10
        state.time_check_counter = 11
        state.using_items = (p.UsingItem(1, (2,) * 8),)
        state.using_items2 = (p.UsingItem(3, (4,) * 8),)
        state.network_quality = 2
        state.continue_object_serial = 77
        state.blacklist_report = p.unpack_command(p.pack_command(1))
        state.play_data = p.parse_play_data(
            struct.pack(
                "<iiIIii2hI2h4s4s",
                44,
                p.SM_TRANSCODE_TRANSPLAYDATA,
                1,
                2,
                0,
                0,
                3,
                4,
                5,
                6,
                7,
                b"\x00" * 4,
                b"\x00" * 4,
            )
        )
        state.total_exp_money = p.parse_total_exp_money(
            struct.pack("<11i", 44, p.SM_TRANSCODE_CHECK_EXPMONEY, *([0] * 9))
        )
        clan_request = p.pack_clan_web(
            p.SM_TRANSCODE_CLAN_WEBREQ, 3, b"/ServerMain/isClanMember.asp"
        )
        state.clan_web_request = p.parse_clan_web(clan_request)
        state.clan_ui_request = p.parse_clan_web(
            p.pack_clan_web(p.SM_TRANSCODE_CLAN_UIREQ, 4, b"list\x00")
        )
        state.clan_mark = make_clan_mark_bmp()
        state.world_area = 0xFFFFFFFE
        state.life = 75
        state.life_max = 100
        state.chat_message = b"hello"
        self.assertEqual(state.allocate_object_serial(), 77)
        state.reset()
        self.assertEqual(state, SessionState())

    def test_record_weight_uses_potion_count(self):
        def item(code, count, weight):
            return p.RecordItem(
                item_count=count,
                x=0,
                y=0,
                position=0,
                info=b"",
                code=code,
                head=1,
                checksum=2,
                price=10,
                weight=weight,
                name="",
            )

        self.assertEqual(
            GameProtocol._record_weight(
                (
                    item(0x04030100, 3, 1),
                    item(0x01010100, 1, 5),
                    item(0x04020100, 0, 1),
                )
            ),
            9,
        )


class GameProtocolTestBase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.protocol = self.make_protocol()

    def tearDown(self):
        self._tmp.cleanup()

    def make_protocol(self, **kwargs):
        options = {
            "config": kwargs.pop("config", self.config),
            "storage": self.storage,
            "clock": kwargs.pop("clock", lambda: 123456),
        }
        options.update(kwargs)
        return GameProtocol(**options)

    def login(self, user_id="player", password="", protocol=None):
        protocol = protocol or self.protocol
        return protocol.handle_packet(login_packet(user_id, password))

    def setup_character(self, name="Hero", **protocol_kwargs):
        protocol = self.make_protocol(**protocol_kwargs) if protocol_kwargs else self.protocol
        self.login("player", protocol=protocol)
        replies = protocol.handle_packet(
            char_packet(p.SM_TRANSCODE_INSRECORDDATA, name)
        )
        self.assertEqual(len(replies), 1)
        self.assertEqual(p.unpack_char_command2(replies[0]).wparam, 1)
        return protocol


class LoginHandlerTests(GameProtocolTestBase):
    def test_dispatch_and_errors(self):
        with self.assertRaises(p.ProtocolError):
            self.protocol.handle_packet(b"\x00" * 7)
        self.assertEqual(self.protocol.handle_packet(p.pack_command(999)), [])

    def test_in_world_packet_requires_login(self):
        protocol = GameProtocol(self.config, self.storage)
        self.assertEqual(
            protocol.handle_packet(
                p.pack_command(p.SM_TRANSCODE_SET_OBJSERIAL, wparam=1)
            ),
            [],
        )
        self.assertEqual(protocol.state.object_serial, 0)

    def test_login_success_without_servers(self):
        replies = self.login("")
        self.assertEqual(len(replies), 1)
        info = p.unpack_user_char_info(replies[0])
        self.assertEqual(info.user_id, "player")
        self.assertEqual(info.play_user_count, 0)
        self.assertTrue(self.protocol.state.authenticated)
        self.assertEqual(self.protocol.state.account, "player")
        self.assertIsNone(self.protocol.state.character)
        self.assertTrue(self.storage.account_path("player").exists())

    def test_login_accepts_legacy_encrypted_packet(self):
        packet = login_packet("player", "secret")
        encoded = p.encode_packet(packet, key=0x4321, packet_count=0x10)
        replies = self.protocol.handle_packet(encoded)
        self.assertEqual(len(replies), 1)
        info = p.unpack_user_char_info(replies[0])
        self.assertEqual(info.user_id, "player")
        self.assertTrue(self.protocol.state.authenticated)

    def test_login_rejects_bad_encrypted_packet(self):
        encoded = bytearray(p.encode_packet(login_packet("player", "secret")))
        encoded[4] ^= 0xFF
        with self.assertRaises(p.ProtocolError):
            self.protocol.handle_packet(bytes(encoded))

    def test_login_success_with_characters_and_servers(self):
        self.storage.ensure_account("player")
        self.storage.create_character("player", "Hero")
        self.storage.save_record("Hero", p.build_record(size=16384, name="Hero", level=9))
        config = ServerConfig()
        config.offline_mode = True
        config.server_name = "WebPT"
        config.enable_christmas = True
        config.game_servers = [ServerEndpoint("WebPT", "1.1.1.1", "", "")]
        config.clan_servers = [ServerEndpoint("Clan", "ingame", "", "")]
        protocol = self.make_protocol(config=config)
        replies = self.login("player", protocol=protocol)
        self.assertEqual(len(replies), 3)
        info = p.unpack_user_char_info(replies[0])
        self.assertEqual(info.play_user_count, 1)
        self.assertEqual(info.characters[0].name, "Hero")
        self.assertEqual(info.characters[0].level, 9)
        events = p.unpack_command(replies[1])
        self.assertEqual(events.code, p.SM_TRANSCODE_PT_EVENTS)
        self.assertEqual(events.wparam, 1)
        server_list = p.unpack_server_list(replies[2])
        self.assertEqual(server_list.server_name, "WebPT")
        self.assertEqual(server_list.server_count, 1)
        self.assertEqual(server_list.clan_server_count, 1)

    def test_login_failures(self):
        config = ServerConfig()
        config.offline_mode = False
        protocol = self.make_protocol(config=config)
        reply = protocol.handle_packet(login_packet("", ""))
        command = p.unpack_command(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_FAILCONNECT)
        self.assertEqual((command.wparam, command.lparam, command.eparam), (0, 0, 1))
        self.assertFalse(protocol.state.authenticated)

        reply = self.protocol.handle_packet(login_packet("a/b", ""))
        command = p.unpack_command(reply[0])
        self.assertEqual((command.wparam, command.lparam, command.eparam), (0, 0, 1))

        self.protocol.state.account = "old"
        self.protocol.state.authenticated = True
        reply = self.protocol.handle_packet(login_packet("a/b", ""))
        command = p.unpack_command(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_FAILCONNECT)
        self.assertFalse(self.protocol.state.authenticated)
        self.assertIsNone(self.protocol.state.account)

    def test_login_storage_error(self):
        with mock.patch.object(
            self.storage, "list_characters", side_effect=OSError("boom")
        ):
            reply = self.login("player")
        command = p.unpack_command(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_FAILCONNECT)
        self.assertEqual((command.wparam, command.lparam, command.eparam), (0, 0, 1))
        self.assertFalse(self.protocol.state.authenticated)

    def test_offline_passwords(self):
        config = ServerConfig()
        config.offline_mode = True
        config.offline_passwords = True
        password_store = OfflinePasswordStore(self.root)
        protocol = self.make_protocol(
            config=config, password_store=password_store
        )
        reply = self.login("player", "secret", protocol=protocol)
        self.assertEqual(p.unpack_user_char_info(reply[0]).user_id, "player")
        self.assertEqual(
            password_store.file_path("player").read_bytes(), b"8881CF923F7CDE7C"
        )
        protocol.state.reset()
        reply = self.login("player", "wrong", protocol=protocol)
        command = p.unpack_command(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_FAILCONNECT)
        self.assertEqual((command.wparam, command.lparam, command.eparam), (-2, 0, 2))
        self.assertFalse(protocol.state.authenticated)
        reply = self.login("player", "secret", protocol=protocol)
        self.assertEqual(p.unpack_user_char_info(reply[0]).user_id, "player")

    def test_handle_bytes_partial_and_multiple(self):
        packet = login_packet("player")
        replies, rest = self.protocol.handle_bytes(packet[:10])
        self.assertEqual(replies, [])
        self.assertEqual(rest, packet[:10])
        replies, rest = self.protocol.handle_bytes(rest + packet[10:] + packet[:5])
        self.assertEqual(len(replies), 1)
        self.assertEqual(rest, packet[:5])


class CharacterCommandHandlerTests(GameProtocolTestBase):
    def test_insert_requires_login(self):
        reply = self.protocol.handle_packet(
            char_packet(p.SM_TRANSCODE_INSRECORDDATA, "Hero")
        )
        command = p.unpack_char_command2(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_INSRECORDDATA)
        self.assertEqual(command.wparam, 0)
        self.assertEqual(command.name, "Hero")

    def test_insert_success_and_failure(self):
        self.login()
        packet = char_packet(
            p.SM_TRANSCODE_INSRECORDDATA,
            "Hero",
            lparam=1,
            wparam=2,
            sparam=3,
            user_id="uid",
        )
        reply = self.protocol.handle_packet(packet)
        self.assertEqual(len(reply), 1)
        self.assertEqual(len(reply[0]), 84)
        command = p.unpack_char_command2(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_INSRECORDDATA)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (1, 1, 3))
        self.assertEqual(command.user_id, "uid")
        self.assertEqual(command.name, "Hero")
        self.assertEqual(self.protocol.state.character, "Hero")
        self.assertTrue(self.storage.record_path("Hero").exists())
        reply = self.protocol.handle_packet(
            char_packet(p.SM_TRANSCODE_INSRECORDDATA, "Hero")
        )
        self.assertEqual(p.unpack_char_command2(reply[0]).wparam, 0)

    def test_delete_checks_state_and_account(self):
        self.assertEqual(
            self.protocol.handle_packet(
                char_packet(p.SM_TRANSCODE_DELRECORDDATA, "Hero")
            ),
            [],
        )
        self.setup_character("Hero")
        self.protocol.state.character = "Hero"
        self.assertEqual(
            self.protocol.handle_packet(
                char_packet(
                    p.SM_TRANSCODE_DELRECORDDATA, "Hero", user_id="other"
                )
            ),
            [],
        )
        self.assertTrue(self.storage.record_path("Hero").exists())
        self.assertEqual(
            self.protocol.handle_packet(
                char_packet(p.SM_TRANSCODE_DELRECORDDATA, "hero", user_id="")
            ),
            [],
        )
        self.assertFalse(self.storage.record_path("Hero").exists())
        self.assertIsNone(self.protocol.state.character)
        self.assertIsNone(
            self.storage.account_character_name("player", "Hero")
        )

    def test_is_data(self):
        for name, expected in (("", 1), ("Hero", 0), ("bad/name", 1)):
            reply = self.protocol.handle_packet(
                char_packet(p.SM_TRANSCODE_ISRECORDDATA, name, sparam=9)
            )
            command = p.unpack_char_command2(reply[0])
            self.assertEqual(command.code, p.SM_TRANSCODE_ISRECORDDATA)
            self.assertEqual(command.wparam, expected)
            self.assertEqual(command.sparam, 9)
            self.assertEqual(command.name, name)

    def test_get_record_requires_login(self):
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_char_command(p.SM_TRANSCODE_GETRECORDDATA, name="Hero")
            ),
            [],
        )

    def test_get_record_failure_wraps_safe_key(self):
        self.login()
        self.protocol.state.object_serial = 77
        self.protocol.state.character = "Hero"
        reply = self.protocol.handle_packet(
            p.pack_char_command(
                p.SM_TRANSCODE_GETRECORDDATA, name="Hero"
            )
        )
        failure = p.unpack_char_command(reply[0])
        self.assertEqual(
            failure.lparam & 0xFFFFFFFF,
            p.login_safe_key(77, char_name="Hero"),
        )

    def test_get_record_not_owned_or_placeholder(self):
        self.login()
        command = p.pack_char_command(
            p.SM_TRANSCODE_GETRECORDDATA,
            lparam=1,
            wparam=2,
            sparam=3,
            name="Hero",
        )
        reply = self.protocol.handle_packet(command)
        failure = p.unpack_char_command(reply[0])
        self.assertEqual(failure.code, p.SM_TRANSCODE_FAILRECORDDATA)
        self.assertEqual(failure.wparam, 1)
        self.assertEqual(
            failure.lparam, p.login_safe_key(1, char_name="")
        )
        self.assertEqual(failure.sparam, 3)
        self.assertEqual(failure.name, "Hero")
        self.assertEqual(self.protocol.state.object_serial, 1)

        self.storage.ensure_account("player")
        self.storage.create_character("player", "Hero")
        reply = self.protocol.handle_packet(command)
        failure = p.unpack_char_command(reply[0])
        self.assertEqual(failure.code, p.SM_TRANSCODE_FAILRECORDDATA)
        self.assertEqual(failure.wparam, 1)
        self.assertEqual(
            failure.lparam, p.login_safe_key(1, char_name="Hero")
        )
        self.assertEqual(self.protocol.state.character, "Hero")

    def test_get_record_loads_quests_by_canonical_name(self):
        protocol = self.setup_character("Hero")
        self.storage.save_record(
            "Hero", p.build_record(size=16384, name="Hero")
        )
        self.storage.save_quest_state(
            "Hero", {"active": [], "completed": [1]}
        )
        protocol.state.quests.reset()
        reply = protocol.handle_packet(
            p.pack_char_command(
                p.SM_TRANSCODE_GETRECORDDATA, name="hero"
            )
        )
        self.assertTrue(reply)
        self.assertIn(1, protocol.state.quests.completed)

    def test_switching_character_clears_inventory(self):
        self.login()
        self.storage.create_character("player", "Hero")
        self.storage.create_character("player", "Mage")
        self.storage.save_record(
            "Hero", p.build_record(size=16384, name="Hero")
        )
        self.storage.save_record(
            "Mage", p.build_record(size=16384, name="Mage")
        )
        self.protocol.handle_packet(
            p.pack_char_command(p.SM_TRANSCODE_GETRECORDDATA, name="Hero")
        )
        self.protocol.state.inventory.apply_using_items(
            (p.UsingItem(0x01050003, (2, 0, 0, 0, 0, 0, 0, 0)),),
            "equipped",
        )
        self.assertEqual(
            self.protocol.state.inventory.count("equipped"), 1
        )
        self.protocol.handle_packet(
            p.pack_char_command(p.SM_TRANSCODE_GETRECORDDATA, name="Mage")
        )
        self.assertEqual(
            self.protocol.state.inventory.count("equipped"), 0
        )

    def test_get_record_success(self):
        self.storage.ensure_account("player")
        self.storage.create_character("player", "Hero")
        record = p.build_record(
            size=20000,
            name="Hero",
            level=22,
            pos_x=1,
            pos_z=2,
            save_time=99,
        )
        self.storage.save_record("Hero", record)
        self.login()
        self.protocol.assembler._started = True
        self.protocol.assembler._last_part = 5
        replies = self.protocol.handle_packet(
            p.pack_char_command(
                p.SM_TRANSCODE_GETRECORDDATA, name="hero"
            )
        )
        self.assertEqual(self.protocol.state.character, "Hero")
        self.assertFalse(self.protocol.assembler._started)
        expected = self.storage.load_character_record("player", "Hero")
        assert expected is not None
        assembler = p.RecordAssembler()
        result = None
        for reply in replies:
            chunk = p.unpack_record_chunk(reply)
            self.assertEqual(chunk.code, p.SM_TRANSCODE_RECORDDATA)
            result = assembler.feed(chunk)
        assert result is not None
        self.assertEqual(result[: len(expected)], expected[: len(expected)])


class PartyDropTests(GameProtocolTestBase):
    def make_pair(self, *, share=True, distance=0):
        hub = WorldHub()
        party = PartyRegistry()
        ledger = DropLedger(self.root / "drops.jsonl")
        first = self.make_protocol(
            world_hub=hub,
            party_registry=party,
            drop_ledger=ledger,
            rng=random.Random(7),
        )
        second = self.make_protocol(
            world_hub=hub,
            party_registry=party,
            drop_ledger=ledger,
            rng=random.Random(8),
        )
        for protocol, serial, name, x in (
            (first, 100, "Alpha", 0),
            (second, 200, "Beta", distance),
        ):
            protocol.state.authenticated = True
            protocol.state.object_serial = serial
            protocol.state.character = name
            protocol.state.account = "acc" + name
            protocol.state.world_position = (x, 0, 0)
            info = bytearray(p.SM_CHAR_INFO_SIZE)
            info[0:32] = p.encode_cstr(name, 32)
            hub.register(
                serial, name, bytes(info), (x, 0, 0), connection=protocol
            )
        party.invite(100, 200)
        party.accept(100, 200)
        first.config.enable_partyitem = share
        return first, second, ledger

    @staticmethod
    def kill(protocol, drops=(), exp_reward=0, drop_groups=()):
        protocol._npc_world().spawn(
            NpcDefinition(
                "Mob",
                "m.ini",
                monster=True,
                life_max=1,
                drops=drops,
                drop_groups=drop_groups,
                exp_reward=exp_reward,
            ),
            (0, 0, 0),
            serial=9,
        )
        return protocol.handle_packet(
            attack_damage_packet(
                protocol.state.object_serial, 9, 5, 9
            )
        )

    def test_party_exp_sharing(self):
        first, second, _ledger = self.make_pair()
        hub = first.world_hub
        assert hub is not None
        hub.drain()
        replies = self.kill(first, exp_reward=30)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_ADDEXP)
        self.assertEqual((command.wparam, command.lparam), (15, 9))
        self.assertEqual(
            command.sparam, (15 * 3 + 9 * 13) * 2002
        )
        peer_packets = hub.drain().get(200, [])
        peer_commands = [
            p.unpack_command(packet) for packet in peer_packets
        ]
        shared = [
            item
            for item in peer_commands
            if item.code == p.SM_TRANSCODE_ADDEXP_PARTY
        ]
        self.assertEqual(len(shared), 1)
        self.assertEqual(
            (shared[0].wparam, shared[0].lparam), (15, 9)
        )

    def test_party_shares_drop(self):
        first, second, ledger = self.make_pair()
        self.kill(first, (DropEntry(0x04020100, chance=100),))
        counts = (
            first.state.shop_ledger.count(0x04020100),
            second.state.shop_ledger.count(0x04020100),
        )
        self.assertEqual(sum(counts), 1)
        record = ledger.entries()[0]
        self.assertEqual(record.source, "drop")
        self.assertEqual(
            record.character, "Alpha" if counts[0] else "Beta"
        )

    def test_drop_group_awards_one_item(self):
        first, second, ledger = self.make_pair()
        self.kill(
            first,
            drop_groups=(
                DropGroup(chance=10000, items=(0x04020100,)),
            ),
        )
        counts = (
            first.state.shop_ledger.count(0x04020100),
            second.state.shop_ledger.count(0x04020100),
        )
        self.assertEqual(sum(counts), 1)
        self.assertEqual(ledger.entries()[0].source, "drop")

    def test_money_drop_group_sends_coin_to_one_member(self):
        first, second, ledger = self.make_pair()
        first.state.character_money = 5
        second.state.character_money = 5
        self.kill(
            first,
            drop_groups=(
                DropGroup(
                    chance=10000, money_min=10, money_max=10
                ),
            ),
        )
        coins = len(first.ground_items) + len(second.ground_items)
        self.assertEqual(coins, 1)
        registry = (
            first.ground_items
            if len(first.ground_items)
            else second.ground_items
        )
        coin = registry.snapshot((0, 0, 0), 100)[0]
        self.assertEqual(coin.code, MONEY_ITEM_CODE)
        self.assertEqual(coin.money, 10)
        record = ledger.entries()[0]
        self.assertEqual(record.source, "drop-money")
        self.assertTrue(record.delivered)

    def test_party_sharing_disabled_keeps_item_with_killer(self):
        first, second, _ledger = self.make_pair(share=False)
        self.kill(first, (DropEntry(0x04020100, chance=100),))
        self.assertEqual(
            first.state.shop_ledger.count(0x04020100), 1
        )
        self.assertEqual(second.state.shop_ledger.count(0x04020100), 0)

    def test_party_sharing_respects_distance(self):
        first, second, _ledger = self.make_pair(distance=100000)
        self.kill(first, (DropEntry(0x04020100, chance=100),))
        self.assertEqual(
            first.state.shop_ledger.count(0x04020100), 1
        )
        self.assertEqual(second.state.shop_ledger.count(0x04020100), 0)

    def test_party_sharing_falls_back_when_member_cannot_carry(self):
        first, second, _ledger = self.make_pair()
        second.state.weight = 1000
        second.state.weight_max = 1
        self.kill(first, (DropEntry(0x04020100, chance=100),))
        self.assertEqual(
            first.state.shop_ledger.count(0x04020100), 1
        )
        self.assertEqual(second.state.shop_ledger.count(0x04020100), 0)


class RecordDataHandlerTests(GameProtocolTestBase):
    def record_packet(self, name="Hero", **kwargs):
        record = p.build_record(size=16384, name=name, **kwargs)
        return record, [chunk.to_bytes() for chunk in p.record_chunks(record)]

    def test_record_requires_login_and_missing_character(self):
        packet = self.record_packet()[1][0]
        self.assertEqual(self.protocol.handle_packet(packet), [])
        self.login()
        complete = b"".join(self.record_packet()[1])
        # One packet cannot contain the whole record; feed the assembled payload
        # through a single synthetic chunk to cover the missing-character branch.
        _, packets_missing = self.record_packet()
        reply = []
        for packet in packets_missing:
            reply = self.protocol.handle_packet(packet)
        self.assertEqual(len(reply), 1)
        self.assertEqual(
            p.unpack_command(reply[0]).code, p.SM_TRANSCODE_RECORDRESULT
        )
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)

    def test_record_save_success_and_save_time(self):
        protocol = self.setup_character("Hero", clock=lambda: 0xFFFFFFFF)
        record, packets = self.record_packet("Hero", level=12, money=555)
        self.assertGreater(len(packets), 1)
        for packet in packets[:-1]:
            self.assertEqual(protocol.handle_packet(packet), [])
        reply = protocol.handle_packet(packets[-1])
        self.assertEqual(len(reply), 1)
        result = p.unpack_command(reply[0])
        self.assertEqual(result.code, p.SM_TRANSCODE_RECORDRESULT)
        self.assertEqual(result.wparam, 1)
        self.assertEqual(len(reply[0]), p.SM_TRANS_COMMAND_SIZE)
        stored = self.storage.record_path("Hero").read_bytes()
        self.assertEqual(len(stored), 16384)
        header = p.parse_record_header(stored)
        self.assertEqual(header.save_time, 0x7FFFFFFF)
        self.assertEqual(header.level, 12)
        self.assertEqual(header.money, 555)
        # The placeholder created by insertion is backed up on the first save.
        self.assertTrue(self.storage.backup_path("Hero").exists())

        for packet in self.record_packet("Hero", money=999)[1]:
            second = protocol.handle_packet(packet)
        self.assertEqual(p.unpack_command(second[0]).wparam, 1)

    def test_record_skill_issues_are_logged(self):
        protocol = self.setup_character("Hero")
        _record, packets = self.record_packet(
            "Hero",
            level=100,
            skill_points=(0, 11) + (0,) * 14,
        )
        with self.assertLogs(
            "priston.server.session", level="WARNING"
        ) as logs:
            reply = []
            for packet in packets:
                reply = protocol.handle_packet(packet)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 1)
        self.assertIn("skill[1]=11>10", protocol.state.skill_issues)
        self.assertTrue(
            any("skill point issues" in line for line in logs.output)
        )

    def test_record_valid_skills_have_no_issues(self):
        protocol = self.setup_character("Hero")
        _record, packets = self.record_packet(
            "Hero",
            level=100,
            skill_points=(0, 5) + (0,) * 14,
            tier5_points=(3, 0, 0, 0),
        )
        for packet in packets:
            protocol.handle_packet(packet)
        self.assertEqual(protocol.state.skill_issues, ())

    def test_record_items_loaded_and_used_for_sell(self):
        protocol = self.setup_character("Hero")
        info = ItemInfo()
        info.set_code(0x01010100)
        info.set_name("Stone Axe")
        info.set(60, "<i", 7)
        info.set(64, "<i", 60)
        info.seal(555)
        raw = bytearray(p.RECORD_ITEM_SIZE)
        struct.pack_into("<4i", raw, 0, 1, 0, 0, 1)
        raw[16:] = info.to_bytes()
        blob = encode_compress(bytes(raw))
        record = bytearray(
            p.build_record(
                size=16384,
                name="Hero",
                level=10,
                money=1000,
                weight=0,
                weight_max=100,
            )
        )
        struct.pack_into("<i", record, p.RECORD_ITEM_COUNT_OFFSET, 1)
        struct.pack_into(
            "<i", record, p.RECORD_ITEM_DATA_SIZE_OFFSET, len(blob)
        )
        record[
            p.RECORD_ITEM_DATA_OFFSET : p.RECORD_ITEM_DATA_OFFSET
            + len(blob)
        ] = blob
        reply = []
        for packet in p.record_chunks(bytes(record)):
            reply = protocol.handle_packet(packet.to_bytes())
        self.assertEqual(p.unpack_command(reply[0]).wparam, 1)
        self.assertEqual(len(protocol.state.record_items), 1)
        self.assertEqual(protocol.state.record_items[0].code, 0x01010100)
        self.assertEqual(protocol.state.weight, 7)
        self.assertEqual(protocol.state.shop_ledger.max_slots, 99)

        protocol.state.world.spawn(
            NpcDefinition(
                "Derik", "derik.ini", shop_items=(0x01010100,)
            ),
            (0, 0, 0),
        )
        protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "npc Derik")
        )
        protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "4")
        )
        replies = protocol.handle_packet(
            p.pack_sell_shop_item(info.to_bytes())
        )
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            p.unpack_command(replies[0]).code,
            p.SM_TRANSCODE_SHOP_SELLITEM,
        )
        self.assertEqual(protocol.state.record_items, ())
        self.assertEqual(protocol.state.character_money, 1015)
        self.assertEqual(protocol.state.weight, 0)

    def test_record_potion_use_decrements_stack(self):
        protocol = self.setup_character("Hero")
        item = p.RecordItem(
            item_count=2,
            x=0,
            y=0,
            position=11,
            info=b"",
            code=0x04030100,
            head=1,
            checksum=2,
            price=25,
            weight=1,
            name="Mini Stamina Potion",
        )
        protocol.state.record_items = (item,)
        protocol.state.stamina = 0
        protocol.state.stamina_max = 100
        replies = protocol.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_USEITEM_CODE, wparam=item.code
            )
        )
        self.assertEqual(
            p.unpack_command(replies[0]).code,
            p.SM_TRANSCODE_PARTY_POTION,
        )
        self.assertEqual(protocol.state.record_items[0].item_count, 1)
        replies = protocol.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_USEITEM_CODE, wparam=item.code
            )
        )
        self.assertEqual(len(replies), 1)
        self.assertEqual(protocol.state.record_items, ())

    def test_record_item_use_decrements_its_own_weight(self):
        protocol = self.setup_character("Hero")
        item = p.RecordItem(
            item_count=1,
            x=0,
            y=0,
            position=1,
            info=b"",
            code=0x01010100,
            head=1,
            checksum=2,
            price=60,
            weight=7,
            name="Stone Axe",
        )
        protocol.state.record_items = (item,)
        protocol.state.weight = 7
        replies = protocol.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_USEITEM_CODE, wparam=item.code
            )
        )
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.record_items, ())
        self.assertEqual(protocol.state.weight, 0)

    def test_thrown_items_are_logged_for_recovery(self):
        protocol = self.setup_character("Hero")
        recovery = ItemRecoveryLog(self.root / "recovery.jsonl")
        protocol.recovery_log = recovery
        protocol.state.record_items = (
            p.RecordItem(
                item_count=2,
                x=0,
                y=0,
                position=1,
                info=b"abc",
                code=0x01010100,
                head=7,
                checksum=8,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        )
        record = bytearray(p.build_record(size=16384, name="Hero"))
        struct.pack_into(
            "<i", record, p.RECORD_THROW_ITEM_COUNT_OFFSET, 1
        )
        struct.pack_into(
            "<3I", record, p.RECORD_THROW_ITEMS_OFFSET, 0x01010100, 7, 8
        )
        for packet in p.record_chunks(bytes(record)):
            protocol.handle_packet(packet.to_bytes())
        entries = recovery.entries()
        self.assertEqual(len(entries), 1)
        entry = entries[0]
        self.assertEqual(entry.source, "thrown")
        self.assertEqual(entry.item.code, 0x01010100)
        self.assertEqual(entry.item.head, 7)
        self.assertEqual(entry.item.count, 2)
        self.assertEqual(entry.item.name, "Stone Axe")
        self.assertEqual(
            entry.item.info, base64.b64encode(b"abc").decode("ascii")
        )
        self.assertEqual(entry.character, "Hero")
        for packet in p.record_chunks(bytes(record)):
            protocol.handle_packet(packet.to_bytes())
        self.assertEqual(len(recovery.entries()), 1)

    def test_aging_loss_hook_uses_recovery_log(self):
        protocol = self.setup_character("Hero")
        recovery = ItemRecoveryLog(self.root / "recovery.jsonl")
        protocol.recovery_log = recovery
        item = ItemSnapshot(
            code=0x01010100, head=9, checksum=10, count=1, name="Stone Axe"
        )
        first = protocol.record_item_loss(
            "aging", item, reason="falha no aging"
        )
        second = protocol.record_item_loss(
            "aging", item, reason="falha no aging"
        )
        self.assertIsNotNone(first)
        self.assertIsNone(second)
        entries = recovery.entries()
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0].source, "aging")
        self.assertEqual(entries[0].reason, "falha no aging")

    def test_record_save_creates_backup_on_second_save(self):
        protocol = self.setup_character("Hero")
        _, packets = self.record_packet("Hero", money=1)
        reply = []
        for packet in packets:
            reply = protocol.handle_packet(packet)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 1)
        first_stored = self.storage.record_path("Hero").read_bytes()
        _, packets2 = self.record_packet("Hero", money=2)
        for packet in packets2:
            reply = protocol.handle_packet(packet)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 1)
        self.assertEqual(
            self.storage.backup_path("Hero").read_bytes(), first_stored
        )
        self.assertEqual(
            p.parse_record_header(
                self.storage.record_path("Hero").read_bytes()
            ).money,
            2,
        )

    def test_record_name_must_match_session_character(self):
        protocol = self.setup_character("Hero")
        _, packets = self.record_packet("Other")
        reply = protocol.handle_packet(packets[-1])
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)
        self.assertFalse(self.storage.record_path("Other").exists())

    def test_record_malformed_and_error_paths(self):
        protocol = self.setup_character("Hero")
        import struct

        malformed = struct.pack("<ii", 8, p.SM_TRANSCODE_RECORDDATA)
        reply = protocol.handle_packet(malformed)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)

        bad_code = bytearray(p.build_record(size=500, name="Hero"))
        struct.pack_into("<i", bad_code, 4, 1)
        chunk = p.RecordChunk(1, p.SM_TRANSCODE_RECORDDATA, 0, 0, len(bad_code), bytes(bad_code))
        reply = protocol.handle_packet(chunk.to_bytes())
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)

        bad_size = bytearray(p.build_record(size=500, name="Hero"))
        struct.pack_into("<i", bad_size, 0, p.TRANS_RECORD_DATA_SIZE + 1)
        reply = protocol.handle_packet(
            p.RecordChunk(1, p.SM_TRANSCODE_RECORDDATA, 0, 0, len(bad_size), bytes(bad_size)).to_bytes()
        )
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)

        zero_size = bytearray(p.build_record(size=500, name="Hero"))
        struct.pack_into("<i", zero_size, 0, 0)
        reply = protocol.handle_packet(
            p.RecordChunk(1, p.SM_TRANSCODE_RECORDDATA, 0, 0, len(zero_size), bytes(zero_size)).to_bytes()
        )
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)

        with mock.patch.object(self.storage, "save_record", return_value=False):
            _, packets = self.record_packet("Hero")
            reply = []
            for packet in packets:
                reply = protocol.handle_packet(packet)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)

    def test_record_recovers_after_error(self):
        protocol = self.setup_character("Hero")
        record, packets = self.record_packet("Hero")
        self.assertEqual(protocol.handle_packet(packets[0]), [])
        import struct

        malformed = struct.pack("<ii", 8, p.SM_TRANSCODE_RECORDDATA)
        reply = protocol.handle_packet(malformed)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 0)
        self.assertFalse(protocol.assembler._started)
        reply = []
        for packet in packets:
            reply = protocol.handle_packet(packet)
        self.assertEqual(p.unpack_command(reply[0]).wparam, 1)


class InGamePacketHandlerTests(GameProtocolTestBase):
    def make_protocol(self, **kwargs):
        protocol = super().make_protocol(**kwargs)
        protocol.state.authenticated = True
        return protocol

    @staticmethod
    def malformed(code, length):
        data = bytearray(max(length, 8))
        struct.pack_into("<ii", data, 0, length, code)
        return bytes(data[:length])
    @staticmethod
    def player_info_packet(
        *,
        name="Hero",
        serial=77,
        outer_serial=0,
        x=10,
        y=20,
        z=30,
        ax=1,
        ay=2,
        az=3,
        state=4,
    ):
        return make_player_info_packet(
            name=name,
            serial=serial,
            outer_serial=outer_serial,
            x=x,
            y=y,
            z=z,
            ax=ax,
            ay=ay,
            az=az,
            state=state,
        )

    def test_player_info_returns_connected_and_updates_state(self):
        protocol = self.make_protocol(clock=lambda: 42)
        reply = protocol.handle_packet(self.player_info_packet())
        self.assertEqual(len(reply), 2)
        command = p.unpack_command(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_CONNECTED)
        self.assertEqual(command.wparam, 77)
        self.assertEqual(command.lparam, 42000)
        npc_group = p.unpack_command(reply[1])
        self.assertEqual(npc_group.code, p.SM_TRANSCODE_PLAYDATAGROUP)
        self.assertEqual(npc_group.lparam, 5)
        self.assertEqual(len(protocol.state.world.snapshot()), 5)
        self.assertTrue(protocol.state.in_world)
        self.assertEqual(protocol.state.object_serial, 77)
        self.assertEqual(protocol.state.character, "Hero")
        self.assertEqual(protocol.state.world_position, (10, 20, 30))
        self.assertEqual(protocol.state.world_angle, (1, 2, 3))
        self.assertEqual(protocol.state.world_state, 4)
        self.assertIsNotNone(protocol.state.player_info)
        self.assertEqual(protocol.state.player_info.name, "Hero")

    def test_player_info_splits_npc_groups_at_eight(self):
        protocol = self.make_protocol(clock=lambda: 42)
        protocol.state.world.catalog = tuple(
            NpcDefinition(f"N{i}", "n.ini", spawn_offset=(i + 1, 0, 0))
            for i in range(10)
        )
        replies = protocol.handle_packet(self.player_info_packet())
        self.assertEqual(len(replies), 3)
        self.assertEqual(
            p.unpack_command(replies[0]).code,
            p.SM_TRANSCODE_CONNECTED,
        )
        groups = [
            p.unpack_command(reply) for reply in replies[1:]
        ]
        self.assertEqual(
            [group.code for group in groups],
            [p.SM_TRANSCODE_PLAYDATAGROUP] * 2,
        )
        self.assertEqual([group.lparam for group in groups], [8, 2])
        self.assertEqual(len(protocol.state.world.snapshot()), 10)

    def test_position_change_splits_npc_groups_at_eight(self):
        protocol = self.make_protocol()
        protocol.state.world.catalog = tuple(
            NpcDefinition(
                f"A{i}",
                "a.ini",
                area=5,
                spawn_offset=(i + 1, 0, 0),
            )
            for i in range(10)
        )
        protocol.handle_packet(self.player_info_packet())
        replies = protocol.handle_packet(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION,
                area=5,
                x=0,
                life=1,
                life_max=1,
            )
        )
        groups = [p.unpack_command(reply) for reply in replies]
        self.assertEqual(
            [group.code for group in groups],
            [p.SM_TRANSCODE_PLAYDATAGROUP] * 2,
        )
        self.assertEqual([group.lparam for group in groups], [8, 2])
        self.assertEqual(len(protocol.state.world.snapshot()), 10)

    def test_player_info_outer_serial_fallback_and_unsigned_wrap(self):
        protocol = self.make_protocol(clock=lambda: 0xFFFFFFFF)
        packet = self.player_info_packet(serial=0, outer_serial=0xFFFFFFFF)
        command = p.unpack_command(protocol.handle_packet(packet)[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_CONNECTED)
        self.assertEqual(command.wparam & 0xFFFFFFFF, 0xFFFFFFFF)
        self.assertEqual(command.lparam & 0xFFFFFFFF, 0xFFFFFC18)
        self.assertEqual(protocol.state.object_serial, 0xFFFFFFFF)

    def test_player_info_rejects_serial_owned_by_another_session(self):
        hub = WorldHub()
        first = self.make_protocol(world_hub=hub)
        second = self.make_protocol(world_hub=hub)
        first.handle_packet(self.player_info_packet(name="Hero", serial=77))
        reply = second.handle_packet(
            self.player_info_packet(name="Other", serial=77)
        )
        self.assertEqual(
            p.unpack_command(reply[0]).code, p.SM_TRANSCODE_FAILCONNECT
        )
        self.assertEqual(second.state.object_serial, 0)
        self.assertEqual(hub.find_by_name("Hero"), 77)
        self.assertIsNone(hub.find_by_name("Other"))

    def test_set_object_serial_only_for_owned_serial(self):
        hub = WorldHub()
        other = self.make_protocol(world_hub=hub)
        me = self.make_protocol(world_hub=hub)
        other.handle_packet(
            self.player_info_packet(name="Hero", serial=77)
        )
        me.handle_packet(
            p.pack_command(p.SM_TRANSCODE_SET_OBJSERIAL, wparam=77)
        )
        self.assertEqual(me.state.object_serial, 0)
        me.handle_packet(
            p.pack_command(p.SM_TRANSCODE_SET_OBJSERIAL, wparam=88)
        )
        self.assertEqual(me.state.object_serial, 88)
        me.handle_packet(self.player_info_packet(name="Me", serial=88))
        me.state.object_serial = 77
        me.release_world()
        self.assertIsNone(hub.find_by_name("Me"))
        self.assertEqual(hub.find_by_name("Hero"), 77)
        other.release_world()
        self.assertIsNone(hub.find_by_name("Hero"))

    def test_player_info_must_belong_to_account(self):
        self.storage.ensure_account("player")
        self.storage.create_character("player", "Hero")
        self.protocol.state.account = "player"
        reply = self.protocol.handle_packet(
            self.player_info_packet(name="Other", serial=99)
        )
        self.assertEqual(
            p.unpack_command(reply[0]).code, p.SM_TRANSCODE_FAILCONNECT
        )
        self.assertEqual(self.protocol.state.object_serial, 0)
        reply = self.protocol.handle_packet(
            self.player_info_packet(name="Hero", serial=77)
        )
        self.assertEqual(
            p.unpack_command(reply[0]).code, p.SM_TRANSCODE_CONNECTED
        )

    def test_player_info_errors(self):
        protocol = self.make_protocol()
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.player_info_packet(serial=0, outer_serial=0))
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.malformed(p.SM_TRANSCODE_PLAYERINFO, 503))
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.player_info_packet(name="../evil"))

    def test_attack_damage_hits_owned_monster_only(self):
        self.protocol.state.object_serial = 77
        self.protocol.state.world.spawn(
            NpcDefinition("Guard", "g.ini"), (0, 0, 0), serial=5
        )
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Hound", "h.ini", monster=True, life_max=20
            ),
            (0, 0, 0),
            serial=6,
        )
        self.assertEqual(
            self.protocol.handle_packet(
                attack_damage_packet(78, 6, 5, 9)
            ),
            [],
        )
        stored = self.protocol.state.world.get(6)
        assert stored is not None
        self.assertEqual(stored.life, 20)
        self.assertEqual(
            self.protocol.handle_packet(
                attack_damage_packet(77, 5, 5, 9)
            ),
            [],
        )
        self.assertEqual(
            self.protocol.handle_packet(
                attack_damage_packet(77, 6, 0, 0)
            ),
            [],
        )
        hit = self.protocol.handle_packet(attack_damage_packet(77, 6, 5, 9))
        self.assertEqual(len(hit), 1)  # the monster's new HP
        stored = self.protocol.state.world.get(6)
        assert stored is not None
        self.assertEqual(stored.life, 15)
        death = self.protocol.handle_packet(
            attack_damage_packet(77, 6, 50, 60)
        )
        self.assertEqual(len(death), 1)
        self.assertEqual(
            struct.unpack_from("<i", death[0], 4)[0],
            p.SM_TRANSCODE_PLAYDATAGROUP,
        )
        self.assertIsNone(self.protocol.state.world.get(6))

    def test_money_cap(self):
        protocol = self.make_protocol()
        protocol.state.character_money = MONEY_MAX - 5
        with self.assertLogs(
            "priston.server.session", level="WARNING"
        ) as logs:
            gained = protocol._add_money(10)
        self.assertEqual(gained, 5)
        self.assertEqual(protocol.state.character_money, MONEY_MAX)
        self.assertIn("money cap", "\n".join(logs.output))
        self.assertEqual(protocol.state.money_reserve.total(), 5)
        self.assertTrue(protocol._spend_money(MONEY_MAX + 3))
        self.assertEqual(protocol.state.character_money, 0)
        self.assertEqual(protocol.state.money_reserve.total(), 2)
        self.assertTrue(protocol._spend_money(2))
        self.assertFalse(protocol._spend_money(1))
        protocol.state.money_reserve.reset()
        protocol._add_money(MONEY_MAX + 10)
        protocol._add_money(MONEY_MAX)
        self.assertEqual(
            protocol.state.money_reserve.display(), "10 gold, 1 platinum"
        )
        self.assertEqual(protocol._add_money(-1), 0)

    def test_wallet_chat_command(self):
        protocol = self.make_protocol()
        protocol.state.character_money = 123
        protocol.state.money_reserve.add(CURRENCY_UNIT)
        replies = protocol.handle_packet(
            p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, "wallet")
        )
        self.assertEqual(len(replies), 1)
        self.assertIn(b"123 gold", replies[0])
        self.assertIn(b"1 platinum", replies[0])

    def test_money_reserve_persists(self):
        protocol = self.setup_character("Hero")
        protocol.state.character_money = MONEY_MAX
        protocol._add_money(MONEY_MAX)
        self.assertEqual(protocol.state.money_reserve.total(), MONEY_MAX)
        other = self.make_protocol()
        other.state.character = "Hero"
        other._load_currency()
        self.assertEqual(other.state.money_reserve.total(), MONEY_MAX)
        self.assertTrue(other._spend_money(MONEY_MAX))
        third = self.make_protocol()
        third.state.character = "Hero"
        third._load_currency()
        self.assertEqual(third.state.money_reserve.total(), 0)
        self.assertIsNone(self.storage.load_currency("../bad"))
        with self.assertRaises(ValueError):
            self.storage.save_currency("../bad", {})

    def test_invalid_currency_save_is_warned(self):
        protocol = self.setup_character("Hero")
        path = self.storage.currency_path("Hero")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            '{"names": [], "counts": []}', encoding="utf-8"
        )
        with self.assertLogs(
            "priston.server.session", level="WARNING"
        ) as logs:
            protocol._load_currency()
        self.assertEqual(protocol.state.money_reserve.total(), 0)
        self.assertIn("invalid currency save", "\n".join(logs.output))

    def test_monster_attack_damages_and_kills(self):
        now = [100]
        protocol = self.make_protocol(clock=lambda: now[0])
        protocol.state.object_serial = 77
        protocol.state.life = 100
        protocol.state.life_max = 100
        protocol.state.world.spawn(
            NpcDefinition(
                "Fighter",
                "f.ini",
                monster=True,
                life_max=100,
                attack_power=30,
                attack_interval=1,
                stop_distance=256,
            ),
            (0, 0, 0),
            serial=9,
        )

        def position(life):
            return p.pack_play_position(
                p.SM_TRANSCODE_POSITION,
                x=0,
                life=life,
                life_max=100,
            )

        def command(replies, code):
            return next(
                (
                    p.unpack_command(reply)
                    for reply in replies
                    if len(reply) >= 8
                    and p.unpack_command(reply).code == code
                ),
                None,
            )

        def hit(replies):
            return [
                struct.unpack_from("<i", reply, 36)[0]
                for reply in replies
                if len(reply) == 52
                and struct.unpack_from("<I", reply, 4)[0] == 0x48470030
            ]

        # the client owns the HP: the server sends the hit and waits
        self.assertEqual(hit(protocol.handle_packet(position(100))), [30])
        self.assertEqual(protocol.state.life, 100)
        self.assertEqual(hit(protocol.handle_packet(position(70))), [])
        now[0] = 102
        self.assertEqual(hit(protocol.handle_packet(position(70))), [30])
        self.assertEqual(protocol.state.life, 70)

    def test_monster_kill_awards_exp(self):
        protocol = self.make_protocol()
        protocol.state.object_serial = 77
        protocol.state.world.spawn(
            NpcDefinition(
                "Exp Mob",
                "m.ini",
                monster=True,
                life_max=1,
                exp_reward=30,
            ),
            (0, 0, 0),
            serial=9,
        )
        replies = protocol.handle_packet(
            attack_damage_packet(77, 9, 5, 9)
        )
        self.assertEqual(len(replies), 2)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_ADDEXP)
        self.assertEqual((command.wparam, command.lparam), (30, 9))
        self.assertEqual(command.sparam, (30 * 3 + 9 * 13) * 2002)

    def test_monster_kill_updates_quest_progress(self):
        self.protocol.state.character = "Hero"
        self.protocol.state.object_serial = 77
        self.protocol.state.quests.completed.add(1)
        self.protocol.state.quests.accept(4, "Derik")
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Wild Buma", "b.ini", monster=True, life_max=1
            ),
            (0, 0, 0),
            serial=9,
        )
        self.protocol.handle_packet(
            attack_damage_packet(77, 9, 5, 9)
        )
        self.assertEqual(
            self.protocol.state.quests.progress(4), (1, 2)
        )
        stored = self.protocol.storage.load_quest_state("Hero")
        assert stored is not None
        self.assertEqual(stored["kills"], {"4": 1})

    def test_monster_kill_drops_item_with_provenance(self):
        self.protocol.state.character = "Hero"
        self.protocol.state.account = "player"
        self.protocol.state.object_serial = 77
        ledger = DropLedger(self.root / "drops.jsonl")
        self.protocol.drop_ledger = ledger
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Drop Buma",
                "b.ini",
                monster=True,
                life_max=1,
                drops=(DropEntry(0x04020100, chance=100),),
            ),
            (10, 20, 30),
            serial=9,
        )
        self.protocol.handle_packet(attack_damage_packet(77, 9, 5, 9))
        self.assertEqual(
            self.protocol.state.shop_ledger.count(0x04020100), 1
        )
        self.assertEqual(self.protocol.state.weight, 1)
        entries = ledger.entries()
        self.assertEqual(len(entries), 1)
        record = entries[0]
        self.assertEqual(record.account, "player")
        self.assertEqual(record.character, "Hero")
        self.assertEqual(record.mob_name, "Drop Buma")
        self.assertEqual(record.mob_serial, 9)
        self.assertEqual(record.spot, (10, 20, 30))
        self.assertEqual(record.timestamp, 123456)
        self.assertEqual(record.item_code, 0x04020100)
        self.assertEqual(record.count, 1)
        self.assertTrue(record.delivered)
        self.assertEqual(record.warnings, ())
        self.assertEqual(
            self.protocol.state.shop_ledger.entries[0].head,
            record.item_head,
        )
        self.assertNotEqual(record.serial, record.item_head)

    def test_monster_drop_not_delivered_when_overweight(self):
        self.protocol.state.character = "Hero"
        self.protocol.state.account = "player"
        self.protocol.state.object_serial = 77
        self.protocol.state.weight = 100
        self.protocol.state.weight_max = 100
        ledger = DropLedger(self.root / "drops.jsonl")
        self.protocol.drop_ledger = ledger
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Drop Buma",
                "b.ini",
                monster=True,
                life_max=1,
                drops=(DropEntry(0x01010100, chance=100),),
            ),
            (0, 0, 0),
            serial=9,
        )
        self.protocol.handle_packet(attack_damage_packet(77, 9, 5, 9))
        self.assertEqual(self.protocol.state.record_items, ())
        record = ledger.entries()[0]
        self.assertFalse(record.delivered)

    def kill_money_drop(self, money_min=10, money_max=10):
        self.protocol.state.character = "Hero"
        self.protocol.state.account = "player"
        self.protocol.state.object_serial = 77
        self.protocol.state.world_position = (10, 20, 30)
        self.protocol.drop_ledger = DropLedger(
            self.root / "drops.jsonl"
        )
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Rich Buma",
                "b.ini",
                monster=True,
                life_max=1,
                drop_groups=(
                    DropGroup(
                        chance=10000,
                        money_min=money_min,
                        money_max=money_max,
                    ),
                ),
            ),
            (1, 2, 3),
            serial=9,
        )
        return self.protocol.handle_packet(
            attack_damage_packet(77, 9, 5, 9)
        )

    @staticmethod
    def coin_from_replies(replies):
        coins = [
            packet
            for packet in replies
            if len(packet) >= 8
            and struct.unpack_from("<i", packet, 4)[0]
            == p.SM_TRANSCODE_PUTITEM
        ]
        assert len(coins) == 1
        return coins[0][8:540]

    @staticmethod
    def coin_ack(item, money):
        head = struct.unpack_from("<I", item, 4)[0]
        checksum = struct.unpack_from("<I", item, 16)[0]
        claimed = money ^ p.SM_TRANSCODE_GETITEM ^ checksum
        return struct.pack(
            "<10i",
            40,
            p.SM_TRANSCODE_GETITEM,
            p.to_signed32(head),
            p.to_signed32(MONEY_ITEM_CODE),
            p.to_signed32(checksum),
            p.to_signed32(claimed),
            0,
            0,
            0,
            0,
        )

    @staticmethod
    def play_items_from_replies(replies):
        packets = [
            packet
            for packet in replies
            if len(packet) >= 16
            and struct.unpack_from("<i", packet, 4)[0]
            == p.SM_TRANSCODE_PLAYITEM
        ]
        assert len(packets) == 1
        return packets[0]

    def pickup_coin(self, play_packet):
        count = struct.unpack_from("<i", play_packet, 12)[0]
        self.assertEqual(count, 1)
        item_code, x, y, z = struct.unpack_from(
            "<4i", play_packet, 16 + 8
        )
        self.assertEqual(item_code, MONEY_ITEM_CODE)
        return self.protocol.handle_packet(
            struct.pack(
                "<7i",
                28,
                p.SM_TRANSCODE_PUTITEM,
                0,
                x,
                y,
                z,
                0,
            )
        )

    def pickup_coin_item(self):
        return self.coin_from_replies(
            self.pickup_coin(
                self.play_items_from_replies(self.kill_money_drop())
            )
        )

    def test_monster_money_drop_shows_ground_coin(self):
        packet = self.play_items_from_replies(self.kill_money_drop())
        self.assertEqual(struct.unpack_from("<i", packet, 12)[0], 1)
        code, x, y, z = struct.unpack_from("<4i", packet, 16 + 8)
        self.assertEqual(code, MONEY_ITEM_CODE)
        self.assertEqual((x, y, z), (1, 2, 3))
        self.assertEqual(
            packet[16 + 24 : 16 + 88].rstrip(b"\x00"), b"10"
        )
        self.assertEqual(self.protocol.state.character_money, 0)

    def test_coin_pickup_delivers_item(self):
        item = self.pickup_coin_item()
        self.assertEqual(
            struct.unpack_from("<I", item, 24)[0], MONEY_ITEM_CODE
        )
        self.assertEqual(
            struct.unpack_from("<i", item, ITEM_INFO_MONEY_OFFSET)[0],
            10,
        )
        head = struct.unpack_from("<I", item, 4)[0]
        checksum = struct.unpack_from("<I", item, 16)[0]
        self.assertEqual(item_checksum(item, head), checksum)
        self.assertEqual(self.protocol.state.character_money, 0)
        self.assertEqual(len(self.protocol.ground_items), 0)

    def test_coin_ack_credits_money_once(self):
        ack = self.coin_ack(self.pickup_coin_item(), 10)
        replies = self.protocol.handle_packet(ack)
        self.assertEqual(replies, [ack[:40]])
        self.assertEqual(self.protocol.state.character_money, 10)
        self.assertEqual(self.protocol.handle_packet(ack), [])
        self.assertEqual(self.protocol.state.character_money, 10)

    def test_coin_ack_wrong_amount_is_rejected(self):
        ack = self.coin_ack(self.pickup_coin_item(), 999)
        self.protocol.handle_packet(ack)
        self.assertEqual(self.protocol.state.character_money, 0)

    def test_coin_ack_without_pending_is_ignored(self):
        ack = self.coin_ack(self.pickup_coin_item(), 10)
        self.protocol._pending_coins.clear()
        self.protocol.handle_packet(ack)
        self.assertEqual(self.protocol.state.character_money, 0)

    def test_pickup_without_ground_item_is_ignored(self):
        action = struct.pack(
            "<7i", 28, p.SM_TRANSCODE_PUTITEM, 0, 1, 2, 3, 0
        )
        self.assertEqual(self.protocol.handle_packet(action), [])

    def test_pickup_out_of_range_is_ignored(self):
        packet = self.play_items_from_replies(self.kill_money_drop())
        _code, x, y, z = struct.unpack_from("<4i", packet, 16 + 8)
        self.protocol.state.world_position = (100000, 0, 0)
        action = struct.pack(
            "<7i", 28, p.SM_TRANSCODE_PUTITEM, 0, x, y, z, 0
        )
        self.assertEqual(self.protocol.handle_packet(action), [])
        self.assertEqual(len(self.protocol.ground_items), 1)

    def test_throw_item_moves_item_to_ground(self):
        self.protocol.state.character = "Hero"
        self.protocol.state.object_serial = 77
        self.protocol.state.world_position = (10, 20, 30)
        info = ItemInfo()
        info.set_code(0x04020100)
        info.set_name("Sword")
        info.set(60, "<i", 10)
        head = 55
        checksum = info.seal(head)
        self.protocol.state.record_items = (
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=0,
                info=b"",
                code=0x04020100,
                head=head,
                checksum=checksum,
                price=100,
                weight=10,
                name="Sword",
            ),
        )
        self.protocol.state.weight = 10
        packet = (
            struct.pack(
                "<2i",
                p.TRANS_ITEMINFO_SIZE,
                p.SM_TRANSCODE_THROWITEM,
            )
            + info.to_bytes()
            + struct.pack("<7i", 10, 20, 30, 0, 0, 0, 0)
        )
        replies = self.protocol.handle_packet(packet)
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            struct.unpack_from("<i", replies[0], 4)[0],
            p.SM_TRANSCODE_PLAYITEM,
        )
        self.assertEqual(self.protocol.state.record_items, ())
        self.assertEqual(self.protocol.state.weight, 0)
        self.assertEqual(len(self.protocol.ground_items), 1)
        self.assertEqual(self.protocol.handle_packet(packet), [])

    def test_throw_item_checksum_mismatch_is_ignored(self):
        self.protocol.state.character = "Hero"
        info = ItemInfo()
        info.set_code(0x04020100)
        head = 55
        info.seal(head)
        item = bytearray(info.to_bytes())
        struct.pack_into("<I", item, 4, head + 1)
        packet = (
            struct.pack(
                "<2i",
                p.TRANS_ITEMINFO_SIZE,
                p.SM_TRANSCODE_THROWITEM,
            )
            + bytes(item)
            + struct.pack("<7i", 0, 0, 0, 0, 0, 0, 0)
        )
        self.assertEqual(self.protocol.handle_packet(packet), [])
        self.assertEqual(len(self.protocol.ground_items), 0)

    def test_money_drop_at_cap_goes_to_reserve(self):
        self.protocol.state.character_money = MONEY_MAX
        replies = self.kill_money_drop()
        codes = [
            struct.unpack_from("<i", packet, 4)[0]
            for packet in replies
            if len(packet) >= 8
        ]
        self.assertNotIn(p.SM_TRANSCODE_PLAYITEM, codes)
        self.assertNotIn(p.SM_TRANSCODE_PUTITEM, codes)
        self.assertEqual(
            self.protocol.state.character_money, MONEY_MAX
        )
        self.assertEqual(
            self.protocol.state.money_reserve.total(), 10
        )
        self.assertEqual(len(self.protocol.ground_items), 0)

    def test_catalog_spawn_uses_angle_and_area(self):
        definition = NpcDefinition(
            "Smith",
            "s.ini",
            fixed_position=True,
            spawn_offset=(100, 0, 200),
            angle=(0, 90, 0),
            area=9,
        )
        self.protocol.state.in_world = True
        self.protocol.state.object_serial = 77
        self.protocol.state.world.catalog = (definition,)
        packet = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, x=0, y=0, z=0, area=9
        )
        self.protocol.handle_packet(packet)
        npcs = self.protocol.state.world.snapshot()
        self.assertEqual(len(npcs), 1)
        self.assertEqual(npcs[0].area, 9)
        self.assertEqual(npcs[0].angle, (0, 90, 0))
        self.assertEqual(npcs[0].position, (100, 0, 200))
        back = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, x=0, y=0, z=0, area=3
        )
        self.protocol.handle_packet(back)
        self.assertEqual(self.protocol.state.world.snapshot(), ())

    def test_spawner_adds_monsters_on_position(self):
        self.protocol.state.object_serial = 77
        clock = [100]
        self.protocol.clock = lambda: clock[0]
        self.protocol.state.world.spawner = WorldSpawner(
            monsters=(
                (
                    NpcDefinition(
                        "Mob", "m.ini", monster=True, life_max=10
                    ),
                    1,
                ),
            ),
            limit_max=1,
            interval_min=10,
            interval_max=10,
            batch=1,
        )
        packet = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, x=0, y=0, z=0
        )
        replies = self.protocol.handle_packet(packet)
        self.assertTrue(replies)
        self.assertEqual(len(self.protocol.state.world.snapshot()), 1)
        clock[0] = 105
        self.protocol.handle_packet(packet)
        self.assertEqual(len(self.protocol.state.world.snapshot()), 1)
        npc = self.protocol.state.world.snapshot()[0]
        self.protocol.state.world.damage_monster(npc.serial, 999)
        clock[0] = 120
        self.protocol.handle_packet(packet)
        self.assertEqual(len(self.protocol.state.world.snapshot()), 1)

    def test_attack_replay_is_rejected(self):
        self.protocol.state.object_serial = 77
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Hound", "h.ini", monster=True, life_max=20
            ),
            (0, 0, 0),
            serial=6,
        )
        packet = attack_damage_packet(77, 6, 5, 9)
        self.assertEqual(len(self.protocol.handle_packet(packet)), 1)
        stored = self.protocol.state.world.get(6)
        assert stored is not None
        self.assertEqual(stored.life, 15)
        self.assertEqual(self.protocol.handle_packet(packet), [])
        stored = self.protocol.state.world.get(6)
        assert stored is not None
        self.assertEqual(stored.life, 15)

    def test_attack_hits_from_ranged_distance_twice_in_one_ms(self):
        self.protocol.state.object_serial = 77
        self.protocol.state.world.spawn(
            NpcDefinition("Hound", "h.ini", monster=True, life_max=20),
            (20000, 0, 0),
            serial=6,
        )
        for count in (1, 2):
            self.protocol.handle_packet(
                attack_damage_packet(
                    77, 6, 5, 9, attack_count=count, attack_time=1
                )
            )
        stored = self.protocol.state.world.get(6)
        assert stored is not None
        self.assertEqual(stored.life, 10)

    def test_attack_rejects_out_of_range_target(self):
        self.protocol.state.object_serial = 77
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Hound", "h.ini", monster=True, life_max=20
            ),
            (100000, 0, 0),
            serial=7,
        )
        self.assertEqual(
            self.protocol.handle_packet(
                attack_damage_packet(77, 7, 5, 9)
            ),
            [],
        )
        stored = self.protocol.state.world.get(7)
        assert stored is not None
        self.assertEqual(stored.life, 20)

    def test_attack_death_packet_and_respawn(self):
        self.protocol.clock = lambda: 100
        self.protocol.state.object_serial = 77
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Hound",
                "h.ini",
                monster=True,
                life_max=10,
                respawn_seconds=5,
            ),
            (1, 2, 3),
            serial=9,
            angle=(4, 5, 6),
        )
        replies = self.protocol.handle_packet(
            attack_damage_packet(77, 9, 50, 60)
        )
        self.assertEqual(len(replies), 1)
        entry = p.SM_PLAYDATA_GROUP_HEADER_SIZE
        self.assertEqual(
            struct.unpack_from("<I", replies[0], entry + 8)[0], 9
        )
        self.assertEqual(
            struct.unpack_from("<h", replies[0], entry + 30)[0],
            MOTION_STATE_DEAD,
        )
        self.protocol.clock = lambda: 104
        self.assertEqual(
            self.protocol.handle_packet(
                p.pack_play_position(
                    p.SM_TRANSCODE_POSITION, life=1, life_max=1
                )
            ),
            [],
        )
        self.protocol.clock = lambda: 105
        reply = self.protocol.handle_packet(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION, life=1, life_max=1
            )
        )
        self.assertEqual(len(reply), 1)
        self.assertEqual(
            struct.unpack_from(
                "<I", reply[0], p.SM_PLAYDATA_GROUP_HEADER_SIZE + 8
            )[0],
            9,
        )

    def test_attack_death_broadcast_with_hub(self):
        hub = WorldHub()
        protocol = self.make_protocol(world_hub=hub)
        protocol.clock = lambda: 100
        protocol.state.object_serial = 77
        hub.register(
            77,
            "Hero",
            b"\x00" * p.SM_CHAR_INFO_SIZE,
            (0, 0, 0),
            owner=protocol._session_token,
        )
        hub.register(
            88,
            "Other",
            b"\x00" * p.SM_CHAR_INFO_SIZE,
            (100, 0, 0),
            owner=object(),
        )
        hub.drain()
        hub.npc_world.spawn(
            NpcDefinition(
                "Hound", "h.ini", monster=True, life_max=5
            ),
            (10, 0, 0),
            serial=9,
        )
        self.assertEqual(
            protocol.handle_packet(attack_damage_packet(77, 9, 50, 60)),
            [],
        )
        pending = hub.drain()
        self.assertEqual(set(pending), {77, 88})
        self.assertEqual(pending[77], pending[88])

    def test_position_moves_monsters(self):
        self.protocol.clock = lambda: 100
        self.protocol.state.object_serial = 77
        self.protocol.state.world.spawn(
            NpcDefinition(
                "Hound",
                "h.ini",
                monster=True,
                aggro_radius=1000,
                move_speed=100,
                stop_distance=0,
            ),
            (0, 0, 0),
            serial=9,
        )
        position = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, x=500, life=1, life_max=1
        )
        self.assertEqual(self.protocol.handle_packet(position), [])
        self.protocol.clock = lambda: 101
        reply = self.protocol.handle_packet(position)
        self.assertEqual(len(reply), 1)
        entry = p.SM_PLAYDATA_GROUP_HEADER_SIZE
        self.assertEqual(struct.unpack_from("<I", reply[0], entry + 8)[0], 9)
        self.assertEqual(struct.unpack_from("<i", reply[0], entry + 12)[0], 100)

    def test_check_netstate_returns_server_time(self):
        protocol = self.make_protocol(clock=lambda: 123)
        packet = p.pack_command(
            p.SM_TRANSCODE_CHECK_NETSTATE,
            lparam=5,
            wparam=999,
            sparam=111,
            eparam=222,
        )
        reply = protocol.handle_packet(packet)
        self.assertEqual(len(reply), 1)
        self.assertEqual(reply[0], protocol.keepalive_packet())
        command = p.unpack_command(reply[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_CHECK_NETSTATE)
        self.assertEqual(command.lparam, 0)
        self.assertEqual(command.wparam, 0)
        self.assertEqual(command.sparam, 123000)
        self.assertEqual(command.eparam, 0)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.malformed(p.SM_TRANSCODE_CHECK_NETSTATE, 23))

    def test_process_info_updates_state(self):
        protocol = self.make_protocol()
        packet = struct.pack(
            "<iiII", 32, p.SM_TRANSCODE_PROCESSINFO,
            0x11112222, 0x33334444,
        ) + b"C:\\game.exe\x00extra"
        self.assertEqual(protocol.handle_packet(packet), [])
        self.assertEqual(protocol.state.process_ip, 0x11112222)
        self.assertEqual(protocol.state.process_check_sum, 0x33334444)
        self.assertEqual(protocol.state.process_path, "C:\\game.exe")
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.malformed(p.SM_TRANSCODE_PROCESSINFO, 15))

    def test_process_timemax_updates_state_and_warns(self):
        protocol = self.make_protocol()
        packet = p.pack_command(
            p.SM_TRANSCODE_PROCESS_TIMEMAX, wparam=1234, lparam=9
        )
        self.assertEqual(protocol.handle_packet(packet), [])
        self.assertEqual(protocol.state.play_timer_max, 1234)
        self.assertEqual(protocol.state.time_check_counter, 9)
        slow = p.pack_command(
            p.SM_TRANSCODE_PROCESS_TIMEMAX, wparam=10000, lparam=10
        )
        with self.assertLogs("priston.server.session", level="WARNING") as logs:
            self.assertEqual(protocol.handle_packet(slow), [])
        self.assertIn("10000", "\n".join(logs.output))
        self.assertEqual(protocol.state.play_timer_max, 10000)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.malformed(p.SM_TRANSCODE_PROCESS_TIMEMAX, 23))

    def test_inventory_position_updates_state(self):
        protocol = self.make_protocol()
        data = bytearray(p.TRANS_USINGITEM_SIZE)
        struct.pack_into(
            "<iii", data, 0, p.TRANS_USINGITEM_SIZE,
            p.SM_TRANSCODE_INVEN_POSITION, 1,
        )
        struct.pack_into("<I8h", data, 12, 0x1234, 1, 2, 3, 4, 5, 6, 7, 8)
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            self.assertEqual(protocol.handle_packet(bytes(data)), [])
        self.assertIn("count=1", "\n".join(logs.output))
        self.assertEqual(protocol.state.using_items[0].code, 0x1234)
        self.assertEqual(protocol.state.using_items[0].performance[0], 1)
        self.assertEqual(protocol.state.using_items2, ())

        struct.pack_into("<i", data, 4, p.SM_TRANSCODE_INVEN_POSITION2)
        self.assertEqual(protocol.handle_packet(bytes(data)), [])
        self.assertEqual(protocol.state.using_items2[0].code, 0x1234)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(self.malformed(p.SM_TRANSCODE_INVEN_POSITION, 11))

    def test_transplay_data_updates_state(self):
        protocol = self.make_protocol()
        buffs = (
            (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13),
            (25, 100, -200, 300, 400, 11, 22, 33, 44, 55, 66, 77, 88, 99),
        )
        data = bytearray(
            struct.pack(
                "<iiIIii2hI2h4s4s",
                p.TRANS_PLAYDATA_SIZE + p.TRANS_PLAYBUFF_SIZE * 2 + 64,
                p.SM_TRANSCODE_TRANSPLAYDATA,
                0x1234,
                0x5678,
                2,
                4,
                100,
                200,
                0xABCDEF01,
                12,
                -1,
                b"\x01\x02\x03\x04",
                b"\x05\x06\x07\x08",
            )
        )
        for buff in buffs:
            data.extend(struct.pack("<iiiiI4h4hI", *buff))
        data.extend(b"\xEE" * 64)
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            self.assertEqual(protocol.handle_packet(bytes(data)), [])
        self.assertIn("buffs=2 extra=64", "\n".join(logs.output))
        self.assertIsNotNone(protocol.state.play_data)
        self.assertEqual(protocol.state.play_data.object_serial, 0x1234)
        self.assertEqual(protocol.state.play_data.extra, b"\xEE" * 64)
        self.assertEqual(protocol.state.world_position, (100, -200, 300))
        self.assertEqual(protocol.state.world_angle, (11, 22, 33))
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_TRANSPLAYDATA, 43)
            )

    def test_transplay_data_empty_buffs_keeps_position(self):
        protocol = self.make_protocol()
        protocol.state.world_position = (9, 8, 7)
        data = struct.pack(
            "<iiIIii2hI2h4s4s",
            44,
            p.SM_TRANSCODE_TRANSPLAYDATA,
            1,
            2,
            0,
            0,
            3,
            4,
            5,
            6,
            7,
            b"\x00" * 4,
            b"\x00" * 4,
        )
        self.assertEqual(protocol.handle_packet(data), [])
        self.assertEqual(protocol.state.world_position, (9, 8, 7))
        self.assertEqual(protocol.state.world_angle, (0, 0, 0))

    @staticmethod
    def play_data_packet(
        *, area=0, area2=-1, x=10, y=20, z=30, buffs=1
    ):
        data = bytearray(
            struct.pack(
                "<iiIIii2hI2h4s4s",
                p.TRANS_PLAYDATA_SIZE + p.TRANS_PLAYBUFF_SIZE * buffs,
                p.SM_TRANSCODE_TRANSPLAYDATA,
                0x1234,
                0x5678,
                buffs,
                0,
                100,
                100,
                0,
                area,
                area2,
                b"\x00" * 4,
                b"\x00" * 4,
            )
        )
        for index in range(buffs):
            data.extend(
                struct.pack(
                    "<iiiiI4h4hI",
                    index,
                    x,
                    y,
                    z,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                    0,
                )
            )
        return bytes(data)

    def test_transplay_data_area_switches_catalog(self):
        protocol = self.make_protocol()
        protocol.state.world.catalog = (
            NpcDefinition("Global", "g.ini"),
            NpcDefinition("Area0", "a0.ini", area=0, global_scope=False),
            NpcDefinition("Area9", "a9.ini", area=9, global_scope=False),
            NpcDefinition("Area10", "a10.ini", area=10, global_scope=False),
        )
        protocol.handle_packet(self.player_info_packet())
        names = lambda: sorted(
            npc.definition.name
            for npc in protocol.state.world.snapshot()
        )
        self.assertEqual(names(), ["Area0", "Global"])
        self.assertEqual(protocol.state.world_area, 0)

        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(
                self.play_data_packet(area=9, x=100, y=200, z=300)
            )
        self.assertEqual(protocol.state.world_area, 9)
        self.assertEqual(protocol.state.world_position, (100, 200, 300))
        self.assertEqual(names(), ["Area9", "Global"])
        self.assertEqual(len(replies), 1)
        group = p.unpack_command(replies[0])
        self.assertEqual(group.code, p.SM_TRANSCODE_PLAYDATAGROUP)
        self.assertEqual(group.lparam, 1)
        output = "\n".join(logs.output)
        self.assertIn("position area=0x00000009", output)
        self.assertIn("source=transplay", output)
        self.assertIn("spawn npc area=9 count=1", output)

        self.assertEqual(
            protocol.handle_packet(self.play_data_packet(area=9)),
            [],
        )
        self.assertEqual(names(), ["Area9", "Global"])

        replies = protocol.handle_packet(self.play_data_packet(area=10))
        self.assertEqual(protocol.state.world_area, 10)
        self.assertEqual(names(), ["Area10", "Global"])
        self.assertEqual(len(replies), 1)
        self.assertEqual(
            p.unpack_command(replies[0]).code,
            p.SM_TRANSCODE_PLAYDATAGROUP,
        )

        self.assertEqual(
            protocol.handle_packet(self.play_data_packet(area=-1)),
            [],
        )
        self.assertEqual(protocol.state.world_area, 10)
        self.assertEqual(names(), ["Area10", "Global"])

        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            self.assertEqual(
                protocol.handle_packet(self.play_data_packet(area=200)),
                [],
            )
        self.assertIn(
            "ignored out-of-range area=0x00c8", "\n".join(logs.output)
        )
        self.assertEqual(protocol.state.world_area, 10)
        self.assertEqual(names(), ["Area10", "Global"])

    def test_transplay_data_without_buffs_keeps_area(self):
        protocol = self.make_protocol()
        protocol.state.world_area = 7
        self.assertEqual(
            protocol.handle_packet(self.play_data_packet(area=9, buffs=0)),
            [],
        )
        self.assertEqual(protocol.state.world_area, 7)

    def test_transplay_data_updates_world_hub_area(self):
        hub = WorldHub()
        protocol = self.make_protocol(world_hub=hub)
        protocol.handle_packet(self.player_info_packet(serial=77))
        hub.drain()
        protocol.handle_packet(self.play_data_packet(area=9, x=50, y=60, z=70))
        self.assertEqual(protocol.state.world_area, 9)
        self.assertEqual(
            [player["area"] for player in hub.players()], [9]
        )
        self.assertEqual(
            hub.player_positions(), ((77, (50, 60, 70)),)
        )

    def test_network_quality_and_continue_serial(self):
        protocol = self.make_protocol()
        packet = p.pack_command(
            p.SM_TRANSCODE_NETWORK_QUALITY, wparam=2, lparam=9
        )
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            self.assertEqual(protocol.handle_packet(packet), [])
        self.assertIn("network quality=2", "\n".join(logs.output))
        self.assertEqual(protocol.state.network_quality, 2)
        packet = p.pack_command(
            p.SM_TRANSCODE_CONT_OBJSERIAL, wparam=77, lparam=5
        )
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            self.assertEqual(protocol.handle_packet(packet), [])
        self.assertIn("continue object serial=0x0000004d", "\n".join(logs.output))
        self.assertEqual(protocol.state.continue_object_serial, 77)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_NETWORK_QUALITY, 23)
            )
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CONT_OBJSERIAL, 23)
            )

    def test_check_exp_money_updates_state(self):
        protocol = self.make_protocol()
        values = (
            p.TRANS_TOTAL_EXPMONEY_SIZE,
            p.SM_TRANSCODE_CHECK_EXPMONEY,
            1,
            2,
            3,
            4,
            5,
            6,
            7,
            8,
            9,
        )
        packet = struct.pack("<11i", *values)
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            self.assertEqual(protocol.handle_packet(packet), [])
        self.assertIn("input_money=1 input_exp=7", "\n".join(logs.output))
        self.assertEqual(protocol.state.total_exp_money.input_money, 1)
        self.assertEqual(protocol.state.total_exp_money.total2, 9)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CHECK_EXPMONEY, 43)
            )

    def test_blacklist_report_logs_without_disconnect(self):
        protocol = self.make_protocol()
        packet = p.pack_command(
            p.SM_TRANSCODE_SET_BLACKLIST,
            wparam=1600,
            lparam=11,
            sparam=22,
            eparam=33,
        )
        with self.assertLogs("priston.server.session", level="WARNING") as logs:
            self.assertEqual(protocol.handle_packet(packet), [])
        self.assertIn("wparam=1600", "\n".join(logs.output))
        report = protocol.state.blacklist_report
        self.assertIsNotNone(report)
        self.assertEqual(report.code, p.SM_TRANSCODE_SET_BLACKLIST)
        self.assertEqual(report.lparam, 11)
        self.assertEqual(report.sparam, 22)
        self.assertEqual(report.eparam, 33)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_SET_BLACKLIST, 23)
            )

    def test_clan_web_request_answers_no_clan(self):
        config = ServerConfig()
        config.clan_make_money = 1234
        config.clan_make_level = 55
        config.clan_min_count = 6
        config.clan_remove_days = 7
        config.clan_ingame = True
        protocol = self.make_protocol(config=config)
        request = p.pack_clan_web(
            p.SM_TRANSCODE_CLAN_WEBREQ,
            42,
            b"/ServerMain/isClanMember.asp?userid=player&chname=Hero"
            b"&ticket=1\x00",
        )
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(request)
        self.assertIn("clan web request req_id=42 page=isclanmember", "\n".join(logs.output))
        self.assertEqual(len(replies), 1)
        parsed = p.parse_clan_web(replies[0])
        self.assertEqual(parsed.code, p.SM_TRANSCODE_CLAN_WEBREPLY)
        self.assertEqual(parsed.req_id, 42)
        self.assertEqual(parsed.offset, 0)
        expected = (
            b"Code=0\rCMoney=1234\rCNFlag=0\rCLevel=55\r"
            b"CMinCnt=6\rCRemoveDays=7\r"
        )
        self.assertEqual(parsed.total, len(expected))
        self.assertEqual(parsed.length, len(expected))
        self.assertEqual(parsed.data, expected)
        self.assertEqual(protocol.state.clan_web_request.req_id, 42)

        config.clan_ingame = False
        protocol = self.make_protocol(config=config)
        reply = protocol.handle_packet(
            p.pack_clan_web(
                p.SM_TRANSCODE_CLAN_WEBREQ,
                43,
                b"/ServerMain/ISCLANMEMBER.ASP?userid=player&chname=Hero\x00",
            )
        )
        self.assertIn(b"CMinCnt=6\r", p.parse_clan_web(reply[0]).data)

    def test_clan_web_other_pages_and_mark(self):
        protocol = self.make_protocol()
        protocol.state.character = "Hero"
        for url, expected in (
            (b"/ServerMain/GetAllMyClanMember.asp?userid=player\x00", b"Code=0\r"),
            (b"/ServerMain/isCheckClanName.asp?ClName=Heroes\x00", b"Code=0\r"),
            (b"/ServerMain/isCheckClanwon.asp?chname=Hero\x00", b"Code=1\r"),
        ):
            replies = protocol.handle_packet(
                p.pack_clan_web(p.SM_TRANSCODE_CLAN_WEBREQ, 5, url)
            )
            self.assertEqual(len(replies), 1)
            parsed = p.parse_clan_web(replies[0])
            self.assertEqual(parsed.total, len(expected))
            self.assertEqual(parsed.data, expected)
        replies = protocol.handle_packet(
            p.pack_clan_web(
                p.SM_TRANSCODE_CLAN_WEBREQ,
                6,
                b"/ServerMain/12.bmp\x00",
            )
        )
        self.assertEqual(len(replies), 1)
        self.assertEqual(len(replies[0]), 24)
        parsed = p.parse_clan_web(replies[0])
        self.assertEqual((parsed.total, parsed.length, parsed.data), (0, 0, b""))
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CLAN_WEBREQ, 23)
            )
        bad = bytearray(
            p.pack_clan_web(
                p.SM_TRANSCODE_CLAN_WEBREQ,
                6,
                b"/ServerMain/isClanMember.asp\x00",
            )
        )
        struct.pack_into("<i", bad, 20, p.CLAN_WEB_DATA_MAX + 1)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(bytes(bad))

    def test_clan_ui_request_answers_no_clan_json(self):
        config = ServerConfig()
        config.clan_make_money = 1234
        config.clan_make_level = 55
        config.clan_min_count = 6
        config.clan_remove_days = 7
        config.clan_max_owners = 3
        config.clan_max_vices = 4
        config.clan_max_members = 100
        config.clan_mark_vice = True
        config.clan_ingame = True
        protocol = self.make_protocol(config=config)
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(
                p.pack_clan_web(
                    p.SM_TRANSCODE_CLAN_UIREQ, 8, b"list\x00"
                )
            )
        self.assertIn("clan ui req_id=8 verb=list name= len=5", "\n".join(logs.output))
        self.assertEqual(len(replies), 1)
        parsed = p.parse_clan_web(replies[0])
        self.assertEqual(parsed.code, p.SM_TRANSCODE_CLAN_UIREPLY)
        self.assertEqual(parsed.req_id, 8)
        self.assertEqual(
            parsed.data,
            b'{"open":0,"msg":"","rules":{"makeLevel":55,'
            b'"makeMoney":1234,"min":6,"days":7,"maxOwners":3,'
            b'"maxVices":4,"maxMembers":100,"markVice":1},"clan":null}',
        )
        self.assertEqual(parsed.total, len(parsed.data))
        self.assertEqual(protocol.state.clan_ui_request.req_id, 8)

        replies = protocol.handle_packet(
            p.pack_clan_web(p.SM_TRANSCODE_CLAN_UIREQ, 0, b"leave\x00")
        )
        parsed = p.parse_clan_web(replies[0])
        self.assertIn(b'"open":1,"msg":"You are not in a clan."', parsed.data)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CLAN_UIREQ, 23)
            )

    def test_extra_netstate_keepalives(self):
        protocol = self.make_protocol()
        replies = protocol.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_CHECK_NETSTATE2,
                lparam=5,
                wparam=6,
                sparam=7,
                eparam=8,
            )
        )
        self.assertEqual(len(replies), 1)
        reply = p.unpack_command(replies[0])
        self.assertEqual(reply.code, p.SM_TRANSCODE_CHECK_NETSTATE2)
        self.assertEqual(
            (reply.lparam, reply.wparam, reply.sparam, reply.eparam),
            (1, 0, 7, 0),
        )
        for code in (
            p.SM_TRANSCODE_CHECK_NETSTATE3,
            p.SM_TRANSCODE_CHECK_NETSTATE4,
            p.SM_TRANSCODE_CHECK_NETSTATE5,
        ):
            replies = protocol.handle_packet(
                p.pack_command(
                    code, lparam=11, wparam=22, sparam=33, eparam=44
                )
            )
            self.assertEqual(len(replies), 1)
            reply = p.unpack_command(replies[0])
            self.assertEqual(reply.code, code)
            self.assertEqual(
                (reply.lparam, reply.wparam, reply.sparam, reply.eparam),
                (11, 22, 33, 44),
            )
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CHECK_NETSTATE2, 23)
            )

    def test_set_object_serial(self):
        protocol = self.make_protocol()
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(
                p.pack_command(p.SM_TRANSCODE_SET_OBJSERIAL, wparam=-1)
            )
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.object_serial, 0xFFFFFFFF)
        self.assertIn("set object serial=0xffffffff", "\n".join(logs.output))
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_SET_OBJSERIAL, 23)
            )

    def test_clan_mark_accepts_valid_and_rejects_invalid(self):
        protocol = self.make_protocol()
        protocol.state.character = "Hero"
        protocol.state.account = "acc"
        self.assertEqual(
            protocol.clan_registry.create(
                actor="Hero",
                account="acc",
                level=50,
                job_code=1,
                clan_name="Dragons",
            ),
            1,
        )
        clan = protocol.clan_registry.find_by_name("Dragons")
        assert clan is not None
        mark = make_clan_mark_bmp()
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(
                p.pack_clan_mark(p.SM_TRANSCODE_CLAN_MARKUP, mark)
            )
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.clan_mark, mark)
        self.assertEqual(clan.mark_ver, 1)
        self.assertIn("clan mark accepted length=3126", "\n".join(logs.output))

        bad = bytearray(mark)
        bad[0:2] = b"XX"
        with self.assertLogs("priston.server.session", level="WARNING") as logs:
            replies = protocol.handle_packet(
                p.pack_clan_mark(p.SM_TRANSCODE_CLAN_MARKUP, bytes(bad))
            )
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.clan_mark, mark)
        self.assertEqual(clan.mark_ver, 1)
        self.assertIn("rejected clan mark", "\n".join(logs.output))

        with self.assertLogs("priston.server.session", level="WARNING"):
            replies = protocol.handle_packet(
                p.pack_clan_mark(p.SM_TRANSCODE_CLAN_MARKUP, b"short")
            )
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.clan_mark, mark)

        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CLAN_MARKUP, 11)
            )

    def test_packet_rate_anticheat_warns(self):
        protocol = self.make_protocol()
        now = [0.0]
        protocol.monotonic = lambda: now[0]
        protocol.anticheat_config = AnticheatConfig(
            max_packets_per_second=2, rate_warning_interval=0
        )
        protocol._packet_rate = RateTracker(2)
        protocol.rate_audit = RateAuditLog(self.root / "rates.jsonl")
        with self.assertLogs(
            "priston.server.session", level="WARNING"
        ) as logs:
            for _ in range(3):
                protocol.handle_packet(p.pack_command(999))
        self.assertIn("packet rate", "\n".join(logs.output))
        saved = json.loads(
            (self.root / "rates.jsonl")
            .read_text(encoding="utf-8")
            .splitlines()[0]
        )
        self.assertEqual(saved["kind"], "packet")

    def test_attack_rate_anticheat_warns(self):
        protocol = self.make_protocol()
        protocol.state.object_serial = 77
        now = [0.0]
        protocol.monotonic = lambda: now[0]
        protocol.anticheat_config = AnticheatConfig(
            max_attacks_per_second=1, rate_warning_interval=0
        )
        protocol._attack_rate = RateTracker(1)
        protocol.state.world.spawn(
            NpcDefinition("Dummy", "d.ini", monster=True, life_max=100),
            (0, 0, 0),
            serial=9,
        )
        with self.assertLogs(
            "priston.server.session", level="WARNING"
        ) as logs:
            protocol.handle_packet(
                attack_damage_packet(
                    77, 9, 5, 9, attack_count=1, attack_time=1
                )
            )
            protocol.handle_packet(
                attack_damage_packet(
                    77, 9, 5, 9, attack_count=2, attack_time=2
                )
            )
        self.assertIn("attack rate", "\n".join(logs.output))

    def test_position_movement_anticheat_warns(self):
        protocol = self.make_protocol()
        path = self.root / "movement.jsonl"
        protocol.movement_ledger = MovementLedger(path)
        now = [0.0]
        protocol.monotonic = lambda: now[0]
        protocol.handle_packet(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION, x=0, life=1, life_max=1
            )
        )
        now[0] = 0.1
        protocol.handle_packet(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION, x=10000, life=1, life_max=1
            )
        )
        lines = path.read_text(encoding="utf-8").splitlines()
        self.assertEqual(len(lines), 1)
        record = json.loads(lines[0])
        self.assertIn(
            "velocidade acima do limite", " | ".join(record["warnings"])
        )
        now[0] = 0.2
        protocol.handle_packet(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION,
                area=1,
                x=20000,
                life=1,
                life_max=1,
            )
        )
        self.assertEqual(
            len(path.read_text(encoding="utf-8").splitlines()), 1
        )

    def test_position_spawns_area_catalog(self):
        protocol = self.make_protocol()
        protocol.state.world.catalog = (
            NpcDefinition("Global", "g.ini"),
            NpcDefinition("Area5", "a.ini", area=5),
        )
        protocol.handle_packet(self.player_info_packet())
        names = lambda: sorted(
            npc.definition.name
            for npc in protocol.state.world.snapshot()
        )
        self.assertEqual(names(), ["Global"])
        position = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, area=5, x=0, life=1, life_max=1
        )
        protocol.handle_packet(position)
        self.assertEqual(names(), ["Area5", "Global"])
        protocol.handle_packet(position)
        self.assertEqual(names(), ["Area5", "Global"])
        protocol.handle_packet(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION, area=6, x=0, life=1, life_max=1
            )
        )
        self.assertEqual(names(), ["Global"])
        protocol.handle_packet(position)
        self.assertEqual(names(), ["Area5", "Global"])

    def test_position_updates_world_state(self):
        protocol = self.make_protocol()
        packet = p.pack_play_position(
            p.SM_TRANSCODE_POSITION,
            area=0xFFFFFFFE,
            x=-100,
            y=200,
            z=-300,
            life=75,
            life_max=100,
        )
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(packet)
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.world_area, 0xFFFFFFFE)
        self.assertEqual(protocol.state.world_position, (-100, 200, -300))
        self.assertEqual((protocol.state.life, protocol.state.life_max), (75, 100))
        self.assertIn("position area=0xfffffffe", "\n".join(logs.output))

        invalid = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, life=201, life_max=100
        )
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(invalid)
        negative = p.pack_play_position(
            p.SM_TRANSCODE_POSITION, life=-1, life_max=100
        )
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(negative)
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_POSITION, 27)
            )

    def test_position_reads_wrapped_vitals_as_unsigned(self):
        protocol = self.make_protocol()
        packet = p.pack_play_position(
            p.SM_TRANSCODE_POSITION,
            life=25000,
            life_max=-25536,
        )
        protocol.handle_packet(packet)
        self.assertEqual(
            (protocol.state.life, protocol.state.life_max),
            (25000, 40000),
        )

    def test_chat_message_records_state(self):
        protocol = self.make_protocol()
        packet = p.pack_chat_message(
            p.SM_TRANSCODE_CHATMESSAGE, b"hello world"
        )
        with self.assertLogs("priston.server.session", level="DEBUG") as logs:
            replies = protocol.handle_packet(packet)
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.chat_message, b"hello world")
        self.assertIn("chat message length=11", "\n".join(logs.output))
        empty = p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE)
        self.assertEqual(protocol.handle_packet(empty), [])
        self.assertEqual(protocol.state.chat_message, b"")
        with self.assertRaises(p.ProtocolError):
            protocol.handle_packet(
                self.malformed(p.SM_TRANSCODE_CHATMESSAGE, 7)
            )


class ShadowModeTests(GameProtocolTestBase):
    def make_shadow_protocol(
        self,
        now,
        *,
        enforcement="shadow",
        threshold=2,
        duration=30,
    ):
        config = AnticheatConfig(
            enforcement=enforcement,
            shadow_warning_threshold=threshold,
            shadow_seconds=duration,
            rate_warning_interval=0,
            max_packets_per_second=1,
        )
        audit_path = self.root / "rate_audit.jsonl"
        protocol = self.make_protocol(
            movement_ledger=MovementLedger(config=config),
            shadow_tracker=ShadowTracker(
                threshold=threshold, duration=duration, window=3600
            ),
            rate_audit=RateAuditLog(audit_path),
            drop_ledger=DropLedger(
                self.root / "drop_audit.jsonl", config=config
            ),
            monotonic=lambda: now[0],
        )
        protocol.state.authenticated = True
        protocol.state.object_serial = 77
        protocol.state.character = "Hero"
        protocol.state.account = "player"
        protocol.state.life = 100
        protocol.state.life_max = 100
        protocol.state.world_position = (0, 0, 0)
        return protocol, audit_path

    def enter_shadow(self, protocol):
        replies = []
        for _ in range(3):
            replies = protocol.handle_packet(p.pack_command(999))
        self.assertTrue(protocol._shadow_active())
        return replies

    def test_enters_after_threshold_and_spawns_education_monsters(self):
        now = [100.0]
        protocol, audit = self.make_shadow_protocol(now)
        replies = self.enter_shadow(protocol)
        text = b"".join(replies)
        self.assertIn(b"Education room", text)
        self.assertIn(b"Cheating gives no advantage", text)
        world = protocol._npc_world()
        self.assertIsNot(world, protocol.state.world)
        self.assertEqual(len(world.nearby((0, 0, 0), 1000)), 2)
        kinds = [
            json.loads(line)["kind"]
            for line in audit.read_text(encoding="utf-8").splitlines()
        ]
        self.assertIn("shadow-enter", kinds)

    def test_damage_is_shown_but_never_kills(self):
        now = [100.0]
        protocol, _ = self.make_shadow_protocol(now)
        self.enter_shadow(protocol)
        protocol.state.life = 1
        replies = protocol._handle_position(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION, x=0, life=1, life_max=100
            )
        )
        codes = [
            p.unpack_command(reply).code
            for reply in replies
            if len(reply) >= p.SM_TRANS_COMMAND_SIZE
        ]
        self.assertNotIn(p.SM_TRANSCODE_DEAD_PLAYER, codes)
        self.assertNotIn(p.SM_TRANSCODE_HEALING, codes)
        self.assertEqual(protocol.state.life, 1)

    def test_suppresses_experience_and_drops(self):
        now = [100.0]
        protocol, _ = self.make_shadow_protocol(now)
        self.enter_shadow(protocol)
        result = MonsterDamage(
            serial=1,
            definition=NpcDefinition(
                "Buma",
                "",
                monster=True,
                exp_reward=50,
                drops=(DropEntry(0x04020100, chance=100),),
            ),
            damage=1,
            life=0,
            killed=True,
        )
        replies = []
        protocol._award_monster_exp(result, replies)
        protocol._award_monster_drops(result, replies)
        self.assertEqual(replies, [])
        self.assertEqual(protocol.state.inventory.count(), 0)

    def test_exits_after_duration_and_restores_life(self):
        now = [100.0]
        protocol, _ = self.make_shadow_protocol(now)
        self.enter_shadow(protocol)
        protocol.state.life = 40
        now[0] += 31
        replies = protocol.handle_packet(p.pack_command(999))
        self.assertFalse(protocol._shadow_active())
        self.assertEqual(protocol.state.life, 100)
        text = b"".join(replies)
        self.assertIn(b"Education room finished", text)
        codes = [
            p.unpack_command(reply).code
            for reply in replies
            if len(reply) >= p.SM_TRANS_COMMAND_SIZE
        ]
        self.assertIn(p.SM_TRANSCODE_HEALING, codes)

    def test_log_mode_never_enters(self):
        now = [100.0]
        protocol, _ = self.make_shadow_protocol(now, enforcement="log")
        for _ in range(6):
            protocol.handle_packet(p.pack_command(999))
        self.assertFalse(protocol._shadow_active())

    def test_shadow_simulation_sees_only_the_shadowed_player(self):
        now = [100.0]
        protocol, _ = self.make_shadow_protocol(now)
        self.enter_shadow(protocol)
        world = protocol._npc_world()
        captured = []
        original = world.tick_monsters

        def wrapped(now_value, players):
            captured.append(tuple(players))
            return original(now_value, players)

        world.tick_monsters = wrapped
        protocol._handle_position(
            p.pack_play_position(
                p.SM_TRANSCODE_POSITION, x=0, life=100, life_max=100
            )
        )
        self.assertEqual(captured, [((77, (0, 0, 0)),)])

    def test_cleanup_releases_tracker(self):
        now = [100.0]
        protocol, _ = self.make_shadow_protocol(now)
        self.enter_shadow(protocol)
        tracker = protocol.shadow_tracker
        protocol.cleanup_shadow()
        self.assertFalse(protocol._shadow_active())
        self.assertFalse(tracker.active(77, now[0]))


class PrestigeIntegrationTests(GameProtocolTestBase):
    @staticmethod
    def header(level):
        return SimpleNamespace(
            level=level,
            job_code=0,
            strength=0,
            spirit=0,
            talent=0,
            dexterity=0,
            health=0,
            life=100,
            life_max=100,
            mana=0,
            mana_max=0,
            stamina=0,
            stamina_max=0,
            weight=0,
            weight_max=0,
            potion_space=0,
            money=0,
        )

    def test_header_observation_records_prestige(self):
        protocol = self.make_protocol(
            prestige_ledger=PrestigeLedger(self.storage)
        )
        protocol.state.character = "Hero"
        protocol._remember_character_header(self.header(1000))
        self.assertEqual(protocol.state.prestige.max_level, 1000)
        protocol._remember_character_header(self.header(1))
        self.assertEqual(protocol.state.prestige.prestige, 1)
        self.assertEqual(protocol.state.prestige.max_level, 1)
        self.assertTrue(protocol.state.prestige.unlocked)

    def test_status_snapshot_includes_prestige(self):
        self.protocol.state.prestige = PrestigeState(
            prestige=2, max_level=3
        )
        snapshot = self.protocol._status_snapshot()
        self.assertEqual(snapshot["prestige"], 2)
        self.assertEqual(snapshot["prestige_max_level"], 3)
        self.assertEqual(
            snapshot["prestige_unlocks"],
            {"maps": True, "quests": True, "skills": True},
        )


class ClanHandlerTests(GameProtocolTestBase):
    def make_protocol(self, **kwargs):
        protocol = super().make_protocol(**kwargs)
        protocol.state.authenticated = True
        return protocol

    @staticmethod
    def clan_url(page, **args):
        query = "&".join(
            f"{key}={value}" for key, value in args.items()
        )
        suffix = f"?{query}" if query else ""
        return f"/ServerMain/{page}.asp{suffix}\x00".encode("cp949")

    def clan_request_path(self, path):
        if isinstance(path, str):
            path = path.encode("cp949")
        replies = self.protocol.handle_packet(
            p.pack_clan_web(
                p.SM_TRANSCODE_CLAN_WEBREQ, 7, path + b"\x00"
            )
        )
        data = b""
        total = None
        for reply in replies:
            parsed = p.parse_clan_web(reply)
            self.assertEqual(parsed.code, p.SM_TRANSCODE_CLAN_WEBREPLY)
            self.assertEqual(parsed.req_id, 7)
            data += parsed.data
            total = parsed.total
        self.assertEqual(len(data), total)
        return data

    def clan_request(self, page, **args):
        return self.clan_request_path(self.clan_url(page, **args))

    def clan_ui(self, command):
        replies = self.protocol.handle_packet(
            p.pack_clan_web(
                p.SM_TRANSCODE_CLAN_UIREQ, 9, command
            )
        )
        data = b""
        total = None
        for reply in replies:
            parsed = p.parse_clan_web(reply)
            self.assertEqual(parsed.code, p.SM_TRANSCODE_CLAN_UIREPLY)
            data += parsed.data
            total = parsed.total
        self.assertEqual(len(data), total)
        return json.loads(data.decode("cp949"))

    def make_character(self, name="Hero", level=50):
        self.protocol.state.character = name
        self.protocol.state.account = "acc-" + name
        self.protocol.state.character_level = level

    def make_clan(self, name="Dragons"):
        self.make_character()
        registry = self.protocol.clan_registry
        self.assertEqual(
            registry.create(
                actor="Hero",
                account="acc-Hero",
                level=50,
                job_code=1,
                clan_name=name,
            ),
            1,
        )
        return registry.find_by_name(name)

    def test_create_and_member_page(self):
        self.make_character()
        reply = self.clan_request("isClanMember", chname="Hero")
        self.assertIn(b"Code=0\r", reply)
        self.assertIn(b"CMoney=500000\r", reply)
        self.assertIn(b"CLevel=40\r", reply)
        reply = self.clan_request(
            "clanInsert",
            chname="Hero",
            clName="Dragons",
            expl="Nice",
            lv="50",
        )
        self.assertEqual(reply, b"Code=1\rCMoney=500000\r")
        reply = self.clan_request("isClanMember", chname="Hero")
        self.assertIn(b"Code=2\r", reply)
        self.assertIn(b"CName=Dragons\r", reply)
        self.assertIn(b"CZang=Hero\r", reply)
        self.assertIn(b"CMoney=0\r", reply)
        clan = self.protocol.clan_registry.find_by_name("Dragons")
        assert clan is not None
        mark = self.protocol.clan_registry.mark_number(clan)
        data = self.clan_request_path(f"/Clan/Mark/{mark}.bmp")
        self.assertTrue(p.is_valid_clan_mark_bmp(data))
        self.assertIn(
            b"Code=1\rCClanName=Dragons\rCClanZang=Hero\r",
            self.clan_request("GetAllMyClanMember", chname="Hero"),
        )

    def test_ui_actions(self):
        clan = self.make_clan()
        assert clan is not None
        self.protocol.clan_registry.invite(
            actor="Hero",
            clan_name="Dragons",
            target="Beta",
            target_level=30,
        )
        payload = self.clan_ui(b"rank 42657461 1")
        self.assertEqual(payload["me"]["rank"], 2)
        self.assertEqual(payload["me"]["founder"], 1)
        self.assertEqual(
            {member["n"]: member["r"] for member in payload["members"]},
            {"Hero": 2, "Beta": 1},
        )
        payload = self.clan_ui(b"kick 42657461")
        self.assertIn("removed", payload["msg"])
        self.assertEqual(
            [member["n"] for member in payload["members"]], ["Hero"]
        )
        payload = self.clan_ui(b"leave")
        self.assertIn("founder", payload["msg"])
        self.assertIsNotNone(payload["clan"])
        payload = self.clan_ui(b"disband")
        self.assertIsNone(payload["clan"])

    def test_invite_requires_online_target(self):
        self.make_clan()
        hub = WorldHub()
        info = bytearray(p.SM_CHAR_INFO_SIZE)
        info[0:32] = p.encode_cstr("Beta", 32)
        hub.register(200, "Beta", bytes(info), (0, 0, 0))
        self.protocol.world_hub = hub
        self.assertEqual(
            self.clan_request(
                "clanInsertClanWon",
                chname="Hero",
                clName="Dragons",
                clwon="Beta",
                clwonUserid="acc-Beta",
                chtype="2",
                chlv="30",
            ),
            b"Code=1\r",
        )
        self.assertEqual(
            self.clan_request(
                "clanInsertClanWon",
                chname="Hero",
                clName="Dragons",
                clwon="Ghost",
            ),
            b"Code=0\r",
        )
        self.assertIsNotNone(
            self.protocol.clan_registry.find_member("Beta")
        )

    def test_clan_update_notifications(self):
        hub = WorldHub()
        for serial, name in ((100, "Hero"), (200, "Beta")):
            info = bytearray(p.SM_CHAR_INFO_SIZE)
            info[0:32] = p.encode_cstr(name, 32)
            hub.register(serial, name, bytes(info), (0, 0, 0))
        hub.drain()
        self.protocol.world_hub = hub
        self.make_character()
        self.clan_request(
            "clanInsert", chname="Hero", clName="Dragons", lv="50"
        )
        sent = hub.drain()
        self.assertEqual(sorted(sent), [100])
        command = p.unpack_command(sent[100][0])
        self.assertEqual(command.code, p.SM_TRANSCODE_CLAN_UPDATE)
        self.assertEqual(command.wparam, 100)
        self.clan_request(
            "clanInsertClanWon",
            chname="Hero",
            clName="Dragons",
            clwon="Beta",
        )
        self.assertEqual(sorted(hub.drain()), [200])
        self.clan_ui(b"rank 42657461 1")
        self.assertEqual(sorted(hub.drain()), [100, 200])
        self.clan_ui(b"kick 42657461")
        self.assertEqual(sorted(hub.drain()), [100, 200])
        self.clan_ui(b"leave")
        self.assertEqual(hub.drain(), {})
        self.clan_ui(b"disband")
        self.assertEqual(sorted(hub.drain()), [100])

    def test_chat_commands(self):
        self.make_clan()
        self.protocol.clan_registry.invite(
            actor="Hero",
            clan_name="Dragons",
            target="Beta",
        )
        replies = self.protocol.handle_packet(
            p.pack_chat_message(
                p.SM_TRANSCODE_CHATMESSAGE, "/clan list"
            )
        )
        text = " ".join(
            reply[12:].split(b"\x00")[0].decode("utf-8", "replace")
            for reply in replies
        )
        self.assertIn("Clan [Dragons]", text)
        self.assertIn("owners: Hero", text)
        replies = self.protocol.handle_packet(
            p.pack_chat_message(
                p.SM_TRANSCODE_CHATMESSAGE, "/clan vice Beta"
            )
        )
        self.assertIn(
            "Beta is now vice leader",
            replies[0][12:].split(b"\x00")[0].decode("utf-8"),
        )
        self.assertEqual(
            self.protocol.clan_registry.find_member("Beta")[1].rank,  # type: ignore[index]
            1,
        )


class AdminCommandTests(GameProtocolTestBase):
    def make_admin_protocol(
        self,
        *,
        ip="10.0.0.5",
        account="gm",
        character="GMHero",
        hub=None,
        level=4,
    ):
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
        protocol = self.make_protocol(
            admin_policy=policy, remote_ip=ip, world_hub=hub
        )
        protocol.state.authenticated = True
        protocol.state.account = account
        protocol.state.character = character
        protocol.state.object_serial = 77
        protocol.state.character_money = 10
        protocol.state.life = 100
        protocol.state.life_max = 100
        return protocol

    @staticmethod
    def send(protocol, text):
        return protocol.handle_packet(
            p.pack_chat_message(
                p.SM_TRANSCODE_CHATMESSAGE, text.encode()
            )
        )

    @staticmethod
    def chat_text(replies):
        return " ".join(
            reply[12:].split(b"\x00")[0].decode("utf-8", "replace")
            for reply in replies
        )

    def test_denies_wrong_ip_account_or_character(self):
        for options in (
            {"ip": "10.9.9.9"},
            {"account": "other"},
            {"character": "Other"},
        ):
            protocol = self.make_admin_protocol(**options)
            self.assertEqual(
                self.chat_text(self.send(protocol, "admin who")),
                "Access denied.",
            )
            self.assertIn(
                "Admin level 1",
                self.chat_text(self.send(protocol, "admin")),
            )

    def test_help(self):
        protocol = self.make_admin_protocol(
            account="GM", character="gmhero"
        )
        text = self.chat_text(self.send(protocol, "admin"))
        self.assertIn("Admin level 4", text)
        self.assertIn("money", text)
        self.assertIn(
            "Admin level 4",
            self.chat_text(self.send(protocol, "gm help")),
        )

    def test_level_two_debug_commands(self):
        protocol = self.make_admin_protocol(level=2)
        self.assertIn(
            "x=0 y=0 z=0",
            self.chat_text(self.send(protocol, "admin pos")),
        )
        self.assertIn(
            "GMHero",
            self.chat_text(self.send(protocol, "admin info")),
        )
        self.assertEqual(
            self.chat_text(self.send(protocol, "admin who")),
            "Access denied.",
        )
        log = self.root / "rate_audit.jsonl"
        log.write_text(
            '{"kind":"packet"}\n{"kind":"attack"}\n', encoding="utf-8"
        )
        text = self.chat_text(self.send(protocol, "admin logs 1"))
        self.assertIn('"kind":"attack"', text)
        self.assertNotIn('"kind":"packet"', text)

    def test_level_three_moderation(self):
        protocol = self.make_admin_protocol(level=3)
        self.assertIn(
            "Players:",
            self.chat_text(self.send(protocol, "admin who")),
        )
        self.assertEqual(
            self.chat_text(self.send(protocol, "admin money 10")),
            "Access denied.",
        )
        self.assertEqual(protocol.state.character_money, 10)

    def test_level_five_has_everything(self):
        protocol = self.make_admin_protocol(level=5)
        text = self.chat_text(self.send(protocol, "admin"))
        for name in ("pos", "info", "logs", "who", "say", "money", "exp"):
            self.assertIn(name, text)

    def test_money_command(self):
        protocol = self.make_admin_protocol()
        text = self.chat_text(self.send(protocol, "admin money 100"))
        self.assertEqual(protocol.state.character_money, 110)
        self.assertIn("Money +100", text)

    def test_money_overflow_goes_to_reserve(self):
        protocol = self.make_admin_protocol()
        protocol.state.character_money = MONEY_MAX - 5
        text = self.chat_text(self.send(protocol, "admin money 10"))
        self.assertEqual(protocol.state.character_money, MONEY_MAX)
        self.assertEqual(protocol.state.money_reserve.total(), 5)
        self.assertIn("reserve", text)

    def test_exp_sends_addexp(self):
        protocol = self.make_admin_protocol()
        replies = self.send(protocol, "admin exp 50")
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_ADDEXP)
        self.assertEqual((command.wparam, command.lparam), (50, 77))
        self.assertEqual(
            command.sparam, (50 * 3 + 77 * 13) * 2002
        )

    def test_invalid_arguments(self):
        protocol = self.make_admin_protocol()
        self.assertIn(
            "Usage: admin money <n>",
            self.chat_text(self.send(protocol, "admin money x")),
        )
        self.assertIn(
            "Usage: admin exp <n>",
            self.chat_text(self.send(protocol, "admin exp")),
        )
        self.assertIn(
            "Unknown admin command.",
            self.chat_text(self.send(protocol, "admin nope")),
        )

    def test_who_lists_hub_players(self):
        hub = WorldHub()
        info = bytearray(p.SM_CHAR_INFO_SIZE)
        info[0:32] = p.encode_cstr("Alpha", 32)
        hub.register(100, "Alpha", bytes(info), (0, 0, 0))
        protocol = self.make_admin_protocol(hub=hub)
        text = self.chat_text(self.send(protocol, "admin who"))
        self.assertIn("Alpha", text)
        self.assertIn("0x00000064", text)

    def test_say_broadcasts(self):
        hub = WorldHub()
        info = bytearray(p.SM_CHAR_INFO_SIZE)
        info[0:32] = p.encode_cstr("GMHero", 32)
        hub.register(77, "GMHero", bytes(info), (0, 0, 0))
        hub.register(100, "Alpha", bytes(info), (0, 0, 0))
        protocol = self.make_admin_protocol(hub=hub)
        replies = self.send(protocol, "admin say hello")
        outbox = hub.drain()
        self.assertIn(100, outbox)
        self.assertIn(b"[GM] hello", b"".join(outbox[100]))
        self.assertEqual(self.chat_text(replies), "Sent.")


if __name__ == "__main__":
    unittest.main()
