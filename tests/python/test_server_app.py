import asyncio
import json
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import __main__ as server_main  # noqa: E402
from server import protocol as p  # noqa: E402
from server.app import PristonServer, storage_for_config  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.world import NpcDefinition, next_dawn, world_catalog_to_json  # noqa: E402
from server.world_hub import WorldHub  # noqa: E402


async def read_packet(reader):
    header = await reader.readexactly(4)
    size = struct.unpack("<i", header)[0]
    return header + await reader.readexactly(size - 4)


async def read_greeting(reader):
    return p.unpack_command(await read_packet(reader))


def group_serials(packet):
    size, code, count = struct.unpack_from("<iii", packet, 0)
    assert size == len(packet)
    assert code == p.SM_TRANSCODE_PLAYDATAGROUP
    return [
        struct.unpack_from(
            "<I",
            packet,
            p.SM_PLAYDATA_GROUP_HEADER_SIZE
            + index * p.SM_PLAYDATA_SIZE
            + 8,
        )[0]
        for index in range(count)
    ]


def make_player_info_packet(*, name="Hero", serial=77):
    data = bytearray(504)
    struct.pack_into("<ii", data, 0, 504, p.SM_TRANSCODE_PLAYERINFO)
    data[8:40] = p.encode_cstr(name, 32)
    struct.pack_into("<I", data, 8 + 160, serial)
    struct.pack_into("<I7i", data, 8 + p.SM_CHAR_INFO_SIZE, 0, 0, 0, 0, 0, 0, 0, 0)
    return bytes(data)


class PristonServerAsyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.server = None
        self.writers = []

    async def asyncTearDown(self):
        for writer in self.writers:
            writer.close()
            try:
                await writer.wait_closed()
            except (OSError, ConnectionError):
                pass
        if self.server is not None:
            await self.server.close()
        self._tmp.cleanup()

    async def start_server(self, **kwargs):
        options = {
            "config": self.config,
            "storage": self.storage,
            "host": "127.0.0.1",
            "port": 0,
        }
        options.update(kwargs)
        self.server = PristonServer(**options)
        await self.server.start()
        return self.server

    def test_server_applies_world_catalog(self):
        hub = WorldHub()
        catalog = (NpcDefinition("Solo", "s.ini"),)
        PristonServer(
            config=self.config,
            storage=self.storage,
            world_hub=hub,
            world_catalog=catalog,
        )
        self.assertEqual(hub.npc_world.catalog, catalog)

    def test_server_loads_admin_policy(self):
        (self.root / "admins.json").write_text(
            json.dumps(
                {
                    "admins": [
                        {
                            "account": "gm",
                            "character": "Hero",
                            "ip": "10.0.0.0/8",
                            "level": 4,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        server = PristonServer(config=self.config, storage=self.storage)
        self.assertEqual(server.admin_policy.level("gm", "Hero", "10.1.2.3"), 4)
        self.assertEqual(server.admin_policy.level("gm", "Hero", "11.0.0.1"), 1)

    def test_server_invalid_admin_policy_is_empty(self):
        (self.root / "admins.json").write_text("{bad", encoding="utf-8")
        server = PristonServer(config=self.config, storage=self.storage)
        self.assertFalse(server.admin_policy)

    def test_main_rejects_invalid_world_catalog(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.json"
            path.write_text("{bad", encoding="utf-8")
            self.assertEqual(
                server_main.main(["--world", str(path)]), 2
            )

    def test_tick_world_respawns_monster_for_idle_player(self):
        hub = WorldHub()
        server = PristonServer(
            config=self.config,
            storage=self.storage,
            clock=lambda: 100,
            world_hub=hub,
        )
        hub.register(
            1,
            "Hero",
            bytes(p.SM_CHAR_INFO_SIZE),
            (0, 0, 0),
            (0, 0, 0),
            0,
        )
        hub.npc_world.spawn(
            NpcDefinition(
                "Wild Buma",
                "b.ini",
                monster=True,
                life_max=10,
                respawn_seconds=10,
            ),
            (100, 0, 0),
            serial=9,
        )
        hub.npc_world.damage_monster(9, 10, now=100)
        self.assertIsNone(hub.npc_world.get(9))
        server.tick_world(109)
        self.assertIsNone(hub.npc_world.get(9))
        server.tick_world(110)
        npc = hub.npc_world.get(9)
        assert npc is not None
        self.assertEqual(npc.life, 10)
        pending = hub.drain()
        self.assertIn(1, pending)
        self.assertEqual(len(pending[1]), 1)

    def test_tick_world_periodically_broadcasts_idle_npcs(self):
        hub = WorldHub()
        server = PristonServer(
            config=self.config,
            storage=self.storage,
            clock=lambda: 100,
            world_hub=hub,
        )
        hub.register(
            1, "Hero", bytes(p.SM_CHAR_INFO_SIZE), (0, 0, 0), area=3
        )
        npc = hub.npc_world.spawn(
            NpcDefinition("Smith", "s.ini"), (100, 0, 100), area=3
        )
        hub.drain()
        server.tick_world(100)
        first = hub.drain()[1]
        self.assertEqual(len(first), 1)
        self.assertEqual(
            group_serials(first[0]), [npc.serial]
        )
        server.tick_world(101)
        second = hub.drain()[1]
        self.assertEqual(len(second), 1)
        self.assertEqual(group_serials(second[0]), [npc.serial])

    def test_tick_world_respawns_without_players(self):
        hub = WorldHub()
        server = PristonServer(
            config=self.config,
            storage=self.storage,
            clock=lambda: 100,
            world_hub=hub,
        )
        hub.npc_world.spawn(
            NpcDefinition(
                "Wild Buma",
                "b.ini",
                monster=True,
                life_max=10,
                respawn_seconds=10,
            ),
            (100, 0, 0),
            serial=9,
        )
        hub.npc_world.damage_monster(9, 10, now=100)
        server.tick_world(110)
        self.assertIsNotNone(hub.npc_world.get(9))
        self.assertEqual(hub.drain(), {})

    def test_tick_world_respawns_default_monsters_at_next_dawn(self):
        hub = WorldHub()
        now = int(time.mktime((2026, 12, 26, 12, 0, 0, 0, 0, -1)))
        dawn = next_dawn(now)
        server = PristonServer(
            config=self.config,
            storage=self.storage,
            clock=lambda: dawn,
            world_hub=hub,
        )
        hub.npc_world.spawn(
            NpcDefinition(
                "Wild Buma",
                "b.ini",
                monster=True,
                life_max=10,
            ),
            (100, 0, 0),
            serial=9,
        )
        hub.npc_world.damage_monster(9, 10, now=now)
        self.assertEqual(hub.npc_world.pending_respawns()[0].respawn_at, dawn)
        server.tick_world(dawn - 1)
        self.assertIsNone(hub.npc_world.get(9))
        server.tick_world(dawn)
        npc = hub.npc_world.get(9)
        assert npc is not None
        self.assertEqual(npc.life, 10)

    async def test_start_schedules_world_tick_and_close_cancels(self):
        await self.start_server(tick_interval=0.01)
        self.assertIsNotNone(self.server._tick_task)
        await self.server.close()
        self.assertIsNone(self.server._tick_task)

    async def connect(self, expect_greeting=True):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.server.bound_port
        )
        self.writers.append(writer)
        if expect_greeting:
            command = await read_greeting(reader)
            self.assertEqual(command.code, p.SM_TRANSCODE_VERSION)
            self.assertEqual(command.wparam, p.SERVER_LIMIT_VERSION)
            self.assertEqual(command.lparam, 0)
        return reader, writer

    async def wait_for(self, predicate, timeout=2.0):
        deadline = asyncio.get_running_loop().time() + timeout
        while not predicate():
            if asyncio.get_running_loop().time() > deadline:
                self.fail("condition not met in time")
            await asyncio.sleep(0.01)

    async def test_start_close_and_properties(self):
        server = await self.start_server()
        self.assertTrue(server.is_serving)
        self.assertGreater(server.bound_port, 0)
        self.assertEqual(server.connections, 0)
        self.assertEqual(server.heartbeat_interval, 2.0)
        await server.close()
        self.assertFalse(server.is_serving)
        await server.close()

    async def test_in_world_receives_periodic_autoplayer_groups(self):
        await self.start_server(
            tick_interval=0.05,
            heartbeat_interval=10,
            clock=lambda: 100,
        )
        reader, writer = await self.connect()
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name=""
        )
        writer.write(login)
        await writer.drain()
        await read_packet(reader)
        self.storage.create_character("player", "Hero")
        writer.write(make_player_info_packet())
        await writer.drain()
        connected = p.unpack_command(await read_packet(reader))
        self.assertEqual(connected.code, p.SM_TRANSCODE_CONNECTED)
        initial_raw = await asyncio.wait_for(read_packet(reader), 1)
        self.assertEqual(
            p.unpack_command(initial_raw).code,
            p.SM_TRANSCODE_PLAYDATAGROUP,
        )
        initial_serials = group_serials(initial_raw)
        self.assertEqual(len(initial_serials), 5)
        for _ in range(2):
            raw = await asyncio.wait_for(read_packet(reader), 1)
            self.assertEqual(
                p.unpack_command(raw).code,
                p.SM_TRANSCODE_PLAYDATAGROUP,
            )
            self.assertEqual(group_serials(raw), initial_serials)

    async def test_in_world_heartbeats_keep_main_socket_fresh(self):
        await self.start_server(clock=lambda: 7, heartbeat_interval=0.03)
        reader, writer = await self.connect()
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name=""
        )
        writer.write(login)
        await writer.drain()
        info = p.unpack_user_char_info(await read_packet(reader))
        self.assertEqual(info.user_id, "player")
        self.storage.create_character("player", "Hero")
        writer.write(make_player_info_packet())
        await writer.drain()
        connected = p.unpack_command(await read_packet(reader))
        self.assertEqual(connected.code, p.SM_TRANSCODE_CONNECTED)
        npc_group = p.unpack_command(await read_packet(reader))
        self.assertEqual(npc_group.code, p.SM_TRANSCODE_PLAYDATAGROUP)
        self.assertEqual(npc_group.lparam, 5)

        for _ in range(2):
            heartbeat = p.unpack_command(
                await asyncio.wait_for(read_packet(reader), 1)
            )
            self.assertEqual(heartbeat.code, p.SM_TRANSCODE_CHECK_NETSTATE)
            self.assertEqual(heartbeat.lparam, 0)
            self.assertEqual(heartbeat.wparam, 0)
            self.assertEqual(heartbeat.sparam, 7000)
            self.assertEqual(heartbeat.eparam, 0)
        writer.close()
        await writer.wait_closed()
        await self.wait_for(lambda: self.server.connections == 0)

    async def test_initial_version_greeting(self):
        await self.start_server()
        reader, writer = await self.connect(expect_greeting=False)
        command = await read_greeting(reader)
        self.assertEqual(command.code, p.SM_TRANSCODE_VERSION)
        self.assertEqual(command.wparam, p.SERVER_LIMIT_VERSION)
        self.assertEqual(command.lparam, 0)
        self.assertEqual(command.size, 24)

    async def test_login_split_packets_and_character_flow(self):
        await self.start_server()
        reader, writer = await self.connect()
        await self.wait_for(lambda: self.server.connections == 1)
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name=""
        )
        writer.write(login[:6])
        await writer.drain()
        await asyncio.sleep(0.02)
        writer.write(login[6:])
        await writer.drain()
        info = p.unpack_user_char_info(await read_packet(reader))
        self.assertEqual(info.user_id, "player")
        self.assertTrue(self.storage.account_path("player").exists())

        insert = p.pack_char_command2(
            p.SM_TRANSCODE_INSRECORDDATA, name="Hero"
        )
        writer.write(insert)
        await writer.drain()
        reply = p.unpack_char_command2(await read_packet(reader))
        self.assertEqual(reply.code, p.SM_TRANSCODE_INSRECORDDATA)
        self.assertEqual(reply.wparam, 1)

        is_data = p.pack_char_command2(
            p.SM_TRANSCODE_ISRECORDDATA, name="Hero"
        )
        writer.write(is_data)
        await writer.drain()
        reply = p.unpack_char_command2(await read_packet(reader))
        self.assertEqual(reply.wparam, 1)

    async def test_encrypted_login_from_client(self):
        await self.start_server()
        reader, writer = await self.connect()
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name="secret"
        )
        writer.write(p.encode_packet(login, key=0x1234, packet_count=0x10))
        await writer.drain()
        info = p.unpack_user_char_info(await read_packet(reader))
        self.assertEqual(info.user_id, "player")
        self.assertTrue(self.storage.account_path("player").exists())

    async def test_multiple_packets_in_one_read(self):
        await self.start_server()
        reader, writer = await self.connect()
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name=""
        )
        is_data = p.pack_char_command2(
            p.SM_TRANSCODE_ISRECORDDATA, name="Free"
        )
        writer.write(login + is_data)
        await writer.drain()
        info = p.unpack_user_char_info(await read_packet(reader))
        self.assertEqual(info.user_id, "player")
        reply = p.unpack_char_command2(await read_packet(reader))
        self.assertEqual(reply.code, p.SM_TRANSCODE_ISRECORDDATA)
        self.assertEqual(reply.wparam, 0)

    async def test_invalid_packet_size_closes_connection(self):
        await self.start_server()
        reader, writer = await self.connect()
        writer.write(struct.pack("<i", 4))
        await writer.drain()
        self.assertEqual(await asyncio.wait_for(reader.read(1), 2), b"")
        await self.wait_for(lambda: self.server.connections == 0)

    async def test_oversized_packet_closes_connection(self):
        await self.start_server(max_packet_size=100)
        reader, writer = await self.connect()
        writer.write(struct.pack("<i", 101))
        await writer.drain()
        self.assertEqual(await asyncio.wait_for(reader.read(1), 2), b"")

    async def test_bad_handler_packet_closes_connection(self):
        await self.start_server()
        reader, writer = await self.connect()
        short_login = struct.pack("<ii", 8, p.SM_TRANSCODE_ID_GETUSERINFO)
        writer.write(short_login)
        await writer.drain()
        self.assertEqual(await asyncio.wait_for(reader.read(1), 2), b"")
        await self.wait_for(lambda: self.server.connections == 0)

    async def test_max_users_limit(self):
        await self.start_server(max_users=1)
        reader1, writer1 = await self.connect()
        await self.wait_for(lambda: self.server.connections == 1)
        reader2, writer2 = await self.connect(expect_greeting=False)
        self.assertEqual(await asyncio.wait_for(reader2.read(1), 2), b"")
        self.assertEqual(self.server.connections, 1)

        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name=""
        )
        writer1.write(login)
        await writer1.drain()
        info = p.unpack_user_char_info(await read_packet(reader1))
        self.assertEqual(info.user_id, "player")

        writer1.close()
        await writer1.wait_closed()
        await self.wait_for(lambda: self.server.connections == 0)
        reader3, writer3 = await self.connect()
        await self.wait_for(lambda: self.server.connections == 1)
        writer3.write(login)
        await writer3.drain()
        info3 = p.unpack_user_char_info(await read_packet(reader3))
        self.assertEqual(info3.user_id, "player")

    async def test_chat_commands_update_runtime_server_limits_and_codes(self):
        self.storage.ensure_account("ADMIN")
        self.assertTrue(self.storage.create_character("ADMIN", "GMHero"))
        self.assertTrue(
            self.storage.save_record(
                "GMHero",
                p.build_record(
                    size=16384,
                    name="GMHero",
                    model_name="m",
                    job_code=2,
                    level=10,
                ),
            )
        )
        (self.root / "admins.json").write_text(
            json.dumps(
                {
                    "admins": [
                        {
                            "account": "ADMIN",
                            "character": "GMHero",
                            "ip": "127.0.0.1",
                            "level": 5,
                        }
                    ]
                }
            ),
            encoding="utf-8",
        )
        await self.start_server()
        reader, writer = await self.connect()
        writer.write(
            p.pack_char_command2(
                p.SM_TRANSCODE_ID_GETUSERINFO, user_id="ADMIN", name=""
            )
        )
        await writer.drain()
        info = p.unpack_user_char_info(await read_packet(reader))
        self.assertEqual(info.user_id, "ADMIN")
        writer.write(make_player_info_packet(name="GMHero", serial=77))
        await writer.drain()
        for _ in range(5):
            packet = await asyncio.wait_for(read_packet(reader), 2)
            if p.unpack_command(packet).code == p.SM_TRANSCODE_CONNECTED:
                break
        else:
            self.fail("no CONNECTED reply")

        async def chat(command: str) -> str:
            writer.write(
                p.pack_chat_message(
                    p.SM_TRANSCODE_CHATMESSAGE, command.encode("utf-8")
                )
            )
            await writer.drain()
            for _ in range(10):
                packet = await asyncio.wait_for(read_packet(reader), 2)
                if struct.unpack_from("<i", packet, 4)[0] == p.SM_TRANSCODE_CHATMESSAGE:
                    return packet[12:].split(b"\x00", 1)[0].decode("utf-8")
            self.fail("no chat reply")

        self.assertEqual(
            await chat("/접속제한인원 3"), "Connection limit set to 3."
        )
        self.assertEqual(self.server.max_users, 3)
        self.assertEqual(
            await chat("/접속가능코드 4321"),
            "Client check code 1 added (4321).",
        )
        self.assertEqual(self.config.client_checksums, [4321])
        self.assertEqual(
            await chat("/접속가능코드"), "Client check codes cleared."
        )
        self.assertEqual(self.config.client_checksums, [])

    async def test_max_users_taken_from_config(self):
        self.config.max_users = 1
        server = await self.start_server()
        self.assertEqual(server.max_users, 1)
        self.config.max_users = 0
        server2 = await self.start_server()
        self.assertIsNone(server2.max_users)

    async def test_clock_is_passed_to_protocol(self):
        await self.start_server(clock=lambda: 777)
        reader, writer = await self.connect()
        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO, user_id="player", name=""
        )
        writer.write(login)
        await writer.drain()
        await read_packet(reader)
        insert = p.pack_char_command2(
            p.SM_TRANSCODE_INSRECORDDATA, name="Hero"
        )
        writer.write(insert)
        await writer.drain()
        await read_packet(reader)
        record = p.build_record(size=16384, name="Hero")
        final = None
        for chunk in p.record_chunks(record):
            writer.write(chunk.to_bytes())
            await writer.drain()
            final = await read_packet(reader) if chunk.count == len(p.record_chunks(record)) - 1 else None
        assert final is not None
        self.assertEqual(p.unpack_command(final).wparam, 1)
        header = p.parse_record_header(self.storage.record_path("Hero").read_bytes())
        self.assertEqual(header.save_time, 777)

    async def test_serve_runs_and_closes_on_cancel(self):
        server = PristonServer(
            self.config, self.storage, host="127.0.0.1", port=0
        )
        self.server = server
        task = asyncio.create_task(server.serve())
        await self.wait_for(lambda: server.is_serving)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(server.is_serving)


class FakeServer:
    def serve(self):
        return "served"


class MainAndFactoryTests(unittest.TestCase):
    def test_storage_for_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            names = Path(tmp) / "names"
            storage = storage_for_config(ServerConfig(), tmp, name_list_dir=names)
            self.assertIsInstance(storage, GameStorage)
            self.assertEqual(storage.data_root, Path(tmp))
            self.assertEqual(storage.character_name_list_dir, names)
            storage2 = storage_for_config(ServerConfig(), tmp)
            self.assertIsNone(storage2.character_name_list_dir)

    def test_build_parser(self):
        parser = server_main.build_parser()
        args = parser.parse_args([])
        self.assertEqual(args.config, server_main.DEFAULT_CONFIG)
        self.assertIsNone(args.data_root)
        self.assertIsNone(args.name_list)
        self.assertEqual(args.host, "0.0.0.0")
        self.assertEqual(args.port, p.TCP_SERVPORT)
        self.assertIsNone(args.ws_port)
        self.assertFalse(args.no_ws_bridge)
        self.assertEqual(args.log_level, "INFO")
        self.assertIsNone(args.field)
        self.assertIsNone(args.game_server)
        self.assertIsNone(args.area)
        args = parser.parse_args(
            [
                "--config",
                "/tmp/x.ini",
                "--data-root",
                "/tmp/data",
                "--name-list",
                "/tmp/names",
                "--host",
                "127.0.0.1",
                "--port",
                "1234",
                "--ws-port",
                "2345",
                "--field",
                "/tmp/f.spc",
                "--game-server",
                "/tmp/gs",
                "--area",
                "mine-1",
                "--log-level",
                "DEBUG",
            ]
        )
        self.assertEqual(args.config, Path("/tmp/x.ini"))
        self.assertEqual(args.data_root, Path("/tmp/data"))
        self.assertEqual(args.name_list, Path("/tmp/names"))
        self.assertEqual(args.host, "127.0.0.1")
        self.assertEqual(args.port, 1234)
        self.assertEqual(args.ws_port, 2345)
        self.assertEqual(args.field, Path("/tmp/f.spc"))
        self.assertEqual(args.game_server, Path("/tmp/gs"))
        self.assertEqual(args.area, "mine-1")
        self.assertEqual(args.log_level, "DEBUG")
        with self.assertRaises(SystemExit):
            parser.parse_args(["--log-level", "NOPE"])

    def test_main_uses_config_file_and_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "server.ini"
            config_path.write_text("*OFFLINE_MODE\n*SERVER_NAME Test\n", encoding="utf-8")
            data_root = root / "DataServer"
            names = root / "CharacterNameList"
            names.mkdir()
            captured = {}

            def fake_server(config, storage, **kwargs):
                captured["config"] = config
                captured["storage"] = storage
                captured["kwargs"] = kwargs
                return FakeServer()

            with mock.patch.object(
                server_main, "PristonServer", side_effect=fake_server
            ), mock.patch.object(server_main.asyncio, "run") as run:
                code = server_main.main(
                    [
                        "--config",
                        str(config_path),
                        "--data-root",
                        str(data_root),
                        "--name-list",
                        str(names),
                        "--host",
                        "127.0.0.1",
                        "--port",
                        "5555",
                    ]
                )
            self.assertEqual(code, 0)
            run.assert_called_once()
            self.assertTrue(captured["config"].offline_mode)
            self.assertEqual(captured["config"].server_name, "Test")
            self.assertEqual(captured["storage"].data_root, data_root)
            self.assertEqual(captured["storage"].character_name_list_dir, names)
            self.assertEqual(
                captured["kwargs"],
                {
                    "host": "127.0.0.1",
                    "port": 5555,
                    "bridge_port": 5565,
                    "world_catalog": None,
                    "world_spawner": None,
                },
            )

    def test_main_loads_world_json_from_data_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_path = root / "server.ini"
            config_path.write_text("*OFFLINE_MODE\n", encoding="utf-8")
            data_root = root / "DataServer"
            data_root.mkdir()
            names = root / "CharacterNameList"
            names.mkdir()
            catalog = (
                NpcDefinition("Solo", "s.ini", spawn_offset=(1, 2, 3)),
            )
            (data_root / "world.json").write_text(
                world_catalog_to_json(catalog), encoding="utf-8"
            )
            captured = {}

            def fake_server(config, storage, **kwargs):
                captured["kwargs"] = kwargs
                return FakeServer()

            with mock.patch.object(
                server_main, "PristonServer", side_effect=fake_server
            ), mock.patch.object(server_main.asyncio, "run"):
                code = server_main.main(
                    [
                        "--config",
                        str(config_path),
                        "--data-root",
                        str(data_root),
                        "--name-list",
                        str(names),
                        "--no-ws-bridge",
                    ]
                )
            self.assertEqual(code, 0)
            self.assertEqual(
                captured["kwargs"]["world_catalog"], catalog
            )

    def test_main_area_loads_field_and_spawn(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            game_server = root / "GameServer"
            field = game_server / "Field"
            field.mkdir(parents=True)
            record = bytearray(504)
            struct.pack_into("<i", record, 4, 1)
            record[8:13] = b"Smith"
            record[40:45] = b"s.ini"
            struct.pack_into("<3i", record, 476, 100, 0, 200)
            struct.pack_into("<3i", record, 488, 0, 90, 0)
            (field / "village-2.ase.spc").write_bytes(
                bytes(record) + bytes(504 * 99)
            )
            (field / "village-2.ASE.spm").write_text(
                '*최대동시출현수 5\n*출현간격 2 4\n*출연자 "Hopy" 1\n',
                encoding="cp949",
            )
            monster = game_server / "Monster"
            monster.mkdir()
            (monster / "Hopy.inf").write_text(
                '*이름 "Hopy"\n*레벨 1\n*라이프 10\n', encoding="cp949"
            )
            captured = {}

            def fake_server(config, storage, **kwargs):
                captured["kwargs"] = kwargs
                return FakeServer()

            with mock.patch.object(
                server_main, "PristonServer", side_effect=fake_server
            ), mock.patch.object(server_main.asyncio, "run"):
                code = server_main.main(
                    [
                        "--config",
                        str(root / "missing.ini"),
                        "--data-root",
                        str(root / "data"),
                        "--game-server",
                        str(game_server),
                        "--area",
                        "village-2",
                    ]
                )
            self.assertEqual(code, 0)
            catalog = captured["kwargs"]["world_catalog"]
            self.assertEqual(len(catalog), 1)
            self.assertEqual(catalog[0].name, "Smith")
            self.assertEqual(catalog[0].area, 3)
            self.assertEqual(catalog[0].angle, (0, 90, 0))
            self.assertEqual(catalog[0].spawn_offset, (100, 0, 200))
            self.assertIsNotNone(captured["kwargs"]["world_spawner"])

    def test_main_area_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nobody = mock.Mock()
            with mock.patch.object(
                server_main, "PristonServer", nobody
            ), mock.patch.object(server_main.asyncio, "run"):
                self.assertEqual(
                    server_main.main(
                        [
                            "--config",
                            str(root / "missing.ini"),
                            "--data-root",
                            str(root / "data"),
                            "--area",
                            "nope",
                        ]
                    ),
                    2,
                )
                self.assertEqual(
                    server_main.main(
                        [
                            "--config",
                            str(root / "missing.ini"),
                            "--data-root",
                            str(root / "data"),
                            "--area",
                            "72",
                        ]
                    ),
                    2,
                )
                empty = root / "GameServer"
                (empty / "Field").mkdir(parents=True)
                self.assertEqual(
                    server_main.main(
                        [
                            "--config",
                            str(root / "missing.ini"),
                            "--data-root",
                            str(root / "data"),
                            "--game-server",
                            str(empty),
                            "--area",
                            "72",
                        ]
                    ),
                    2,
                )
            nobody.assert_not_called()

    def test_main_defaults_when_config_missing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            missing = root / "missing.ini"
            captured = {}

            def fake_server(config, storage, **kwargs):
                captured["config"] = config
                captured["storage"] = storage
                captured["kwargs"] = kwargs
                return FakeServer()

            with mock.patch.object(
                server_main, "PristonServer", side_effect=fake_server
            ), mock.patch.object(server_main.asyncio, "run"):
                code = server_main.main(
                    ["--config", str(missing), "--data-root", str(root / "data")]
                )
            self.assertEqual(code, 0)
            self.assertFalse(captured["config"].offline_mode)
            self.assertEqual(captured["storage"].data_root, root / "data")
            self.assertEqual(captured["kwargs"]["port"], p.TCP_SERVPORT)
            self.assertEqual(
                captured["kwargs"]["bridge_port"], p.TCP_SERVPORT + 10
            )

    def test_main_ws_bridge_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            captured = {}

            def fake_server(config, storage, **kwargs):
                captured["kwargs"] = kwargs
                return FakeServer()

            with mock.patch.object(
                server_main, "PristonServer", side_effect=fake_server
            ), mock.patch.object(server_main.asyncio, "run"):
                server_main.main(
                    [
                        "--config",
                        str(Path(tmp) / "missing.ini"),
                        "--data-root",
                        tmp,
                        "--ws-port",
                        "9999",
                    ]
                )
            self.assertEqual(captured["kwargs"]["bridge_port"], 9999)

            with mock.patch.object(
                server_main, "PristonServer", side_effect=fake_server
            ), mock.patch.object(server_main.asyncio, "run"):
                server_main.main(
                    [
                        "--config",
                        str(Path(tmp) / "missing.ini"),
                        "--data-root",
                        tmp,
                        "--no-ws-bridge",
                    ]
                )
            self.assertIsNone(captured["kwargs"]["bridge_port"])

    def test_main_handles_keyboard_interrupt(self):
        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(
                server_main, "PristonServer", return_value=FakeServer()
            ), mock.patch.object(
                server_main.asyncio, "run", side_effect=KeyboardInterrupt
            ):
                code = server_main.main(
                    [
                        "--config",
                        str(Path(tmp) / "missing.ini"),
                        "--data-root",
                        tmp,
                    ]
                )
            self.assertEqual(code, 0)


if __name__ == "__main__":
    unittest.main()
