from __future__ import annotations

import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.config import ServerConfig
from server.party import PartyMember, PartyRegistry
from server.session import GameProtocol
from server.storage import GameStorage
from server.world_hub import WorldHub


def char_info(name, serial, level=1, life=50, life_max=100):
    data = bytearray(p.SM_CHAR_INFO_SIZE)
    data[0:32] = p.encode_cstr(name, 32)
    data[32:96] = p.encode_cstr(f"char\\tmABCD\\{name}.ini", 64)
    data[96:156] = p.encode_cstr(f"char\\tmABCD\\{name}f.ini", 60)
    struct.pack_into("<I", data, 160, serial)
    struct.pack_into("<i", data, 184, level)
    struct.pack_into("<2h", data, 292, life, life_max)
    return bytes(data)


def party_update_members(packet):
    size, code, master, *rest = struct.unpack_from("<iiI8ii", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_PARTY_UPDATE
    count = rest[-1]
    members = []
    for index in range(count):
        offset = 48 + index * 180
        name = packet[offset : offset + 32].split(b"\x00", 1)[0]
        serial, level, life, life_max, x, z = struct.unpack_from(
            "<II2hii", packet, offset + 160
        )
        members.append((name, serial, level, life, life_max, x, z))
    return master, members


def party_play_members(packet):
    size, code, master, _, count = struct.unpack_from("<iiIIi", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_PARTY_PLAYUPDATE
    members = []
    for index in range(count):
        members.append(
            struct.unpack_from("<II2hii", packet, 20 + index * 20)
        )
    return master, members


class PartyRegistryTests(unittest.TestCase):
    def test_invite_accept_capacity_and_leave(self):
        registry = PartyRegistry()
        self.assertTrue(registry.invite(1, 2))
        self.assertFalse(registry.invite(1, 2))
        self.assertTrue(registry.has_invite(1, 2))
        party = registry.accept(1, 2)
        self.assertIsNotNone(party)
        assert party is not None
        self.assertEqual((party.master, party.members), (1, [1, 2]))
        self.assertIs(registry.party_of(1), registry.party_of(2))
        self.assertTrue(registry.invite(1, 3))
        registry.accept(1, 3)
        self.assertEqual(party.members, [1, 2, 3])
        for serial in (4, 5, 6):
            registry.invite(1, serial)
            registry.accept(1, serial)
        self.assertEqual(len(party.members), 6)
        self.assertFalse(registry.invite(1, 7))
        party, disbanded = registry.leave(1)
        self.assertTrue(disbanded)
        self.assertIsNotNone(party)
        assert party is not None
        self.assertEqual(party.members, [2, 3, 4, 5, 6])
        self.assertIsNone(registry.party_of(2))

    def test_kick_transfer_and_member_leave(self):
        registry = PartyRegistry()
        registry.invite(1, 2)
        party = registry.accept(1, 2)
        assert party is not None
        registry.invite(1, 3)
        registry.accept(1, 3)
        self.assertIsNone(registry.kick(2, 1))
        self.assertIs(registry.kick(1, 3), party)
        self.assertEqual(party.members, [1, 2])
        self.assertIsNone(registry.party_of(3))
        self.assertIs(registry.transfer(1, 2), party)
        self.assertEqual(party.master, 2)
        party, disbanded = registry.leave(1)
        self.assertFalse(disbanded)
        self.assertIsNotNone(party)
        assert party is not None
        self.assertEqual(party.members, [2])
        self.assertIsNone(registry.party_of(1))
        registry.clear()
        self.assertIsNone(registry.party_of(2))


class PartyProtocolTests(unittest.TestCase):
    def test_request_update_and_release_packets(self):
        request = p.pack_party_request(77, "Hero")
        size, code, lparam, wparam, sparam, name = struct.unpack(
            "<5i32s", request
        )
        self.assertEqual((size, code), (52, p.SM_TRANSCODE_PARTY_REQUEST))
        self.assertEqual((lparam, wparam, sparam), (0, 77, 0))
        self.assertEqual(name.split(b"\x00", 1)[0], b"Hero")
        update = p.pack_party_update(
            77,
            (
                PartyMember(77, "Hero", level=5, life=40, life_max=80, x=1, z=2),
                PartyMember(88, "Ally", level=6, life=50, life_max=90, x=3, z=4),
            ),
        )
        master, members = party_update_members(update)
        self.assertEqual(master, 77)
        self.assertEqual(
            members,
            [
                (b"Hero", 77, 5, 40, 80, 1, 2),
                (b"Ally", 88, 6, 50, 90, 3, 4),
            ],
        )
        release = p.pack_party_release()
        self.assertEqual(
            p.unpack_command(release).code, p.SM_TRANSCODE_PARTY_RELEASE
        )
        playupdate = p.pack_party_playupdate(
            77,
            (
                PartyMember(77, "Hero", level=5, life=40, life_max=80, x=1, z=2),
                PartyMember(88, "Ally", level=6, life=50, life_max=90, x=3, z=4),
            ),
        )
        self.assertEqual(len(playupdate), 60)
        master, members = party_play_members(playupdate)
        self.assertEqual(master, 77)
        self.assertEqual(members, [(77, 5, 40, 80, 1, 2), (88, 6, 50, 90, 3, 4)])
        whisper = p.pack_whisper_message(88, b"Ally: hello", dw_ip=4)
        size, code, dw_ip, serial = struct.unpack_from("<iiII", whisper, 0)
        self.assertEqual((size, code, dw_ip, serial), (28, p.SM_TRANSCODE_WHISPERMESSAGE, 4, 88))
        self.assertEqual(whisper[16:].split(b"\x00", 1)[0], b"Ally: hello")


class PartySessionTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.storage = GameStorage(Path(self._tmp.name))
        self.hub = WorldHub()
        self.registry = PartyRegistry()
        self.now = [100]
        self.first = self.make_protocol(77, "Alpha")
        self.second = self.make_protocol(88, "Bravo")
        self.hub.drain()

    def tearDown(self):
        self._tmp.cleanup()

    def make_protocol(self, serial, name, clock=None, interval=1):
        protocol = GameProtocol(
            ServerConfig(),
            self.storage,
            world_hub=self.hub,
            party_registry=self.registry,
            clock=clock or (lambda: self.now[0]),
            party_update_interval=interval,
        )
        protocol.state.authenticated = True
        protocol.state.object_serial = serial
        self.hub.register(
            serial, name, char_info(name, serial), (serial, 0, serial)
        )
        return protocol

    def form_party(self):
        self.first.handle_packet(
            p.pack_command(p.SM_TRANSCODE_PARTY_JOIN, wparam=88)
        )
        self.hub.drain()
        self.second.handle_packet(
            p.pack_command(p.SM_TRANSCODE_PARTY_JOIN, wparam=77)
        )
        self.hub.drain()

    def test_potion_effect_broadcasts_to_party(self):
        self.form_party()
        self.hub.drain()
        self.first.state.shop_ledger.add(0x04030100, 1, 25)
        self.first.state.stamina = 10
        self.first.state.stamina_max = 100
        replies = self.first.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_USEITEM_CODE, wparam=0x04030100
            )
        )
        self.assertEqual(len(replies), 1)
        command = p.unpack_command(replies[0])
        self.assertEqual(command.code, p.SM_TRANSCODE_PARTY_POTION)
        self.assertEqual(command.sparam, 60)
        self.assertEqual(command.eparam, 77)
        pending = self.hub.drain().get(88, [])
        self.assertIn(replies[0], pending)
        self.assertEqual(
            sorted(
                struct.unpack_from("<i", packet, 4)[0]
                for packet in pending
            ),
            sorted(
                [
                    p.SM_TRANSCODE_PARTY_POTION,
                    p.SM_TRANSCODE_PARTY_PLAYUPDATE,
                ]
            ),
        )

    def test_potion_updates_party_playupdate(self):
        self.form_party()
        self.hub.drain()
        self.first.state.shop_ledger.add(0x04020100, 1, 25)
        self.first.state.life = 10
        self.first.state.life_max = 100
        replies = self.first.handle_packet(
            p.pack_command(
                p.SM_TRANSCODE_USEITEM_CODE, wparam=0x04020100
            )
        )
        self.assertEqual(len(replies), 1)
        pending = self.hub.drain().get(88, [])
        self.assertIn(replies[0], pending)
        updates = [
            packet
            for packet in pending
            if struct.unpack_from("<i", packet, 4)[0]
            == p.SM_TRANSCODE_PARTY_PLAYUPDATE
        ]
        self.assertEqual(len(updates), 1)
        _, members = party_play_members(updates[0])
        self.assertEqual(members[0][0], 77)
        self.assertEqual(members[0][2], 70)

    def test_record_header_updates_hub_life(self):
        record = p.build_record(
            name="Alpha", level=7, life=42, life_max=99
        )
        self.first._remember_character_header(
            p.parse_record_header(record)
        )
        info = self.hub.member_info(77)
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual((info.life, info.life_max), (42, 99))

    def test_disconnect_cleanup_removes_party_and_invites(self):
        self.form_party()
        self.second.cleanup_party()
        pending = self.hub.drain()
        self.assertIsNone(self.registry.party_of(88))
        self.assertEqual(
            [member[1] for member in party_update_members(pending[77][0])[1]],
            [77],
        )
        self.first.handle_packet(
            p.pack_command(p.SM_TRANSCODE_PARTY_JOIN, wparam=88)
        )
        self.assertTrue(self.registry.has_invite(77, 88))
        self.second.cleanup_party()
        self.assertFalse(self.registry.has_invite(77, 88))

    def test_position_updates_party_with_throttle(self):
        self.form_party()
        position = p.pack_play_position(
            p.SM_TRANSCODE_POSITION,
            area=3,
            x=10,
            y=0,
            z=20,
            life=40,
            life_max=100,
        )
        self.first.handle_packet(position)
        pending = self.hub.drain()
        codes = [
            struct.unpack_from("<i", packet, 4)[0]
            for packet in pending.get(88, [])
        ]
        self.assertIn(p.SM_TRANSCODE_PARTY_PLAYUPDATE, codes)
        self.first.handle_packet(position)
        self.assertEqual(self.hub.drain(), {})
        self.now[0] += 1
        self.first.handle_packet(position)
        pending = self.hub.drain()
        codes = [
            struct.unpack_from("<i", packet, 4)[0]
            for packet in pending.get(88, [])
        ]
        self.assertIn(p.SM_TRANSCODE_PARTY_PLAYUPDATE, codes)

    def test_invite_accept_and_leave(self):
        self.assertEqual(
            self.first.handle_packet(
                p.pack_command(p.SM_TRANSCODE_PARTY_JOIN, wparam=88)
            ),
            [],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {88})
        request = pending[88][0]
        self.assertEqual(
            struct.unpack_from("<i", request, 4)[0],
            p.SM_TRANSCODE_PARTY_REQUEST,
        )
        self.assertEqual(struct.unpack_from("<i", request, 12)[0], 77)
        self.assertEqual(
            request[20:].split(b"\x00", 1)[0], b"Alpha"
        )
        self.assertEqual(
            self.second.handle_packet(
                p.pack_command(p.SM_TRANSCODE_PARTY_JOIN, wparam=77)
            ),
            [],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {77, 88})
        master, members = party_update_members(pending[77][0])
        self.assertEqual(master, 77)
        self.assertEqual([member[1] for member in members], [77, 88])
        self.assertEqual(members[0][0], b"Alpha")
        self.assertEqual(members[1][0], b"Bravo")
        play_master, play_members = party_play_members(pending[77][1])
        self.assertEqual(play_master, 77)
        self.assertEqual([member[0] for member in play_members], [77, 88])
        self.assertEqual(
            self.first.handle_packet(
                p.pack_chat_message(
                    p.SM_TRANSCODE_PARTY_CHATMSG, b"Alpha: hello"
                )
            ),
            [],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {88})
        size, code, dw_ip, serial = struct.unpack_from("<iiII", pending[88][0], 0)
        self.assertEqual((code, dw_ip, serial), (p.SM_TRANSCODE_WHISPERMESSAGE, 4, 77))
        self.assertEqual(pending[88][0][16:].split(b"\x00", 1)[0], b"Alpha: hello")
        self.assertEqual(
            self.second.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_PARTY_COMMAND, lparam=3
                )
            ),
            [],
        )
        pending = self.hub.drain()
        self.assertEqual(set(pending), {77, 88})
        self.assertEqual(
            p.unpack_command(pending[88][0]).code,
            p.SM_TRANSCODE_PARTY_RELEASE,
        )
        _, members = party_update_members(pending[77][0])
        self.assertEqual([member[1] for member in members], [77])


if __name__ == "__main__":
    unittest.main()
