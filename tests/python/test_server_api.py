from __future__ import annotations

import asyncio
import base64
import json
import os
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import __main__ as server_main  # noqa: E402
from server import admin_client  # noqa: E402
from server import protocol as p  # noqa: E402
from server.app import PristonServer  # noqa: E402
from server.clan import Clan, ClanMember  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.force_orb import ForceOrbLedger  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.warehouse import empty_warehouse  # noqa: E402
from server.world import NpcDefinition  # noqa: E402

TOKEN = "test-api-token"


def char_info(name="Hero", serial=77):
    data = bytearray(p.SM_CHAR_INFO_SIZE)
    data[0:32] = p.encode_cstr(name, 32)
    struct.pack_into("<I", data, 160, serial)
    struct.pack_into("<i", data, 168, 0x80)
    return bytes(data)


def make_record(name="Hero", level=10):
    return p.build_record(
        size=16384,
        name=name,
        model_name="model",
        model_name2="model2",
        job_code=2,
        level=level,
        brood=3,
        start_field=4,
        pos_x=50,
        pos_z=-60,
        money=100,
        save_time=0,
    )


NPC = NpcDefinition(
    "Guard",
    "char\\npc\\guard.ini",
    shop_items=(0x04020100, 0x01010100),
    warehouse=True,
    fixed_position=True,
    spawn_offset=(100, 0, 200),
    global_scope=False,
    area=3,
)

MONSTER = NpcDefinition(
    "Buma",
    "char\\monster\\buma.ini",
    monster=True,
    level=5,
    life_max=100,
    attack_power=10,
    respawn_seconds=5,
    fixed_position=True,
    spawn_offset=(300, 0, 400),
    global_scope=False,
    area=3,
)


class FakeWriter:
    def __init__(self):
        self.closed = False
        self.buffer = bytearray()

    def close(self):
        self.closed = True

    def write(self, data):
        self.buffer.extend(data)

    async def drain(self):
        return None

    def is_closing(self):
        return self.closed


class ServerApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.config.server_mode = "TEST"
        self.server: PristonServer | None = None

    async def asyncTearDown(self):
        if self.server is not None:
            await self.server.close()
        self._tmp.cleanup()

    async def start_server(self):
        self.server = PristonServer(
            config=self.config,
            storage=self.storage,
            host="127.0.0.1",
            port=0,
            tick_interval=0,
            world_catalog=(NPC, MONSTER),
            api_port=0,
            api_token=TOKEN,
        )
        await self.server.start()
        return self.server

    async def request(
        self,
        method,
        path,
        body=None,
        *,
        token=TOKEN,
        raw_body=None,
        content_type="application/json",
    ):
        reader, writer = await asyncio.open_connection(
            "127.0.0.1", self.server.api_bound_port
        )
        if raw_body is not None:
            payload = raw_body
        elif body is not None:
            payload = json.dumps(body).encode("utf-8")
        else:
            payload = b""
        lines = [
            f"{method} {path} HTTP/1.1",
            "Host: 127.0.0.1",
        ]
        if token is not None:
            lines.append(f"Authorization: Bearer {token}")
        if payload and content_type is not None:
            lines.append(f"Content-Type: {content_type}")
        lines.append(f"Content-Length: {len(payload)}")
        lines.append("Connection: close")
        writer.write(("\r\n".join(lines) + "\r\n\r\n").encode() + payload)
        await writer.drain()
        data = await asyncio.wait_for(reader.read(), timeout=3)
        writer.close()
        try:
            await writer.wait_closed()
        except (ConnectionError, OSError):
            pass
        head, _, body_bytes = data.partition(b"\r\n\r\n")
        status = int(head.split(b"\r\n", 1)[0].split(b" ")[1])
        payload = json.loads(body_bytes.decode("utf-8")) if body_bytes else None
        return status, payload

    def _auth_ok(self, status, payload):
        self.assertNotEqual(status, 401, payload)

    # -- auth / basic info -------------------------------------------------

    async def test_health_is_public_and_everything_else_needs_token(self):
        await self.start_server()
        self.assertTrue(self.server.is_api_serving)
        status, payload = await self.request("GET", "/api/health", token=None)
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        status, payload = await self.request("GET", "/api/status", token=None)
        self.assertEqual(status, 401)
        self.assertFalse(payload["ok"])
        status, payload = await self.request("GET", "/api/status", token="wrong")
        self.assertEqual(status, 401)
        status, payload = await self.request("GET", "/api/status")
        self.assertEqual(status, 200)
        self.assertEqual(payload["port"], self.server.bound_port)
        self.assertEqual(payload["api_port"], self.server.api_bound_port)
        self.assertEqual(payload["players"], 0)
        self.assertEqual(payload["catalog"], 2)

    async def test_config_and_world_status(self):
        await self.start_server()
        status, payload = await self.request("GET", "/api/config")
        self.assertEqual(status, 200)
        self.assertEqual(payload["config"]["server_mode"], "TEST")
        status, payload = await self.request("GET", "/api/world/catalog")
        self.assertEqual(status, 200)
        self.assertEqual(
            [item["name"] for item in payload["catalog"]],
            ["Guard", "Buma"],
        )
        status, payload = await self.request("GET", "/api/world")
        self.assertEqual(status, 200)
        self.assertEqual(payload["npcs"], [])
        self.assertEqual(payload["pending_respawns"], [])

    # -- world -------------------------------------------------------------

    async def test_spawn_by_name_index_and_definition(self):
        await self.start_server()
        status, payload = await self.request(
            "POST",
            "/api/world/spawn",
            {"name": "Guard", "position": [10, 20, 30]},
        )
        self.assertEqual(status, 201)
        npc = payload["npc"]
        self.assertEqual(npc["name"], "Guard")
        self.assertEqual(npc["position"], [10, 20, 30])
        self.assertFalse(npc["monster"])
        self.assertEqual(npc["area"], 3)
        first_serial = npc["serial"]

        status, payload = await self.request(
            "POST",
            "/api/world/spawn",
            {"index": 1, "area": 0, "state": 1, "global_scope": True},
        )
        self.assertEqual(status, 201)
        self.assertEqual(payload["npc"]["name"], "Buma")
        self.assertEqual(payload["npc"]["position"], [300, 0, 400])
        self.assertTrue(payload["npc"]["monster"])
        self.assertEqual(payload["npc"]["state"], 1)
        self.assertTrue(payload["npc"]["global_scope"])

        status, payload = await self.request(
            "POST",
            "/api/world/spawn",
            {
                "definition": MONSTER.to_dict(),
                "position": [1, 2, 3],
                "angle": [4, 5, 6],
                "serial": 500,
            },
        )
        self.assertEqual(status, 201)
        self.assertEqual(payload["npc"]["serial"], 500)
        self.assertEqual(payload["npc"]["angle"], [4, 5, 6])

        status, payload = await self.request("GET", "/api/world/npcs")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["npcs"]), 3)
        status, payload = await self.request(
            "GET", f"/api/world/npcs/{first_serial}"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["npc"]["name"], "Guard")
        status, payload = await self.request("GET", "/api/world/npcs/999")
        self.assertEqual(status, 404)

    async def test_spawn_rejects_bad_requests(self):
        await self.start_server()
        status, _ = await self.request("POST", "/api/world/spawn", {})
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST", "/api/world/spawn", {"name": "Missing"}
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST", "/api/world/spawn", {"index": 9}
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/world/spawn",
            {"name": "Guard", "position": [1, 2]},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST", "/api/world/spawn", {"name": "Guard", "serial": 5}
        )
        self.assertEqual(status, 201)
        status, _ = await self.request(
            "POST", "/api/world/spawn", {"name": "Guard", "serial": 5}
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/world/spawn",
            {"definition": {"name": ""}},
        )
        self.assertEqual(status, 400)

    async def test_damage_kill_respawn_and_despawn(self):
        await self.start_server()
        status, payload = await self.request(
            "POST", "/api/world/spawn", {"name": "Buma"}
        )
        serial = payload["npc"]["serial"]
        status, payload = await self.request(
            "POST",
            "/api/world/damage",
            {"serial": serial, "amount": 30, "now": 100},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["result"]["life"], 70)
        self.assertFalse(payload["result"]["killed"])
        hub = self.server.world_hub
        self.assertTrue(
            hub.register(
                77,
                "Watcher",
                char_info("Watcher", 77),
                (300, 0, 400),
                area=3,
                account="watch",
            )
        )
        writer = FakeWriter()
        self.server._clients[77] = (writer, asyncio.Lock())
        hub.drain()
        status, payload = await self.request(
            "POST",
            "/api/world/damage",
            {"serial": serial, "amount": 70, "now": 100},
        )
        self.assertTrue(payload["result"]["killed"])
        self.assertEqual(payload["result"]["life"], 0)
        self.assertTrue(writer.buffer)
        self.assertIn(struct.pack("<I", serial), bytes(writer.buffer))
        status, payload = await self.request("GET", "/api/world")
        self.assertEqual(payload["npcs"], [])
        self.assertEqual(payload["pending_respawns"][0]["serial"], serial)
        self.assertEqual(payload["pending_respawns"][0]["respawn_at"], 105)
        status, payload = await self.request("GET", "/api/world/npcs")
        self.assertEqual(payload["npcs"], [])
        self.assertEqual(payload["pending_respawns"][0]["serial"], serial)
        status, payload = await self.request(
            "POST", "/api/world/respawn", {"now": 104}
        )
        self.assertEqual(payload["respawned"], [])
        status, payload = await self.request(
            "POST", "/api/world/respawn", {"now": 105}
        )
        self.assertEqual(payload["respawned"][0]["serial"], serial)
        status, _ = await self.request(
            "POST", "/api/world/damage", {"serial": 999, "amount": 1}
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST", "/api/world/damage", {"serial": serial, "amount": -1}
        )
        self.assertEqual(status, 400)
        status, payload = await self.request(
            "DELETE", f"/api/world/npcs/{serial}"
        )
        self.assertEqual(status, 200)
        status, _ = await self.request("DELETE", f"/api/world/npcs/{serial}")
        self.assertEqual(status, 404)

    async def test_world_tick_activate_and_clear(self):
        await self.start_server()
        await self.request("POST", "/api/world/spawn", {"name": "Guard"})
        status, payload = await self.request(
            "POST", "/api/world/tick", {"now": 200}
        )
        self.assertEqual(status, 200)
        self.assertTrue(payload["ok"])
        status, payload = await self.request(
            "POST", "/api/world/activate", {"area": 3}
        )
        self.assertEqual(status, 200, payload)
        spawned = payload["spawned"]
        self.assertEqual(
            sorted(npc["name"] for npc in spawned), ["Buma", "Guard"]
        )
        self.assertTrue(all(npc["area"] == 3 for npc in spawned))
        status, payload = await self.request(
            "POST", "/api/world/activate", {"area": 3}
        )
        self.assertEqual(payload["count"], 0)
        status, _ = await self.request(
            "POST", "/api/world/activate", {}
        )
        self.assertEqual(status, 400)
        status, payload = await self.request(
            "POST", "/api/world/clear", {"reset_serials": True}
        )
        self.assertEqual(status, 200)
        status, payload = await self.request("GET", "/api/world/npcs")
        self.assertEqual(payload["npcs"], [])

    async def test_world_maps_skills_and_character_sheet(self):
        await self.start_server()
        status, payload = await self.request("GET", "/api/world/maps")
        self.assertEqual(status, 200)
        maps = {item["area"]: item for item in payload["maps"]}
        self.assertIn(3, maps)
        self.assertEqual(maps[3]["name"], "village-2")
        self.assertEqual(maps[3]["catalog_npcs"], 1)
        self.assertEqual(maps[3]["catalog_monsters"], 1)
        self.assertEqual(maps[3]["live_npcs"], 0)
        await self.request("POST", "/api/world/spawn", {"name": "Guard"})
        await self.request("POST", "/api/world/spawn", {"name": "Buma"})
        status, payload = await self.request("GET", "/api/world/maps")
        maps = {item["area"]: item for item in payload["maps"]}
        self.assertEqual(maps[3]["live_npcs"], 1)
        self.assertEqual(maps[3]["live_monsters"], 1)
        self.assertEqual(maps[3]["center"][0], 200)
        self.assertEqual(maps[3]["center"][2], 300)
        status, payload = await self.request("GET", "/api/skills")
        self.assertEqual(status, 200)
        skills = {item["code"]: item for item in payload["skills"]}
        self.assertIn(0x01010101, skills)
        self.assertEqual(skills[0x01010101]["name"], "Slash")
        self.assertIn("damage_multiplier", skills[0x01010101])

        await self.request("POST", "/api/accounts", {"account": "player"})
        await self.request(
            "POST", "/api/accounts/player/characters", {"name": "Hero"}
        )
        self.assertTrue(
            self.storage.save_record("Hero", make_record("Hero", level=10))
        )
        status, payload = await self.request(
            "GET", "/api/characters/Hero/sheet"
        )
        self.assertEqual(status, 200, payload)
        sheet = payload["sheet"]
        self.assertEqual(sheet["header"]["level"], 10)
        self.assertEqual(sheet["inventory"], [])
        self.assertEqual(sheet["inventory_count"], 0)
        self.assertEqual(len(sheet["skills"]["points"]), 16)
        self.assertEqual(len(sheet["skills"]["tier5"]), 4)
        status, payload = await self.request("GET", "/api/characters/Hero")
        self.assertEqual(payload["sheet"]["header"]["name"], "Hero")
        self.assertFalse(self.storage.load_named_record("Hero") is None)
        self.assertIsNone(self.storage.load_named_record("Missing"))

    async def test_character_status_and_allocate(self):
        await self.start_server()
        await self.request("POST", "/api/accounts", {"account": "stats"})
        await self.request(
            "POST",
            "/api/accounts/stats/characters",
            {"name": "StatsHero", "starter": True},
        )
        live_state = SimpleNamespace(
            character_stats={}, character_money=0, weight=0, weight_max=0
        )
        self.assertTrue(
            self.server.world_hub.register(
                11,
                "StatsHero",
                char_info("StatsHero", 11),
                (0, 0, 0),
                area=3,
                connection=SimpleNamespace(state=live_state),
                account="stats",
            )
        )
        status, payload = await self.request(
            "GET", "/api/characters/StatsHero/status"
        )
        self.assertEqual(status, 200, payload)
        status_data = payload["status"]
        self.assertEqual(status_data["level"], 1)
        self.assertEqual(status_data["state_point_budget"], 99)
        self.assertEqual(status_data["quest_state_points"], 0)
        self.assertEqual(status_data["stats_total"], 0)
        self.assertEqual(status_data["state_point"], 99)
        self.assertEqual(status_data["stored_state_point"], 99)
        self.assertTrue(status_data["online"])
        self.assertEqual(status_data["live"][0]["name"], "StatsHero")
        self.assertEqual(
            status_data["attributes"],
            {
                "strength": 0,
                "spirit": 0,
                "talent": 0,
                "dexterity": 0,
                "health": 0,
            },
        )
        status, payload = await self.request(
            "POST",
            "/api/characters/StatsHero/status/allocate",
            {"attribute": "strength", "points": 5},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["allocated"], {"strength": 5})
        self.assertEqual(payload["state_point"], 94)
        self.assertEqual(payload["live_synced"], 1)
        self.assertEqual(payload["status"]["attributes"]["strength"], 5)
        self.assertEqual(payload["status"]["stats_total"], 5)
        live = self.server.world_hub.players()[0]
        self.assertEqual(
            struct.unpack_from("<i", self.server.world_hub._players[11].char_info, 188)[0],
            5,
        )
        self.assertEqual(
            struct.unpack_from("<i", self.server.world_hub._players[11].char_info, 336)[0],
            94,
        )
        self.assertEqual(live_state.character_stats["strength"], 5)
        pending = self.server.world_hub.drain()
        self.assertIn(11, pending)
        status, payload = await self.request(
            "POST",
            "/api/characters/StatsHero/status/allocate",
            {"spirit": 3, "health": 2},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["state_point"], 89)
        self.assertEqual(payload["status"]["attributes"]["spirit"], 3)
        self.assertEqual(payload["status"]["attributes"]["health"], 2)
        status, payload = await self.request(
            "GET", "/api/characters/StatsHero"
        )
        header = payload["sheet"]["header"]
        self.assertEqual(header["strength"], 5)
        self.assertEqual(header["spirit"], 3)
        self.assertEqual(header["health"], 2)
        self.assertEqual(header["state_point"], 89)
        self.assertEqual(payload["status"]["state_point"], 89)
        status, payload = await self.request(
            "POST",
            "/api/characters/StatsHero/status/allocate",
            {"attribute": "talent", "points": 90},
        )
        self.assertEqual(status, 400)
        self.assertIn("not enough status points", payload["error"])
        status, _ = await self.request(
            "POST",
            "/api/characters/StatsHero/status/allocate",
            {"attribute": "luck", "points": 1},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/characters/StatsHero/status/allocate",
            {"attribute": "spirit", "points": 0},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/characters/StatsHero/status/allocate",
            {},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "GET", "/api/characters/Missing/status"
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/characters/Missing/status/allocate",
            {"attribute": "strength", "points": 1},
        )
        self.assertEqual(status, 404)

    async def test_item_use_potion_restores_vitals_and_syncs_online(self):
        from server.item_info import item_info_from_requirement
        from server.item_requirements import ItemRequirementCatalog

        await self.start_server()
        await self.request("POST", "/api/accounts", {"account": "pot"})
        await self.request(
            "POST",
            "/api/accounts/pot/characters",
            {"name": "PotUser", "starter": True},
        )
        raw = self.storage.load_named_record("PotUser")
        payload = bytearray(raw)
        struct.pack_into("<2h", payload, p.CHAR_LIFE_OFFSET, 20, 100)
        struct.pack_into("<2h", payload, p.CHAR_MANA_OFFSET, 10, 50)
        struct.pack_into("<2h", payload, p.CHAR_STAMINA_OFFSET, 50, 100)
        struct.pack_into("<2H", payload, p.CHAR_WEIGHT_OFFSET, 3, 1000)

        def make_potion(code, name, count=1):
            requirement = self.server.item_requirements.get(code)
            self.assertIsNotNone(requirement)
            info = item_info_from_requirement(requirement, head=111)
            return p.RecordItem(
                item_count=count,
                x=0,
                y=0,
                position=0,
                info=info.to_bytes(),
                code=code,
                head=111,
                checksum=0,
                price=requirement.price,
                weight=requirement.weight,
                name=name,
            )

        items = [
            make_potion(0x04020100, "Mini Life Potion", count=2),
            make_potion(0x04010100, "Mini Mana Potion"),
            p.RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=0,
                info=item_info_from_requirement(
                    ItemRequirementCatalog().get(0x01010100), head=222
                ).to_bytes(),
                code=0x01010100,
                head=222,
                checksum=0,
                price=60,
                weight=5,
                name="Stone Axe",
            ),
        ]
        self.assertTrue(
            self.storage.save_record(
                "PotUser", p.replace_record_items(bytes(payload), items)
            )
        )
        live_state = SimpleNamespace(
            life=20,
            life_max=100,
            mana=10,
            mana_max=50,
            stamina=50,
            stamina_max=100,
            weight=3,
            weight_max=1000,
            character_stats={},
            character_money=0,
        )
        self.assertTrue(
            self.server.world_hub.register(
                33,
                "PotUser",
                char_info("PotUser", 33),
                (0, 0, 0),
                area=3,
                connection=SimpleNamespace(state=live_state),
                account="pot",
            )
        )
        self.server.world_hub.drain()

        status, payload = await self.request("GET", "/api/characters/PotUser/sheet")
        self.assertEqual(status, 200, payload)
        inventory = payload["sheet"]["inventory"]
        self.assertTrue(inventory[0]["usable"])
        self.assertEqual(inventory[0]["life_restore"], 60)
        self.assertEqual(inventory[0]["mana_restore"], 0)
        self.assertFalse(inventory[2]["usable"])

        status, payload = await self.request(
            "POST",
            "/api/characters/PotUser/items/use",
            {"item_index": 0},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["item"]["name"], "Mini Life Potion")
        self.assertEqual(payload["item"]["remaining"], 1)
        self.assertEqual(
            payload["restored"], {"life": 60, "mana": 0, "stamina": 0}
        )
        self.assertEqual(payload["vitals"]["life"], 80)
        self.assertEqual(payload["vitals"]["weight"], 2)
        self.assertEqual(payload["live_synced"], 1)
        self.assertEqual(live_state.life, 80)
        self.assertEqual(live_state.weight, 2)
        live_info = self.server.world_hub._players[33].char_info
        self.assertEqual(struct.unpack_from("<2h", live_info, 292), (80, 100))
        self.assertEqual(struct.unpack_from("<2H", live_info, 256), (2, 1000))
        self.assertIn(33, self.server.world_hub.drain())
        status, payload = await self.request("GET", "/api/characters/PotUser")
        header = payload["sheet"]["header"]
        self.assertEqual(header["life"], 80)
        self.assertEqual(header["mana"], 10)
        self.assertEqual(header["stamina"], 50)
        self.assertEqual(header["weight"], 2)
        self.assertEqual(payload["sheet"]["inventory"][0]["count"], 1)

        # Select by code instead of index and restore mana up to max.
        status, payload = await self.request(
            "POST",
            "/api/characters/PotUser/items/use",
            {"item_code": 0x04010100},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["item_index"], 1)
        self.assertEqual(payload["restored"]["mana"], 40)
        self.assertEqual(payload["vitals"]["mana"], 50)
        self.assertEqual(live_state.mana, 50)

        status, payload = await self.request(
            "POST",
            "/api/characters/PotUser/items/use",
            {"item_index": 0, "item_code": 0x04010100},
        )
        self.assertEqual(status, 400)
        status, payload = await self.request(
            "POST",
            "/api/characters/PotUser/items/use",
            {"item_index": 1},
        )
        self.assertEqual(status, 400)
        self.assertIn("not a potion", payload["error"])
        status, _ = await self.request(
            "POST", "/api/characters/PotUser/items/use", {}
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST", "/api/characters/PotUser/items/use", {"item_index": 9}
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/characters/PotUser/items/use",
            {"item_code": 0x04030100},
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/characters/Missing/items/use",
            {"item_index": 0},
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/characters/bad%2Fname/items/use",
            {"item_index": 0},
        )
        self.assertEqual(status, 400)

    async def test_skill_learn_and_use_with_combat_and_cooldown(self):
        await self.start_server()
        await self.request("POST", "/api/accounts", {"account": "skill"})
        await self.request(
            "POST", "/api/accounts/skill/characters", {"name": "SkillHero"}
        )
        self.assertTrue(
            self.storage.save_record("SkillHero", make_record("SkillHero", level=20))
        )
        status, payload = await self.request(
            "POST", "/api/world/spawn", {"name": "Buma"}
        )
        monster_serial = payload["npc"]["serial"]

        status, _ = await self.request(
            "POST",
            "/api/characters/Missing/skills/learn",
            {"code": 0x01010101},
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/characters/bad%2Fname/skills/learn",
            {"code": 0x01010101},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/learn",
            {"code": 0x7FFF0001},
        )
        self.assertEqual(status, 404)
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/learn",
            {"code": 0x01010501},
        )
        self.assertEqual(status, 400)
        self.assertIn("below required", payload["error"])

        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/learn",
            {"code": 0x01010102},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["skill"]["name"], "Power Strike")
        self.assertEqual(payload["skill"]["rank"], 1)
        self.assertEqual(payload["skills"]["skill_points"], 3)
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/learn",
            {"code": 0x01010102},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["skill"]["rank"], 2)
        self.assertEqual(payload["skills"]["skill_points"], 0)
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/learn",
            {"code": 0x01010102},
        )
        self.assertEqual(status, 400)
        self.assertIn("not enough skill points", payload["error"])
        status, payload = await self.request("GET", "/api/characters/SkillHero")
        self.assertEqual(payload["skills"]["skills"][0]["rank"], 2)
        self.assertEqual(payload["skills"]["skill_points"], 0)

        status, _ = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {"code": 0x01010101, "now": 1000},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {"code": 0x7FFF0001, "now": 1000},
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/characters/Missing/skills/use",
            {"code": 0x01010102, "now": 1000},
        )
        self.assertEqual(status, 404)

        # Invalid target must not consume the cooldown.
        status, _ = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {
                "code": 0x01010102,
                "target_serial": 999999,
                "base_damage": 20,
                "now": 1000,
            },
        )
        self.assertEqual(status, 404)
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {
                "code": 0x01010102,
                "target_serial": monster_serial,
                "base_damage": 20,
                "now": 1000,
            },
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["damage"], 30)
        self.assertEqual(payload["result"]["life"], 70)
        self.assertFalse(payload["result"]["killed"])
        self.assertEqual(payload["next_use_epoch"], 1005)
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {
                "code": 0x01010102,
                "target_serial": monster_serial,
                "base_damage": 20,
                "now": 1003,
            },
        )
        self.assertEqual(status, 409)
        self.assertIn("cooldown", payload["error"])
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {
                "code": 0x01010102,
                "target_serial": monster_serial,
                "base_damage": 100,
                "now": 1005,
            },
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["damage"], 150)
        self.assertTrue(payload["result"]["killed"])
        self.assertEqual(payload["result"]["life"], 0)
        status, payload = await self.request(
            "POST",
            "/api/characters/SkillHero/skills/use",
            {"code": 0x01010102, "now": 1020},
        )
        self.assertEqual(status, 200, payload)
        self.assertIsNone(payload["result"])
        self.assertEqual(payload["damage"], 0)
        status, payload = await self.request(
            "GET", "/api/characters/SkillHero/skills"
        )
        self.assertEqual(payload["skills"]["skills"][0]["last_used_epoch"], 1020)

    async def test_preview_observer_tracks_players_trail_and_events(self):
        await self.start_server()
        hub = self.server.world_hub
        info = bytearray(char_info("Alpha", 11))
        struct.pack_into("<i", info, 184, 12)
        struct.pack_into("<I", info, 180, 3)
        struct.pack_into("<2h", info, 292, 80, 120)
        self.assertTrue(
            hub.register(
                11,
                "Alpha",
                bytes(info),
                (100, 0, 200),
                (1, 2, 3),
                0x80,
                3,
                account="acc-a",
                remote_ip="10.0.0.1",
                connect_time=1000,
            )
        )
        self.assertTrue(
            hub.register(
                22,
                "Bravo",
                char_info("Bravo", 22),
                (300, 0, 400),
                area=3,
                account="acc-b",
            )
        )
        hub.update_position(11, (150, 10, 250), (4, 5, 6), 3)
        hub.update_life(11, 70, 120)
        self.assertTrue(hub.observe_action(11, "chat", "hello"))
        self.assertFalse(hub.observe_action(999, "chat", "nope"))
        hub.update_position(11, (150, 10, 250), (4, 5, 6), 4)
        hub.unregister(22)

        status, payload = await self.request("GET", "/api/preview/players")
        self.assertEqual(status, 200)
        self.assertEqual([p["name"] for p in payload["players"]], ["Alpha"])
        player = payload["players"][0]
        self.assertEqual(player["level"], 12)
        self.assertEqual(player["job_code"], 3)
        self.assertEqual(player["life"], 70)
        self.assertEqual(player["life_max"], 120)
        self.assertEqual(player["account"], "acc-a")
        self.assertEqual(player["angle"], [4, 5, 6])
        self.assertEqual(player["area"], 4)

        status, payload = await self.request(
            "GET", "/api/preview/players/11"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["player"]["name"], "Alpha")
        trail = payload["trail"]
        self.assertEqual(
            [point["position"] for point in trail],
            [[100, 0, 200], [150, 10, 250], [150, 10, 250]],
        )
        self.assertEqual([point["area"] for point in trail], [3, 3, 4])
        status, _ = await self.request("GET", "/api/preview/players/999")
        self.assertEqual(status, 404)

        status, payload = await self.request(
            "GET", "/api/preview/trail/11?limit=2"
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["trail"]), 2)
        self.assertEqual(payload["trail"][-1]["area"], 4)
        status, payload = await self.request(
            "GET", "/api/preview/trail/999"
        )
        self.assertEqual(status, 404)

        status, payload = await self.request(
            "GET", "/api/preview/events?serial=11&limit=100"
        )
        self.assertEqual(status, 200)
        alpha_events = payload["events"]
        self.assertEqual(
            [event["type"] for event in alpha_events],
            ["enter", "move", "life", "chat", "area"],
        )
        self.assertEqual(alpha_events[1]["position"], [150, 10, 250])
        self.assertEqual(alpha_events[2]["life"], 70)
        self.assertEqual(alpha_events[3]["text"], "hello")
        self.assertEqual(alpha_events[4]["area"], 4)
        last_seq = payload["last_seq"]
        self.assertGreaterEqual(last_seq, 6)

        status, payload = await self.request(
            "GET",
            f"/api/preview/events?after={alpha_events[-1]['seq']}&limit=100",
        )
        self.assertEqual(
            [event["type"] for event in payload["events"]], ["leave"]
        )
        self.assertEqual(payload["events"][0]["serial"], 22)
        status, payload = await self.request(
            "GET",
            f"/api/preview/events?after={alpha_events[1]['seq']}&serial=11",
        )
        self.assertEqual(
            [event["type"] for event in payload["events"]],
            ["life", "chat", "area"],
        )
        status, payload = await self.request(
            "GET", "/api/preview/events?account=acc-b"
        )
        self.assertEqual(
            [event["type"] for event in payload["events"]],
            ["enter", "leave"],
        )
        status, payload = await self.request(
            "GET", "/api/preview/events?type=move,area&limit=100"
        )
        self.assertEqual(
            [event["type"] for event in payload["events"]],
            ["move", "area"],
        )
        status, payload = await self.request(
            "GET", "/api/preview/events?limit=2"
        )
        self.assertEqual(len(payload["events"]), 2)
        self.assertEqual(payload["events"][-1]["type"], "leave")
        status, _ = await self.request(
            "GET", "/api/preview/events?after=bad"
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "GET", "/api/preview/events?limit=0"
        )
        self.assertEqual(status, 400)

    async def test_shop_sell_and_warehouse_operations(self):
        await self.start_server()
        status, payload = await self.request(
            "POST", "/api/world/spawn", {"name": "Guard"}
        )
        serial = payload["npc"]["serial"]
        await self.request("POST", "/api/accounts", {"account": "trade"})
        await self.request(
            "POST",
            "/api/accounts/trade/characters",
            {"name": "Seller", "starter": True},
        )
        live_state = SimpleNamespace(
            character_stats={}, character_money=0, weight=0, weight_max=0
        )
        self.server.world_hub.register(
            44,
            "Seller",
            char_info("Seller", 44),
            (0, 0, 0),
            area=3,
            connection=SimpleNamespace(state=live_state),
            account="trade",
        )
        self.server.world_hub.drain()
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/shop/buy",
            {"serial": serial, "item_code": 0x01010100, "count": 1},
        )
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["money"], 9940)
        self.assertEqual(payload["weight"], 5)

        status, payload = await self.request(
            "GET",
            f"/api/world/npcs/{serial}/warehouse?character=Seller",
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["npc"]["name"], "Guard")
        self.assertEqual(payload["warehouse"], {"money": 0, "items": []})
        status, _ = await self.request(
            "GET", f"/api/world/npcs/{serial}/warehouse"
        )
        self.assertEqual(status, 400)

        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/shop/sell",
            {
                "serial": serial,
                "item_code": 0x01010100,
                "item_index": 0,
            },
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["item"]["name"], "Stone Axe")
        self.assertEqual(payload["item"]["price"], 15)
        self.assertEqual(payload["money"], 9955)
        self.assertEqual(payload["weight"], 0)
        self.assertEqual(payload["live_synced"], 1)
        self.assertEqual(live_state.character_money, 9955)
        self.assertEqual(live_state.weight, 0)
        status, payload = await self.request(
            "GET", "/api/characters/Seller"
        )
        self.assertEqual(payload["sheet"]["inventory"], [])

        # Potions are blocked from selling; buy one and try.
        await self.request(
            "POST",
            "/api/characters/Seller/shop/buy",
            {"serial": serial, "item_code": 0x04020100, "count": 1},
        )
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/shop/sell",
            {"serial": serial, "item_code": 0x04020100},
        )
        self.assertEqual(status, 400)
        self.assertIn("cannot be sold", payload["error"])

        # Buy equipment again and deposit into the warehouse.
        await self.request(
            "POST",
            "/api/characters/Seller/shop/buy",
            {"serial": serial, "item_code": 0x01010100, "count": 1},
        )
        status, payload = await self.request(
            "GET", "/api/characters/Seller"
        )
        inventory = payload["sheet"]["inventory"]
        axe_index = next(
            index
            for index, item in enumerate(inventory)
            if item["code"] == 0x01010100
        )
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/deposit",
            {"serial": serial, "item_index": axe_index},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["slot_index"], 0)
        self.assertEqual(payload["warehouse"]["items"][0]["name"], "Stone Axe")
        self.assertEqual(payload["weight"], 1)
        status, payload = await self.request(
            "GET",
            "/api/characters/Seller",
        )
        self.assertEqual(
            [item["code"] for item in payload["sheet"]["inventory"]],
            [0x04020100],
        )
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/deposit",
            {"serial": serial, "item_index": 0},
        )
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["warehouse"]["items"]), 2)
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/withdraw",
            {"serial": serial, "slot_index": 0},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["item"]["name"], "Stone Axe")
        self.assertEqual(len(payload["warehouse"]["items"]), 1)
        status, _ = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/withdraw",
            {"serial": serial, "slot_index": 77},
        )
        self.assertEqual(status, 404)

        money_before = 10000 - 60 + 15 - 25 - 60
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/money",
            {"serial": serial, "action": "deposit", "amount": 100},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["money"], money_before - 100)
        self.assertEqual(payload["warehouse"]["money"], 100)
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/money",
            {"serial": serial, "action": "withdraw", "amount": 40},
        )
        self.assertEqual(payload["money"], money_before - 60)
        self.assertEqual(payload["warehouse"]["money"], 60)
        status, payload = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/money",
            {"serial": serial, "action": "withdraw", "amount": 61},
        )
        self.assertEqual(status, 400)
        self.assertIn("warehouse money", payload["error"])
        status, _ = await self.request(
            "POST",
            "/api/characters/Seller/warehouse/money",
            {"serial": serial, "action": "deposit", "amount": 0},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "GET", "/api/world/npcs/999999/warehouse?character=Seller"
        )
        self.assertEqual(status, 404)

    async def test_npc_shop_purchase_and_quest_offer(self):
        await self.start_server()
        status, payload = await self.request(
            "POST", "/api/world/spawn", {"name": "Guard"}
        )
        npc_serial = payload["npc"]["serial"]
        status, payload = await self.request(
            "GET", f"/api/world/npcs/{npc_serial}/shop"
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["npc"]["name"], "Guard")
        self.assertTrue(payload["npc"]["warehouse"])
        item = payload["items"][0]
        self.assertEqual(item["name"], "Mini Life Potion")
        self.assertEqual(item["price"], 25)
        self.assertEqual(item["weight"], 1)
        self.assertTrue(item["available"])
        await self.request("POST", "/api/accounts", {"account": "shop"})
        await self.request(
            "POST",
            "/api/accounts/shop/characters",
            {"name": "Hero", "starter": True},
        )
        live_state = SimpleNamespace(
            character_stats={}, character_money=0, weight=0, weight_max=0
        )
        self.server.world_hub.register(
            33,
            "Hero",
            char_info("Hero", 33),
            (0, 0, 0),
            area=3,
            connection=SimpleNamespace(state=live_state),
            account="shop",
        )
        self.server.world_hub.drain()
        status, payload = await self.request(
            "POST",
            "/api/characters/Hero/shop/buy",
            {
                "serial": npc_serial,
                "item_code": 0x04020100,
                "count": 2,
            },
        )
        self.assertEqual(status, 201, payload)
        self.assertEqual(payload["live_synced"], 1)
        self.assertEqual(live_state.character_money, 9950)
        self.assertEqual(live_state.weight, 2)
        live_player = self.server.world_hub._players[33].char_info
        self.assertEqual(struct.unpack_from("<i", live_player, 324)[0], 9950)
        self.assertEqual(
            struct.unpack_from("<2h", live_player, 256), (2, 1000)
        )
        self.assertIn(33, self.server.world_hub.drain())
        self.assertEqual(payload["item"]["name"], "Mini Life Potion")
        self.assertEqual(payload["item"]["count"], 2)
        self.assertEqual(payload["item"]["total"], 50)
        self.assertEqual(payload["money"], 9950)
        self.assertEqual(payload["weight"], 2)
        status, payload = await self.request("GET", "/api/characters/Hero")
        self.assertEqual(payload["sheet"]["header"]["money"], 9950)
        self.assertEqual(payload["sheet"]["header"]["weight"], 2)
        inventory = payload["sheet"]["inventory"]
        self.assertEqual(len(inventory), 1)
        self.assertEqual(inventory[0]["code"], 0x04020100)
        self.assertEqual(inventory[0]["name"], "Mini Life Potion")
        self.assertEqual(inventory[0]["count"], 2)
        status, payload = await self.request(
            "POST",
            "/api/characters/Hero/shop/buy",
            {
                "serial": npc_serial,
                "item_code": 0x04020100,
                "count": 1000,
            },
        )
        self.assertEqual(status, 400)
        self.assertIn("potion space", payload["error"])
        status, payload = await self.request(
            "POST",
            "/api/characters/Hero/shop/buy",
            {"serial": npc_serial, "item_code": 0x03010100, "count": 1},
        )
        self.assertEqual(status, 400)
        self.assertIn("not sold", payload["error"])
        status, _ = await self.request(
            "GET", "/api/world/npcs/999999/shop"
        )
        self.assertEqual(status, 404)

        status, payload = await self.request("POST", "/api/accounts", {"account": "quest"})
        await self.request(
            "POST",
            "/api/accounts/quest/characters",
            {"name": "QuestHero", "starter": True},
        )
        status, payload = await self.request(
            "GET",
            f"/api/world/npcs/{npc_serial}/quests?character=QuestHero",
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(
            [quest["quest_id"] for quest in payload["offers"]], [1]
        )
        self.assertEqual(payload["offers"][0]["title"], "A Word with Derik")
        self.assertEqual(payload["active"], [])
        status, payload = await self.request(
            "POST",
            "/api/characters/QuestHero/quests/accept",
            {"quest_id": 1, "giver": "Guard"},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["state"]["active"], [1])
        self.assertEqual(
            self.storage.load_quest_state("QuestHero")["active"], [1]
        )
        status, payload = await self.request(
            "GET",
            f"/api/world/npcs/{npc_serial}/quests?character=QuestHero",
        )
        self.assertEqual(payload["offers"], [])
        self.assertEqual(
            [quest["quest_id"] for quest in payload["active"]], [1]
        )
        status, _ = await self.request(
            "POST",
            "/api/characters/QuestHero/quests/accept",
            {"quest_id": 1, "giver": "Guard"},
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST",
            "/api/characters/QuestHero/quests/accept",
            {"quest_id": 3, "giver": "Guard"},
        )
        self.assertEqual(status, 409)
        status, payload = await self.request(
            "POST",
            "/api/characters/QuestHero/quests/abandon",
            {"quest_id": 1},
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["state"]["active"], [])
        status, _ = await self.request(
            "POST",
            "/api/characters/Missing/quests/accept",
            {"quest_id": 1, "giver": "Guard"},
        )
        self.assertEqual(status, 404)
        status, payload = await self.request(
            "POST", "/api/world/spawn", {"name": "Buma"}
        )
        monster_serial = payload["npc"]["serial"]
        status, _ = await self.request(
            "GET", f"/api/world/npcs/{monster_serial}/shop"
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "GET", f"/api/world/npcs/{monster_serial}/quests"
        )
        self.assertEqual(status, 400)

    # -- players / broadcast ----------------------------------------------

    async def test_players_list_detail_message_broadcast_and_kick(self):
        await self.start_server()
        hub = self.server.world_hub
        hub.register(11, "Alpha", char_info("Alpha", 11), (100, 0, 200), area=3)
        hub.register(22, "Bravo", char_info("Bravo", 22), (300, 0, 400), area=3)
        hub.drain()

        status, payload = await self.request("GET", "/api/players")
        self.assertEqual(status, 200)
        self.assertEqual(payload["count"], 2)
        self.assertEqual(
            [item["name"] for item in payload["players"]], ["Alpha", "Bravo"]
        )
        status, payload = await self.request("GET", "/api/players/11")
        self.assertEqual(status, 200)
        self.assertEqual(payload["player"]["account"], "")
        status, _ = await self.request("GET", "/api/players/99")
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST", "/api/players/11/message", {"text": "hello"}
        )
        self.assertEqual(status, 200)
        pending = hub.drain()
        self.assertIn(11, pending)
        self.assertEqual(
            struct.unpack_from("<i", pending[11][0], 4)[0] & 0xFFFFFFFF,
            p.SM_TRANSCODE_CHATMESSAGE,
        )
        status, _ = await self.request(
            "POST", "/api/players/11/message", {"text": ""}
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST", "/api/players/99/message", {"text": "x"}
        )
        self.assertEqual(status, 404)
        status, payload = await self.request(
            "POST", "/api/broadcast", {"text": "all"}
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["sent"], 2)
        self.assertEqual(set(hub.drain()), {11, 22})
        status, _ = await self.request(
            "POST", "/api/players/11/kick", {}
        )
        self.assertEqual(status, 409)
        writer = FakeWriter()
        self.server._clients[11] = (writer, asyncio.Lock())
        status, payload = await self.request(
            "POST", "/api/players/11/kick", {}
        )
        self.assertEqual(status, 200)
        self.assertTrue(writer.closed)
        status, _ = await self.request(
            "POST", "/api/players/99/kick", {}
        )
        self.assertEqual(status, 404)

    # -- ground / parties / trades / clans --------------------------------

    async def test_ground_list_and_remove(self):
        await self.start_server()
        data = b"\x01" * 532
        item = self.server.ground_items.add(
            data, 0x01010100, "Sword", 1, 2, 3, owner="Hero"
        )
        status, payload = await self.request("GET", "/api/ground")
        self.assertEqual(status, 200)
        self.assertEqual(len(payload["ground"]), 1)
        entry = payload["ground"][0]
        self.assertEqual(entry["serial"], item.serial)
        self.assertEqual(base64.b64decode(entry["item_base64"]), data)
        status, payload = await self.request(
            "DELETE", f"/api/ground/{item.serial}"
        )
        self.assertEqual(status, 200)
        status, _ = await self.request(
            "DELETE", f"/api/ground/{item.serial}"
        )
        self.assertEqual(status, 404)
        status, payload = await self.request("GET", "/api/ground")
        self.assertEqual(payload["ground"], [])

    async def test_parties_trades_and_clans_snapshots(self):
        await self.start_server()
        self.assertTrue(self.server.party_registry.invite(11, 22))
        status, payload = await self.request("GET", "/api/parties")
        self.assertEqual(
            payload["invites"], [{"inviter": 11, "target": 22}]
        )
        self.assertIsNotNone(self.server.party_registry.accept(11, 22))
        status, payload = await self.request("GET", "/api/parties")
        self.assertEqual(
            payload["parties"], [{"master": 11, "members": [11, 22]}]
        )
        self.assertTrue(self.server.trade_registry.request(11, 22))
        status, payload = await self.request("GET", "/api/trades")
        self.assertEqual(
            payload["pending"], [{"requester": 11, "target": 22}]
        )
        self.assertTrue(self.server.trade_registry.accept(22, 11))
        status, payload = await self.request("GET", "/api/trades")
        self.assertIn({"first": 11, "second": 22}, payload["pairs"])
        clan = Clan(
            7,
            "Kings",
            founder="Hero",
            members=[ClanMember("Hero", "acc", 2, 1, 50, 1)],
        )
        with self.server.clan_registry._lock:
            self.server.clan_registry.clans.append(clan)
        status, payload = await self.request("GET", "/api/clans")
        self.assertEqual(payload["clans"][0]["name"], "Kings")
        self.assertEqual(payload["next_id"], 1)

    async def test_party_live_actions_broadcast_packets(self):
        await self.start_server()
        hub = self.server.world_hub
        for serial, name in ((11, "Alpha"), (22, "Bravo"), (33, "Charlie")):
            hub.register(
                serial,
                name,
                char_info(name, serial),
                (serial, 0, serial * 2),
                area=3,
            )
        hub.drain()

        status, payload = await self.request(
            "POST",
            "/api/parties/invite",
            {"inviter": 11, "target": 22},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(
            payload["invite"], {"inviter": 11, "target": 22}
        )
        packets = hub.drain()
        request_packet = packets[22][0]
        self.assertEqual(
            struct.unpack_from("<4i", request_packet, 0)[1],
            p.SM_TRANSCODE_PARTY_REQUEST,
        )
        self.assertEqual(
            struct.unpack_from("<4i", request_packet, 0)[3], 11
        )
        status, _ = await self.request(
            "POST",
            "/api/parties/invite",
            {"inviter": 11, "target": 11},
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST",
            "/api/parties/invite",
            {"inviter": 11, "target": 999},
        )
        self.assertEqual(status, 404)

        status, payload = await self.request(
            "POST",
            "/api/parties/accept",
            {"inviter": 11, "target": 22},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["party"]["master"], 11)
        self.assertEqual(payload["party"]["members"], [11, 22])
        self.assertEqual(payload["party"]["names"]["22"], "Bravo")
        packets = hub.drain()
        for serial in (11, 22):
            codes = [
                struct.unpack_from("<i", packet, 4)[0]
                for packet in packets[serial]
            ]
            self.assertIn(p.SM_TRANSCODE_PARTY_UPDATE, codes)
            self.assertIn(p.SM_TRANSCODE_PARTY_PLAYUPDATE, codes)

        await self.request(
            "POST", "/api/parties/invite", {"inviter": 11, "target": 33}
        )
        status, payload = await self.request(
            "POST",
            "/api/parties/accept",
            {"inviter": 11, "target": 33},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["party"]["members"], [11, 22, 33])
        hub.drain()
        status, payload = await self.request(
            "POST",
            "/api/parties/transfer",
            {"master": 11, "target": 22},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["party"]["master"], 22)
        packets = hub.drain()
        self.assertEqual(sorted(packets), [11, 22, 33])
        status, _ = await self.request(
            "POST",
            "/api/parties/transfer",
            {"master": 11, "target": 33},
        )
        self.assertEqual(status, 409)

        status, payload = await self.request(
            "POST", "/api/parties/chat", {"serial": 22, "text": "hi team"}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["sent"], 2)
        packets = hub.drain()
        for serial in (11, 33):
            whisper = packets[serial][0]
            size, code, dw_ip, sender = struct.unpack_from(
                "<iiII", whisper, 0
            )
            self.assertEqual(code, p.SM_TRANSCODE_WHISPERMESSAGE)
            self.assertEqual(dw_ip, 4)
            self.assertEqual(sender, 22)
            self.assertIn(b"hi team", whisper)
        status, _ = await self.request(
            "POST", "/api/parties/chat", {"serial": 22, "text": "x" * 256}
        )
        self.assertEqual(status, 400)

        status, payload = await self.request(
            "POST", "/api/parties/kick", {"master": 22, "target": 33}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["party"]["members"], [11, 22])
        packets = hub.drain()
        self.assertEqual(
            struct.unpack_from("<i", packets[33][0], 4)[0],
            p.SM_TRANSCODE_PARTY_RELEASE,
        )
        status, payload = await self.request(
            "POST", "/api/parties/leave", {"serial": 11}
        )
        self.assertEqual(status, 200, payload)
        self.assertFalse(payload["disbanded"])
        self.assertEqual(payload["remaining"], [22])
        hub.drain()
        status, payload = await self.request(
            "POST", "/api/parties/leave", {"serial": 22}
        )
        self.assertEqual(status, 200, payload)
        self.assertTrue(payload["disbanded"])
        self.assertIsNone(payload["party"])
        packets = hub.drain()
        codes = [
            struct.unpack_from("<i", packet, 4)[0]
            for packet in packets[22]
        ]
        self.assertIn(p.SM_TRANSCODE_PARTY_RELEASE, codes)
        status, _ = await self.request(
            "POST", "/api/parties/leave", {"serial": 22}
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST", "/api/parties/chat", {"serial": 22, "text": "x"}
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST", "/api/parties/leave", {}
        )
        self.assertEqual(status, 400)

    async def test_trade_live_actions_relay_packets(self):
        await self.start_server()
        hub = self.server.world_hub
        for serial, name in ((11, "Alpha"), (22, "Bravo"), (33, "Charlie")):
            hub.register(
                serial,
                name,
                char_info(name, serial),
                (serial, 0, serial * 2),
                area=3,
            )
        hub.drain()

        status, payload = await self.request(
            "POST",
            "/api/trades/request",
            {"sender": 11, "target": 22},
        )
        self.assertEqual(status, 200, payload)
        packet = hub.drain()[22][0]
        command = p.unpack_command(packet)
        self.assertEqual(command.code, p.SM_TRANSCODE_TRADE_REQUST)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (0, 22, 11))
        status, _ = await self.request(
            "POST",
            "/api/trades/accept",
            {"acceptor": 22, "requester": 11},
        )
        self.assertEqual(status, 200)
        packet = hub.drain()[11][0]
        command = p.unpack_command(packet)
        self.assertEqual(command.code, p.SM_TRANSCODE_TRADE_REQUST)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (1, 11, 22))
        status, payload = await self.request(
            "POST",
            "/api/trades/confirm",
            {"sender": 11, "target": 22},
        )
        self.assertEqual(status, 200, payload)
        packet = hub.drain()[22][0]
        command = p.unpack_command(packet)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (2, 22, 11))
        self.assertEqual(self.server.trade_registry.partner(11), 22)
        status, payload = await self.request(
            "POST", "/api/trades/cancel", {"serial": 22}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["peer"], 11)
        self.assertIsNotNone(payload["cancelled_pair"])
        packet = hub.drain()[11][0]
        command = p.unpack_command(packet)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (3, 11, 22))
        self.assertIsNone(self.server.trade_registry.partner(11))
        status, _ = await self.request(
            "POST", "/api/trades/cancel", {"serial": 11}
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST",
            "/api/trades/accept",
            {"acceptor": 22, "requester": 11},
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST",
            "/api/trades/confirm",
            {"sender": 11, "target": 22},
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST",
            "/api/trades/request",
            {"sender": 11, "target": 999},
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST", "/api/trades/request", {"sender": 11}
        )
        self.assertEqual(status, 400)

        # Pending request cancelled by its target.
        await self.request(
            "POST",
            "/api/trades/request",
            {"sender": 11, "target": 33},
        )
        hub.drain()
        status, payload = await self.request(
            "POST", "/api/trades/cancel", {"serial": 33}
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["peer"], 11)
        self.assertIsNone(payload["cancelled_pair"])
        packet = hub.drain()[11][0]
        command = p.unpack_command(packet)
        self.assertEqual((command.lparam, command.wparam, command.sparam), (3, 11, 33))

    # -- accounts / characters --------------------------------------------

    async def test_accounts_and_characters_crud(self):
        await self.start_server()
        status, payload = await self.request("GET", "/api/accounts")
        self.assertEqual(payload["accounts"], [])
        status, payload = await self.request(
            "POST", "/api/accounts", {"account": "player"}
        )
        self.assertEqual(status, 201)
        self.assertEqual(payload["account"], "player")
        status, payload = await self.request("GET", "/api/accounts")
        self.assertEqual(payload["accounts"], ["player"])
        status, payload = await self.request("GET", "/api/accounts/player")
        self.assertEqual(status, 200)
        self.assertEqual(payload["characters"], [])
        status, _ = await self.request("GET", "/api/accounts/missing")
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST", "/api/accounts", {"account": "../evil"}
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/accounts/player/characters",
            {"name": "Hero"},
        )
        self.assertEqual(status, 201)
        self.assertTrue(
            self.storage.save_record("Hero", make_record("Hero", level=1))
        )
        status, payload = await self.request(
            "GET", "/api/accounts/player/characters"
        )
        self.assertEqual(payload["characters"][0]["name"], "Hero")
        status, _ = await self.request(
            "POST",
            "/api/accounts/player/characters",
            {"name": "hero"},
        )
        self.assertEqual(status, 409)
        status, _ = await self.request(
            "POST",
            "/api/accounts/player/characters",
            {"name": "bad/name"},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST",
            "/api/accounts/missing/characters",
            {"name": "Other"},
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "DELETE", "/api/accounts/player/characters/Hero"
        )
        self.assertEqual(status, 200)
        status, _ = await self.request(
            "DELETE", "/api/accounts/player/characters/Hero"
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "POST",
            "/api/accounts/player/characters",
            {"name": "Starter", "starter": True},
        )
        self.assertEqual(status, 201)
        status, payload = await self.request(
            "GET", "/api/accounts/player/characters"
        )
        self.assertEqual(
            [item["name"] for item in payload["characters"]], ["Starter"]
        )
        status, payload = await self.request(
            "GET", "/api/characters/Starter"
        )
        self.assertEqual(status, 200)
        self.assertEqual(payload["sheet"]["header"]["level"], 1)

    async def test_record_get_put_and_character_profile(self):
        await self.start_server()
        await self.request("POST", "/api/accounts", {"account": "player"})
        await self.request(
            "POST", "/api/accounts/player/characters", {"name": "Hero"}
        )
        status, _ = await self.request(
            "GET", "/api/accounts/player/characters/Hero/record"
        )
        self.assertEqual(status, 404)
        raw = make_record("Hero", level=10)
        status, payload = await self.request(
            "PUT",
            "/api/accounts/player/characters/Hero/record",
            {"record_base64": base64.b64encode(raw).decode("ascii")},
        )
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["summary"]["level"], 10)
        status, payload = await self.request(
            "GET", "/api/accounts/player/characters/Hero/record"
        )
        self.assertEqual(status, 200)
        stored = base64.b64decode(payload["record_base64"])
        self.assertEqual(stored[:4], struct.pack("<i", 16384))
        status, _ = await self.request(
            "PUT",
            "/api/accounts/player/characters/Hero/record",
            {"record_base64": "not base64!!"},
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "PUT",
            "/api/accounts/player/characters/Hero/record",
            {"record_base64": base64.b64encode(b"x" * 32).decode()},
        )
        self.assertEqual(status, 400)

        self.assertTrue(
            self.storage.save_currency("Hero", {"counts": [1, 2, 3], "total": 123})
        )
        self.assertTrue(
            self.storage.save_prestige("Hero", {"level": 2, "points": 9})
        )
        self.assertTrue(self.storage.save_quest_state("Hero", {"quests": [1]}))
        self.assertTrue(
            self.storage.save_warehouse("Hero", empty_warehouse())
        )
        self.server.force_orb_ledger.set_or_create("Hero", 600)
        self.server.skill_ledger_store.grant_level_points("Hero", 20)

        status, payload = await self.request("GET", "/api/characters/Hero")
        self.assertEqual(status, 200, payload)
        self.assertEqual(payload["summary"]["level"], 10)
        self.assertEqual(payload["currency"]["total"], 123)
        self.assertEqual(payload["prestige"]["points"], 9)
        self.assertEqual(payload["quests"]["quests"], [1])
        self.assertTrue(payload["warehouse"]["exists"])
        self.assertEqual(payload["warehouse"]["money"], 0)
        self.assertTrue(payload["force-orb"]["active"])
        self.assertEqual(payload["skills"]["skill_points"], 6)
        status, payload = await self.request(
            "GET", "/api/characters/Hero/currency"
        )
        self.assertEqual(payload["currency"]["total"], 123)
        status, payload = await self.request(
            "GET", "/api/characters/Hero/force-orb"
        )
        self.assertEqual(payload["force-orb"]["item_code"], 0x05020100)
        status, _ = await self.request("GET", "/api/characters/Missing")
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "GET", "/api/characters/Hero/unknown"
        )
        self.assertEqual(status, 404)

    # -- audits / ledgers --------------------------------------------------

    async def test_audits_and_ledgers(self):
        await self.start_server()
        audit_path = self.root / "drop_audit.jsonl"
        audit_path.write_text(
            json.dumps({"id": 1})
            + "\n"
            + "not json\n"
            + json.dumps({"id": 2})
            + "\n"
            + json.dumps({"id": 3})
            + "\n",
            encoding="utf-8",
        )
        status, payload = await self.request("GET", "/api/audits")
        self.assertEqual(status, 200)
        names = [item["name"] for item in payload["audits"]]
        self.assertIn("drops", names)
        status, payload = await self.request(
            "GET", "/api/audits/drops?limit=2"
        )
        self.assertEqual(status, 200)
        self.assertEqual(
            [entry["id"] for entry in payload["entries"]], [2, 3]
        )
        status, _ = await self.request(
            "GET", "/api/audits/drops?limit=nope"
        )
        self.assertEqual(status, 400)
        status, _ = await self.request("GET", "/api/audits/unknown")
        self.assertEqual(status, 404)
        status, payload = await self.request("GET", "/api/ledgers/drops")
        self.assertEqual(status, 200)
        self.assertEqual(payload["entries"], [])
        status, payload = await self.request("GET", "/api/ledgers/recovery")
        self.assertEqual(payload["entries"], [])
        self.server.force_orb_ledger.set_or_create("Hero", 600)
        status, payload = await self.request(
            "GET", "/api/ledgers/force-orbs"
        )
        self.assertEqual(len(payload["entries"]), 1)
        self.assertEqual(payload["entries"][0]["character"], "Hero")

    # -- admin -------------------------------------------------------------

    async def test_admin_policy_and_command(self):
        await self.start_server()
        status, payload = await self.request("GET", "/api/admin/policy")
        self.assertEqual(status, 200)
        self.assertIn("admins", payload["policy"])
        status, _ = await self.request(
            "POST", "/api/admin/command", {"command": "/where"}
        )
        self.assertEqual(status, 503)
        (self.root / "admin_client.json").write_text(
            json.dumps(
                {
                    "account": "gm",
                    "password": "pw",
                    "character": "Hero",
                }
            ),
            encoding="utf-8",
        )
        with mock.patch.object(
            admin_client,
            "run_admin_command",
            return_value={"ok": True, "lines": ["done"]},
        ) as run:
            status, payload = await self.request(
                "POST",
                "/api/admin/command",
                {"command": "/where"},
            )
        self.assertEqual(status, 200)
        self.assertEqual(payload["response"], "done")
        kwargs = run.call_args
        self.assertEqual(kwargs.args[0], "127.0.0.1")
        self.assertEqual(kwargs.args[1], self.server.bound_port)
        self.assertEqual(kwargs.args[2], "/where")
        self.assertEqual(kwargs.args[3].account, "gm")
        with mock.patch.object(
            admin_client,
            "run_admin_command",
            side_effect=admin_client.AdminClientError("boom"),
        ):
            status, payload = await self.request(
                "POST", "/api/admin/command", {"command": "/where"}
            )
        self.assertEqual(status, 502)
        with mock.patch.object(
            admin_client,
            "run_admin_command",
            return_value={"ok": False, "error": "denied"},
        ):
            status, payload = await self.request(
                "POST", "/api/admin/command", {"command": "/where"}
            )
        self.assertEqual(status, 502)
        self.assertIn("denied", payload["error"])

    # -- protocol errors ---------------------------------------------------

    async def test_http_errors_and_methods(self):
        await self.start_server()
        status, _ = await self.request("GET", "/api/nope")
        self.assertEqual(status, 404)
        status, _ = await self.request("GET", "/not-api")
        self.assertEqual(status, 404)
        status, _ = await self.request("PATCH", "/api/health")
        self.assertEqual(status, 405)
        status, _ = await self.request(
            "POST",
            "/api/accounts",
            raw_body=b"account=player",
            content_type="text/plain",
        )
        self.assertEqual(status, 415)
        status, _ = await self.request(
            "POST", "/api/accounts", raw_body=b"{bad"
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "POST", "/api/accounts", raw_body=b"[]"
        )
        self.assertEqual(status, 400)
        status, _ = await self.request(
            "DELETE", "/api/characters/whatever"
        )
        self.assertEqual(status, 404)
        status, _ = await self.request(
            "GET", "/api/accounts/%2e%2e"
        )
        self.assertEqual(status, 400)

    async def test_api_disabled_by_default(self):
        server = PristonServer(
            config=self.config,
            storage=self.storage,
            world_catalog=(NPC, MONSTER),
        )
        self.assertIsNone(server.api_port)
        self.assertIsNone(server.api_bound_port)
        self.assertTrue(server.api_token)
        self.assertFalse(server.is_api_serving)


class ApiTokenTests(unittest.TestCase):
    def test_resolve_api_token_precedence_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            token = server_main.resolve_api_token(root, env={})
            path = root / "api_token"
            self.assertTrue(path.is_file())
            self.assertEqual(path.read_text(encoding="ascii").strip(), token)
            self.assertEqual(os.stat(path).st_mode & 0o777, 0o600)
            self.assertEqual(
                server_main.resolve_api_token(root, env={}), token
            )
            self.assertEqual(
                server_main.resolve_api_token(
                    root, env={"PT_API_TOKEN": "env-token"}
                ),
                "env-token",
            )
            self.assertEqual(
                server_main.resolve_api_token(
                    root, "explicit", {"PT_API_TOKEN": "env-token"}
                ),
                "explicit",
            )
            path.write_text("from-file\n", encoding="ascii")
            self.assertEqual(
                server_main.resolve_api_token(root, env={}), "from-file"
            )

    def test_parser_api_options(self):
        parser = server_main.build_parser()
        args = parser.parse_args([])
        self.assertIsNone(args.api_port)
        self.assertEqual(args.api_host, "127.0.0.1")
        self.assertIsNone(args.api_token)
        args = parser.parse_args(
            [
                "--api-port",
                "10019",
                "--api-token",
                "abc",
                "--api-host",
                "127.0.0.1",
            ]
        )
        self.assertEqual(args.api_port, 10019)
        self.assertEqual(args.api_token, "abc")


class HelperMethodTests(unittest.TestCase):
    def test_storage_account_listing_and_character_summary(self):
        with tempfile.TemporaryDirectory() as tmp:
            storage = GameStorage(Path(tmp))
            self.assertEqual(storage.list_accounts(), [])
            self.assertIsNone(storage.load_account("missing"))
            storage.ensure_account("player")
            storage.ensure_account("other")
            storage.create_character("player", "Hero")
            storage.save_record("Hero", make_record("Hero", level=12))
            self.assertEqual(storage.list_accounts(), ["other", "player"])
            self.assertEqual(storage.load_account("player").user_id, "player")
            self.assertIsNone(storage.load_account("../bad"))
            summary = storage.character_summary("Hero")
            self.assertIsNotNone(summary)
            self.assertEqual(summary.level, 12)
            self.assertIsNone(storage.character_summary("missing"))

    def test_force_orb_active_orbs_snapshot(self):
        import time

        now = int(time.time())
        with tempfile.TemporaryDirectory() as tmp:
            ledger = ForceOrbLedger(tmp, clock=lambda: now)
            ledger.set_or_create("Bravo", 600)
            ledger.set_or_create("Alpha", 300)
            self.assertEqual(
                [orb.character for orb in ledger.active_orbs()],
                ["Alpha", "Bravo"],
            )
            ledger._orbs["Alpha"].expiry_epoch = now - 10
            self.assertEqual(
                [orb.character for orb in ledger.active_orbs()], ["Bravo"]
            )

    def test_world_pending_respawns_order(self):
        from server.world import WorldState

        state = WorldState()
        npc = state.spawn(MONSTER, (1, 2, 3), serial=9)
        state.damage_monster(9, 1000, now=10)
        pending = state.pending_respawns()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].serial, npc.serial)
        self.assertEqual(pending[0].respawn_at, 15)


if __name__ == "__main__":
    unittest.main()
