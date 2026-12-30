from __future__ import annotations

import asyncio
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.app import PristonServer
from server.config import ServerConfig
from server.session import GameProtocol
from server.storage import GameStorage
from server.world import NpcDefinition
from server.world_hub import DISCONNECT_DISTANCE_SQ, WorldHub


def char_info(name="Hero", serial=77, state=0x80):
    data = bytearray(p.SM_CHAR_INFO_SIZE)
    data[0:32] = p.encode_cstr(name, 32)
    struct.pack_into("<I", data, 160, serial)
    struct.pack_into("<i", data, 168, state)
    return bytes(data)


def group_serials(packet):
    size, code, count = struct.unpack_from("<iii", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_PLAYDATAGROUP
    return [
        struct.unpack_from("<I", packet, p.SM_PLAYDATA_GROUP_HEADER_SIZE + index * p.SM_PLAYDATA_SIZE + 8)[0]
        for index in range(count)
    ]


def group_entries(packet):
    size, code, count = struct.unpack_from("<iii", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_PLAYDATAGROUP
    entries = []
    for index in range(count):
        offset = p.SM_PLAYDATA_GROUP_HEADER_SIZE + index * p.SM_PLAYDATA_SIZE
        serial = struct.unpack_from("<I", packet, offset + 8)[0]
        position = struct.unpack_from("<iii", packet, offset + 12)
        entries.append((serial, position))
    return entries


def make_player_info_packet(name, serial, x=0, y=0, z=0, state=0x80):
    data = bytearray(p.SM_TRNAS_PLAYERINFO_SIZE)
    struct.pack_into("<ii", data, 0, p.SM_TRNAS_PLAYERINFO_SIZE, p.SM_TRANSCODE_PLAYERINFO)
    data[8:40] = p.encode_cstr(name, 32)
    data[40:104] = p.encode_cstr("char\\tmABCD\\c001.ini", 64)
    struct.pack_into("<I", data, 8 + 160, serial)
    struct.pack_into("<i", data, 8 + 168, state)
    struct.pack_into(
        "<I7i", data, 8 + p.SM_CHAR_INFO_SIZE, serial, x, y, z, 0, 0, 0, state
    )
    return bytes(data)


async def read_packet(reader):
    header = await reader.readexactly(4)
    size = struct.unpack("<i", header)[0]
    return header + await reader.readexactly(size - 4)


class WorldHubTests(unittest.TestCase):
    def test_sync_character_vitals_updates_live_state_and_observer(self):
        hub = WorldHub()
        state = SimpleNamespace(
            life=10,
            life_max=100,
            mana=5,
            mana_max=50,
            stamina=20,
            stamina_max=100,
            weight=4,
            weight_max=1000,
        )
        hub.register(
            31,
            "Alpha",
            char_info("Alpha", 31),
            (0, 0, 0),
            connection=SimpleNamespace(state=state),
        )
        hub.drain()
        self.assertEqual(
            hub.sync_character_vitals(
                "alpha",
                life=70,
                life_max=100,
                mana=35,
                mana_max=50,
                stamina=90,
                stamina_max=100,
                weight=3,
                weight_max=1000,
            ),
            1,
        )
        self.assertEqual(
            (state.life, state.mana, state.stamina, state.weight),
            (70, 35, 90, 3),
        )
        info = hub._players[31].char_info
        self.assertEqual(struct.unpack_from("<2h", info, 292), (70, 100))
        self.assertEqual(struct.unpack_from("<2h", info, 296), (35, 50))
        self.assertEqual(struct.unpack_from("<2h", info, 300), (90, 100))
        self.assertEqual(struct.unpack_from("<2H", info, 256), (3, 1000))
        events, _ = hub.observer_events(types=["life"])
        self.assertEqual(events[-1]["vitals"]["mana"], 35)
        self.assertEqual(
            hub.sync_character_vitals(
                "Missing",
                life=1,
                life_max=1,
                mana=1,
                mana_max=1,
                stamina=1,
                stamina_max=1,
            ),
            0,
        )
        self.assertEqual(
            hub.sync_character_vitals(
                "Alpha",
                life=70000,
                life_max=-5,
                mana=1,
                mana_max=1,
                stamina=1,
                stamina_max=1,
            ),
            1,
        )
        self.assertEqual(
            struct.unpack_from("<2h", hub._players[31].char_info, 292),
            (0x7FFF, 0),
        )

    def test_register_presence_info_and_drain(self):
        hub = WorldHub()
        connection = object()
        self.assertTrue(
            hub.register(10, "Alpha", char_info("Alpha", 10), (100, 0, 200), (1, 2, 3), 0x80, 1, connection=connection)
        )
        self.assertIs(hub.connection_of(10), connection)
        self.assertIsNone(hub.connection_of(99))
        self.assertEqual(hub.player_count, 1)
        self.assertTrue(
            hub.register(20, "Bravo", char_info("Bravo", 20), (300, 0, 400), (4, 5, 6), 0x80, 1)
        )
        self.assertFalse(
            hub.register(20, "Bravo2", char_info("Bravo2", 20), (301, 0, 401), (5, 6, 7), 0x80, 2)
        )
        pending = hub.drain()
        self.assertEqual(set(pending), {10, 20})
        self.assertEqual(group_serials(pending[10][0]), [20])
        self.assertEqual(group_serials(pending[20][0]), [10])
        info_packet = hub.info_packet(20)
        self.assertIsNotNone(info_packet)
        if info_packet is not None:
            info = p.parse_player_info(info_packet)
            self.assertEqual(info.name, "Bravo2")
            self.assertEqual(info.outer_object_serial, 20)
            self.assertEqual((info.x, info.y, info.z), (301, 0, 401))
        self.assertIsNone(hub.info_packet(99))
        self.assertEqual(hub.drain(), {})

    def test_register_rejects_another_owner(self):
        hub = WorldHub()
        owner = object()
        self.assertTrue(
            hub.register(
                1, "Alpha", char_info("Alpha", 1), (0, 0, 0), owner=owner
            )
        )
        self.assertIs(hub.owner_of(1), owner)
        self.assertFalse(
            hub.register(
                1, "Beta", char_info("Beta", 1), (5, 0, 0),
                owner=object(),
            )
        )
        self.assertEqual(hub.find_by_name("Alpha"), 1)
        self.assertIsNone(hub.find_by_name("Beta"))
        self.assertFalse(
            hub.register(
                1, "Alpha2", char_info("Alpha2", 1), (6, 0, 0),
                owner=owner,
            )
        )
        self.assertEqual(hub.find_by_name("Alpha2"), 1)
        self.assertFalse(hub.unregister(1, owner=object()))
        self.assertEqual(hub.player_count, 1)
        self.assertTrue(hub.unregister(1, owner=owner))
        self.assertEqual(hub.player_count, 0)

    def test_unregister_owner_removes_all_owned(self):
        hub = WorldHub()
        first = object()
        second = object()
        hub.register(1, "A", char_info("A", 1), (0, 0, 0), owner=first)
        hub.register(2, "B", char_info("B", 2), (0, 0, 0), owner=first)
        hub.register(3, "C", char_info("C", 3), (0, 0, 0), owner=second)
        self.assertEqual(set(hub.unregister_owner(first)), {1, 2})
        self.assertEqual(hub.player_count, 1)
        self.assertEqual(hub.unregister_owner(first), ())
        self.assertEqual(hub.unregister_owner(second), (3,))

    def test_broadcast_near_only_in_range(self):
        hub = WorldHub()
        hub.register(1, "A", char_info("A", 1), (0, 0, 0))
        # 100 map units away (fixed point x256): a monster's attack range
        hub.register(2, "B", char_info("B", 2), (100 << 8, 9 << 20, 0))
        hub.register(3, "C", char_info("C", 3), (2000 << 8, 0, 0))
        hub.drain()
        self.assertEqual(hub.broadcast_near((0, 0, 0), b"x"), 2)
        pending = hub.drain()
        self.assertEqual(set(pending), {1, 2})
        self.assertEqual(pending[1], [b"x"])
        self.assertEqual(pending[2], [b"x"])

    def test_broadcast_auto_players_filters_area_distance_and_keeps_global(self):
        hub = WorldHub(view_distance_sq=100, position_shift=0)
        hub.register(1, "One", char_info("One", 1), (0, 0, 0), area=3)
        hub.register(2, "Two", char_info("Two", 2), (0, 0, 0), area=9)
        world = hub.npc_world
        local = world.spawn(
            NpcDefinition("Local", "l.ini", monster=True),
            (5, 0, 5),
            area=3,
        )
        other = world.spawn(
            NpcDefinition("Other", "o.ini", monster=True),
            (5, 0, 5),
            area=9,
        )
        shared = world.spawn(
            NpcDefinition("Shared", "s.ini"),
            (5, 0, 5),
            area=0,
            global_scope=True,
        )
        far = world.spawn(
            NpcDefinition("Far", "f.ini", monster=True),
            (5000, 0, 5000),
            area=3,
        )
        hub.drain()
        sent = hub.broadcast_auto_players(world.snapshot())
        self.assertEqual(sent, 2)
        pending = hub.drain()
        self.assertEqual(set(pending), {1, 2})
        self.assertEqual(
            group_serials(pending[1][0]), [local.serial, shared.serial]
        )
        self.assertEqual(
            group_serials(pending[2][0]), [other.serial, shared.serial]
        )
        self.assertNotIn(far.serial, group_serials(pending[1][0]))
        self.assertEqual(hub.broadcast_auto_players(()), 0)
        self.assertEqual(hub.drain(), {})

    def test_broadcast_auto_players_chunks_groups_of_eight(self):
        hub = WorldHub(view_distance_sq=100000, position_shift=0)
        hub.register(1, "One", char_info("One", 1), (0, 0, 0), area=3)
        world = hub.npc_world
        for index in range(10):
            world.spawn(
                NpcDefinition(f"Mob{index}", "m.ini", monster=True),
                (index, 0, index),
                area=3,
            )
        hub.drain()
        sent = hub.broadcast_auto_players(world.snapshot())
        self.assertEqual(sent, 2)
        packets = hub.drain()[1]
        self.assertEqual([len(group_serials(packet)) for packet in packets], [8, 2])

    def test_update_position_only_to_others(self):
        hub = WorldHub()
        hub.register(10, "Alpha", char_info("Alpha", 10), (0, 0, 0))
        hub.register(20, "Bravo", char_info("Bravo", 20), (0, 0, 0))
        hub.drain()
        self.assertTrue(hub.update_position(10, (10, 20, 30), (1, 2, 3), 7))
        self.assertFalse(hub.update_position(10, (10, 20, 30), (1, 2, 3), 7))
        self.assertFalse(hub.update_position(99, (1, 2, 3)))
        pending = hub.drain()
        self.assertEqual(set(pending), {20})
        self.assertEqual(group_serials(pending[20][0]), [10])
        self.assertEqual(hub.players()[0]["area"], 7)

    def test_update_life_changes_member_info(self):
        hub = WorldHub()
        hub.register(10, "Alpha", char_info("Alpha", 10), (0, 0, 0))
        self.assertTrue(hub.update_life(10, 42, 99))
        info = hub.member_info(10)
        self.assertIsNotNone(info)
        assert info is not None
        self.assertEqual((info.life, info.life_max), (42, 99))
        self.assertFalse(hub.update_life(10, 42, 99))
        self.assertFalse(hub.update_life(99, 1, 1))

    def test_chat_broadcast(self):
        hub = WorldHub()
        hub.register(10, "Alpha", char_info("Alpha", 10), (0, 0, 0))
        hub.register(20, "Bravo", char_info("Bravo", 20), (0, 0, 0))
        hub.drain()
        self.assertTrue(hub.broadcast_chat(10, "hello"))
        self.assertFalse(hub.broadcast_chat(99, "hello"))
        pending = hub.drain()
        self.assertEqual(set(pending), {20})
        packet = pending[20][0]
        self.assertEqual(struct.unpack_from("<i", packet, 4)[0], p.SM_TRANSCODE_CHATMESSAGE)
        self.assertEqual(struct.unpack_from("<i", packet, 8)[0], 0)
        self.assertEqual(packet[12:].split(b"\x00", 1)[0], b"Alpha: hello")
        hub.register(30, "", char_info("", 30), (0, 0, 0))
        hub.broadcast_chat(30, b"raw")
        self.assertEqual(hub.drain()[10][-1][12:].split(b"\x00", 1)[0], b"raw")

    def test_aoi_by_distance_and_area(self):
        hub = WorldHub(view_distance_sq=100, position_shift=0)
        hub.register(1, "One", char_info("One", 1), (0, 0, 0), area=1)
        hub.register(2, "Two", char_info("Two", 2), (5, 0, 0), area=1)
        pending = hub.drain()
        self.assertEqual(set(pending), {1, 2})
        self.assertEqual(hub.players()[0]["visible"], [2])
        hub.register(3, "Three", char_info("Three", 3), (100, 0, 0), area=1)
        self.assertEqual(hub.drain(), {})
        hub.register(4, "Four", char_info("Four", 4), (1, 0, 0), area=2)
        self.assertEqual(hub.drain(), {})
        self.assertTrue(hub.update_position(3, (6, 0, 0), area=1))
        pending = hub.drain()
        self.assertEqual(set(pending), {1, 2, 3})
        self.assertTrue(hub.update_position(3, (1000, 0, 0), area=1))
        self.assertEqual(set(hub.drain()), {1, 2, 3})
        self.assertEqual(hub.players()[0]["visible"], [2])
        hub.unregister(2)
        self.assertEqual(hub.players()[0]["visible"], [])

    def test_area_change_and_unregister_retire_visible_players(self):
        hub = WorldHub(view_distance_sq=100, position_shift=0)
        hub.register(1, "One", char_info("One", 1), (0, 0, 0), area=1)
        hub.register(2, "Two", char_info("Two", 2), (5, 0, 0), area=1)
        hub.drain()
        self.assertTrue(hub.update_position(2, (5, 0, 0), area=2))
        pending = hub.drain()
        self.assertEqual(set(pending), {1, 2})
        for observer, packets in pending.items():
            serial, position = group_entries(packets[0])[0]
            self.assertNotEqual(serial, observer)
            distance = position[0] * position[0] + position[2] * position[2]
            self.assertGreater(distance, DISCONNECT_DISTANCE_SQ)
        self.assertEqual(hub.players()[0]["visible"], [])
        self.assertEqual(hub.players()[1]["visible"], [])
        hub.register(3, "Three", char_info("Three", 3), (0, 0, 0), area=1)
        hub.register(4, "Four", char_info("Four", 4), (5, 0, 0), area=1)
        hub.drain()
        self.assertTrue(hub.unregister(3))
        pending = hub.drain()
        self.assertEqual(set(pending), {1, 4})
        for packets in pending.values():
            serial, position = group_entries(packets[0])[0]
            self.assertEqual(serial, 3)
            self.assertGreater(
                position[0] * position[0] + position[2] * position[2],
                DISCONNECT_DISTANCE_SQ,
            )

    def test_spatial_chunks_reindex_on_move_and_area_change(self):
        hub = WorldHub(view_distance_sq=100, position_shift=0)
        self.assertEqual(hub.chunk_size, 10)
        hub.register(1, "One", char_info("One", 1), (5, 0, 5), area=1)
        hub.register(2, "Two", char_info("Two", 2), (25, 0, 5), area=1)
        self.assertEqual(hub.drain(), {})
        self.assertEqual(hub.players()[0]["chunk"], (0, 0))
        self.assertEqual(hub.players()[1]["chunk"], (2, 0))
        self.assertTrue(hub.update_position(2, (12, 0, 5), area=1))
        self.assertEqual(set(hub.drain()), {1, 2})
        self.assertEqual(hub.players()[1]["chunk"], (1, 0))
        self.assertTrue(hub.update_position(1, (5, 0, 5), area=2))
        self.assertEqual(set(hub.drain()), {1, 2})
        self.assertEqual(hub.players()[0]["visible"], [])
        self.assertEqual(hub.players()[1]["visible"], [])

    def test_zero_area_player_remains_visible_across_areas(self):
        hub = WorldHub(view_distance_sq=100, position_shift=0)
        hub.register(1, "One", char_info("One", 1), (0, 0, 0), area=0)
        hub.register(2, "Two", char_info("Two", 2), (5, 0, 0), area=7)
        self.assertEqual(set(hub.drain()), {1, 2})
        hub.register(3, "Three", char_info("Three", 3), (1000, 0, 0), area=7)
        self.assertEqual(hub.drain(), {})
        self.assertEqual(hub.players()[0]["visible"], [2])

    def test_unregister_clear_and_validation(self):
        hub = WorldHub()
        with self.assertRaises(ValueError):
            hub.register(0, "Zero", char_info(), (0, 0, 0))
        with self.assertRaises(ValueError):
            hub.register(1, "Short", b"short", (0, 0, 0))
        hub.register(1, "One", char_info("One", 1), (0, 0, 0))
        self.assertEqual(hub.players()[0]["name"], "One")
        self.assertTrue(hub.unregister(1))
        self.assertFalse(hub.unregister(1))
        hub.register(2, "Two", char_info("Two", 2), (0, 0, 0))
        hub.clear()
        self.assertEqual(hub.player_count, 0)


class SharedNpcTests(unittest.TestCase):
    def test_npcs_are_shared_between_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = GameStorage(Path(tmp))
            hub = WorldHub()
            first = GameProtocol(ServerConfig(), storage, world_hub=hub)
            second = GameProtocol(ServerConfig(), storage, world_hub=hub)
            first.state.authenticated = True
            second.state.authenticated = True
            replies = first.handle_packet(
                make_player_info_packet("Alpha", 77, x=0, z=0)
            )
            first_serials = group_serials(replies[1])
            self.assertEqual(len(first_serials), 5)
            replies = second.handle_packet(
                make_player_info_packet("Bravo", 88, x=0, z=0)
            )
            self.assertEqual(group_serials(replies[1]), first_serials)
            self.assertEqual(len(hub.npc_world.snapshot()), 5)
            replies = second.handle_packet(
                p.pack_command(
                    p.SM_TRANSCODE_GETPLAYERINFO,
                    wparam=first_serials[0],
                )
            )
            self.assertEqual(
                p.parse_player_info(replies[0]).object_serial,
                first_serials[0],
            )


class SharedWorldAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.server = PristonServer(
            self.config,
            self.storage,
            host="127.0.0.1",
            port=0,
        )
        await self.server.start()
        self.writers = []

    async def asyncTearDown(self):
        for writer in self.writers:
            writer.close()
            try:
                await writer.wait_closed()
            except (OSError, ConnectionError):
                pass
        await self.server.close()
        self._tmp.cleanup()

    async def connect(self):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.server.bound_port
        )
        self.writers.append(writer)
        self.assertEqual(p.unpack_command(await read_packet(reader)).code, p.SM_TRANSCODE_VERSION)
        return reader, writer

    async def enter_world(self, reader, writer, serial, name):
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id=f"user{serial}", name=""
        )
        writer.write(login)
        await writer.drain()
        self.assertEqual(p.unpack_user_char_info(await read_packet(reader)).user_id, f"user{serial}")
        self.server.storage.create_character(f"user{serial}", name)
        writer.write(make_player_info_packet(name, serial, x=serial, z=serial * 2))
        await writer.drain()
        self.assertEqual(p.unpack_command(await read_packet(reader)).code, p.SM_TRANSCODE_CONNECTED)
        self.assertEqual(
            p.unpack_command(await read_packet(reader)).code,
            p.SM_TRANSCODE_PLAYDATAGROUP,
        )

    async def test_two_players_see_each_other_and_share_chat(self):
        reader_a, writer_a = await self.connect()
        await self.enter_world(reader_a, writer_a, 77, "Alpha")
        reader_b, writer_b = await self.connect()
        await self.enter_world(reader_b, writer_b, 88, "Bravo")

        packet_for_a = await asyncio.wait_for(read_packet(reader_a), 2)
        packet_for_b = await asyncio.wait_for(read_packet(reader_b), 2)
        self.assertEqual(group_serials(packet_for_a), [88])
        self.assertEqual(group_serials(packet_for_b), [77])

        writer_a.write(p.pack_command(p.SM_TRANSCODE_GETPLAYERINFO, wparam=88))
        await writer_a.drain()
        info = p.parse_player_info(await asyncio.wait_for(read_packet(reader_a), 2))
        self.assertEqual(info.name, "Bravo")
        self.assertEqual(info.outer_object_serial, 88)
        self.assertEqual((info.x, info.z), (88, 176))

        writer_b.write(p.pack_chat_message(p.SM_TRANSCODE_CHATMESSAGE, b"hello world"))
        await writer_b.drain()
        chat = await asyncio.wait_for(read_packet(reader_a), 2)
        self.assertEqual(struct.unpack_from("<i", chat, 0)[0], len(chat))
        self.assertEqual(struct.unpack_from("<i", chat, 4)[0], p.SM_TRANSCODE_CHATMESSAGE)
        self.assertEqual(chat[12:].split(b"\x00", 1)[0], b"Bravo: hello world")
        with self.assertRaises(asyncio.TimeoutError):
            await asyncio.wait_for(read_packet(reader_b), 0.2)
        events, _ = self.server.world_hub.observer_events(types=["chat"])
        self.assertEqual([event["text"] for event in events], ["hello world"])
        self.assertEqual(events[0]["name"], "Bravo")
        self.assertEqual(events[0]["account"], "user88")


if __name__ == "__main__":
    unittest.main()
