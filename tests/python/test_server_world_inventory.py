from __future__ import annotations

import json
import struct
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p
from server.config import ServerConfig
from server.inventory import (
    InventoryItem,
    InventoryState,
    is_equipment,
    item_category,
    item_family,
    slot_name,
    stats_from,
)
from server.drops import DropGroup  # noqa: E402
from server.session import GameProtocol, SessionState
from server.storage import GameStorage
from server.world import (
    NpcDefinition,
    WorldState,
    load_world_catalog,
    next_dawn,
    pack_npc_player_info,
    pack_play_data,
    pack_play_data_entries,
    pack_play_data_group,
    pack_play_data_raw,
    pack_player_info,
    pack_play_data_groups,
    pack_play_data_entry_groups,
    parse_world_catalog,
    world_catalog_to_json,
)


def using_items_packet(code, items):
    data = bytearray(12 + len(items) * p.TRANS_USINGITEM_ENTRY_SIZE)
    struct.pack_into("<iii", data, 0, p.TRANS_USINGITEM_SIZE, code, len(items))
    offset = 12
    for item_code, performance in items:
        struct.pack_into("<I8h", data, offset, item_code, *performance)
        offset += p.TRANS_USINGITEM_ENTRY_SIZE
    return bytes(data)


def make_player_info_packet(*, name="Hero", serial=77, x=1000, y=0, z=2000, state=0x80):
    data = bytearray(p.SM_TRNAS_PLAYERINFO_SIZE)
    struct.pack_into("<ii", data, 0, p.SM_TRNAS_PLAYERINFO_SIZE, p.SM_TRANSCODE_PLAYERINFO)
    data[8:40] = p.encode_cstr(name, 32)
    data[40:104] = p.encode_cstr("char\\tmABCD\\c001.ini", 64)
    data[104:164] = p.encode_cstr("char\\tmABCD\\tmh-c03.inf", 60)
    struct.pack_into("<I", data, 8 + 160, serial)
    struct.pack_into(
        "<I7i", data, 8 + p.SM_CHAR_INFO_SIZE, 0, x, y, z, 0, 0, 0, state
    )
    return bytes(data)


class WorldStateTests(unittest.TestCase):
    def test_spawn_get_remove_nearby_and_clear(self):
        world = WorldState(serial_base=100)
        guard = NpcDefinition("Guard", "guard.ini")
        first = world.spawn(guard, (0, 0, 0))
        second = world.spawn(guard, (10, 0, 0))
        self.assertEqual((first.serial, second.serial), (100, 101))
        self.assertIs(world.get(100), first)
        self.assertIsNone(world.get(999))
        self.assertEqual(world.nearby((0, 0, 0), 0), (first,))
        self.assertEqual(world.nearby((0, 0, 0), 10), (first, second))
        self.assertTrue(world.remove(100))
        self.assertFalse(world.remove(100))
        world.clear(reset_serials=True)
        self.assertEqual(world.snapshot(), ())
        self.assertEqual(world.spawn(guard, (0, 0, 0)).serial, 100)

    def test_duplicate_and_zero_serial(self):
        world = WorldState()
        guard = NpcDefinition("Guard", "guard.ini")
        world.spawn(guard, (0, 0, 0), serial=5)
        with self.assertRaises(ValueError):
            world.spawn(guard, (0, 0, 0), serial=5)
        with self.assertRaises(ValueError):
            world.spawn(guard, (0, 0, 0), serial=0)

    def test_ensure_catalog_is_idempotent_and_uses_offsets(self):
        world = WorldState(serial_base=50)
        catalog = (
            NpcDefinition("A", "a.ini", spawn_offset=(10, 20, 30)),
            NpcDefinition("B", "b.ini", spawn_offset=(-10, 0, 0)),
        )
        spawned = world.ensure_catalog((1000, 2000, 3000), catalog)
        self.assertEqual(len(spawned), 2)
        self.assertEqual(spawned[0].position, (1010, 2020, 3030))
        self.assertEqual(spawned[1].position, (990, 2000, 3000))
        self.assertEqual(world.ensure_catalog((0, 0, 0), catalog), ())
        self.assertEqual(len(world.snapshot()), 2)
        world.clear()
        self.assertEqual(len(world.ensure_catalog((0, 0, 0), catalog)), 2)

    def test_ensure_catalog_per_area(self):
        world = WorldState(serial_base=50)
        catalog = (
            NpcDefinition("Global", "g.ini"),
            NpcDefinition("Area5", "a.ini", area=5),
        )
        spawned = world.ensure_catalog((0, 0, 0), catalog, area=0)
        self.assertEqual(
            [npc.definition.name for npc in spawned], ["Global"]
        )
        self.assertEqual(
            world.ensure_catalog((0, 0, 0), catalog, area=0), ()
        )
        spawned = world.ensure_catalog((10, 0, 0), catalog, area=5)
        self.assertEqual(
            [npc.definition.name for npc in spawned], ["Area5"]
        )
        self.assertEqual(spawned[0].position, (10, 0, 0))
        self.assertEqual(
            world.ensure_catalog((10, 0, 0), catalog, area=5), ()
        )
        self.assertEqual(
            world.ensure_catalog((0, 0, 0), catalog, area=0), ()
        )

    def test_forget_area_despawns_and_allows_respawn(self):
        world = WorldState(serial_base=50)
        catalog = (
            NpcDefinition("Global", "g.ini"),
            NpcDefinition("Area5", "a.ini", area=5),
        )
        world.ensure_catalog((0, 0, 0), catalog, area=5)
        self.assertEqual(len(world.snapshot()), 2)
        removed = world.forget_area(5)
        self.assertEqual(len(removed), 1)
        self.assertEqual(
            [npc.definition.name for npc in world.snapshot()], ["Global"]
        )
        spawned = world.ensure_catalog((0, 0, 0), catalog, area=5)
        self.assertEqual(
            [npc.definition.name for npc in spawned], ["Area5"]
        )
        world.forget_area(0)
        self.assertEqual(len(world.snapshot()), 2)

    def test_forget_area_distinguishes_global_from_explicit_area_zero(self):
        world = WorldState(serial_base=50)
        catalog = (
            NpcDefinition("Global", "g.ini"),
            NpcDefinition(
                "MapZero", "z.ini", area=0, global_scope=False
            ),
            NpcDefinition("Area5", "a.ini", area=5),
        )
        spawned = world.ensure_catalog((0, 0, 0), catalog, area=0)
        self.assertEqual(
            [npc.definition.name for npc in spawned],
            ["Global", "MapZero"],
        )
        self.assertFalse(spawned[1].global_scope)
        self.assertEqual(len(world.forget_area(0)), 1)
        self.assertEqual(
            [npc.definition.name for npc in world.snapshot()], ["Global"]
        )
        spawned = world.ensure_catalog((0, 0, 0), catalog, area=0)
        self.assertEqual(
            [npc.definition.name for npc in spawned], ["MapZero"]
        )
        spawned = world.ensure_catalog((0, 0, 0), catalog, area=5)
        self.assertEqual(
            [npc.definition.name for npc in spawned], ["Area5"]
        )
        world.forget_area(5)
        self.assertEqual(
            sorted(npc.definition.name for npc in world.snapshot()),
            ["Global", "MapZero"],
        )
        self.assertEqual(
            world.ensure_catalog((0, 0, 0), catalog, area=5)[0].area, 5
        )

    def test_forget_area_drops_pending_respawns(self):
        world = WorldState(serial_base=50)
        npc = world.spawn(
            NpcDefinition(
                "Area5", "a.ini", monster=True, life_max=1, respawn_seconds=10
            ),
            (0, 0, 0),
            area=5,
        )
        world.damage_monster(npc.serial, 1, now=0)
        self.assertIsNone(world.get(npc.serial))
        world.forget_area(5)
        self.assertEqual(world.respawn_due(100), ())

    def test_monster_attacks_respect_range_and_interval(self):
        world = WorldState(serial_base=50)
        world.spawn(
            NpcDefinition(
                "Fighter",
                "f.ini",
                monster=True,
                attack_power=7,
                attack_interval=2,
                stop_distance=100,
            ),
            (0, 0, 0),
            serial=9,
        )
        players = ((1, (150, 0, 0)),)
        attacks = world.monster_attacks(100, players)
        self.assertEqual(len(attacks), 1)
        self.assertEqual(
            (attacks[0].serial, attacks[0].target_serial, attacks[0].damage),
            (9, 1, 7),
        )
        self.assertEqual(world.monster_attacks(101, players), ())
        self.assertEqual(len(world.monster_attacks(102, players)), 1)
        self.assertEqual(
            len(world.monster_attacks(102, ((2, (150, 0, 0)),))), 1
        )
        self.assertEqual(
            world.monster_attacks(102, ((1, (1000, 0, 0)),)), ()
        )
        world.remove(9)
        self.assertEqual(world.monster_attacks(200, players), ())

    def test_monster_attack_disabled_by_default(self):
        world = WorldState(serial_base=50)
        world.spawn(
            NpcDefinition("Fighter", "f.ini", monster=True, attack_power=7),
            (0, 0, 0),
            serial=9,
        )
        self.assertEqual(
            world.monster_attacks(100, ((1, (10, 0, 0)),)), ()
        )

    def test_damage_monster_life_and_death(self):
        world = WorldState(serial_base=50)
        guard = world.spawn(NpcDefinition("Guard", "g.ini"), (0, 0, 0))
        self.assertIsNone(world.damage_monster(guard.serial, 10))
        mob = world.spawn(
            NpcDefinition(
                "Hound", "h.ini", monster=True, life_max=30
            ),
            (0, 0, 0),
        )
        first = world.damage_monster(mob.serial, 12)
        assert first is not None
        self.assertEqual((first.damage, first.life, first.killed), (12, 18, False))
        stored = world.get(mob.serial)
        assert stored is not None
        self.assertEqual(stored.life, 18)
        last = world.damage_monster(mob.serial, 99)
        assert last is not None
        self.assertEqual((last.damage, last.life, last.killed), (18, 0, True))
        self.assertIsNone(world.get(mob.serial))

    def test_map_monster_respawns_at_next_dawn_by_default(self):
        now = int(
            time.mktime((2026, 12, 26, 12, 0, 0, 0, 0, -1))
        )
        dawn = next_dawn(now)
        self.assertGreater(dawn, now)
        local = time.localtime(dawn)
        self.assertEqual((local.tm_hour, local.tm_min, local.tm_sec), (6, 0, 0))
        self.assertEqual(
            time.localtime(next_dawn(dawn)).tm_mday, local.tm_mday + 1
        )
        early = int(
            time.mktime((2026, 12, 26, 3, 0, 0, 0, 0, -1))
        )
        dawn_early = next_dawn(early)
        self.assertEqual(time.localtime(dawn_early).tm_mday, 26)
        self.assertEqual(
            time.localtime(next_dawn(now, 8)).tm_hour, 8
        )
        with self.assertRaises(ValueError):
            next_dawn(now, 24)
        with self.assertRaises(ValueError):
            WorldState(dawn_hour=24)

        world = WorldState(serial_base=50, dawn_hour=6)
        npc = world.spawn(
            NpcDefinition(
                "Hound",
                "h.ini",
                monster=True,
                life_max=10,
                respawn_seconds=0,
            ),
            (7, 8, 9),
            serial=60,
            angle=(1, 2, 3),
        )
        result = world.damage_monster(npc.serial, 999, now=now)
        assert result is not None
        self.assertTrue(result.killed)
        pending = world.pending_respawns()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].serial, 60)
        self.assertEqual(pending[0].respawn_at, dawn)
        self.assertEqual(world.respawn_due(dawn - 1), ())
        respawned = world.respawn_due(dawn)
        self.assertEqual(len(respawned), 1)
        self.assertEqual(respawned[0].serial, 60)
        self.assertEqual(respawned[0].life, 10)
        self.assertEqual(respawned[0].position, (7, 8, 9))
        self.assertEqual(respawned[0].home, (7, 8, 9))
        self.assertEqual(respawned[0].angle, (1, 2, 3))
        self.assertEqual(world.pending_respawns(), ())

    def test_monster_respawns_after_delay(self):
        world = WorldState(serial_base=50)
        world.spawn(
            NpcDefinition(
                "Hound",
                "h.ini",
                monster=True,
                life_max=10,
                respawn_seconds=5,
            ),
            (7, 8, 9),
            serial=60,
            angle=(1, 2, 3),
        )
        result = world.damage_monster(60, 999, now=100)
        assert result is not None
        self.assertTrue(result.killed)
        pending = world.pending_respawns()
        self.assertEqual(len(pending), 1)
        self.assertEqual(pending[0].respawn_at, 105)
        self.assertEqual(world.respawn_due(104), ())
        respawned = world.respawn_due(105)
        self.assertEqual(len(respawned), 1)
        self.assertEqual(respawned[0].serial, 60)
        self.assertEqual(respawned[0].life, 10)
        self.assertEqual(respawned[0].position, (7, 8, 9))
        self.assertEqual(respawned[0].home, (7, 8, 9))
        self.assertEqual(respawned[0].angle, (1, 2, 3))
        self.assertEqual(world.respawn_due(105), ())

    def test_monsters_chase_nearest_player(self):
        world = WorldState(serial_base=50)
        world.spawn(
            NpcDefinition(
                "Hound",
                "h.ini",
                monster=True,
                aggro_radius=1000,
                move_speed=100,
                stop_distance=0,
            ),
            (0, 0, 0),
            serial=60,
        )
        players = ((1, (500, 0, 0)),)
        self.assertEqual(world.tick_monsters(100, players), ())
        moved = world.tick_monsters(101, players)
        self.assertEqual(len(moved), 1)
        self.assertEqual(moved[0].position, (100, 0, 0))
        moved = world.tick_monsters(105, players)
        self.assertEqual(moved[0].position, (500, 0, 0))
        self.assertEqual(world.tick_monsters(106, players), ())
        moved = world.tick_monsters(107, ((1, (5000, 0, 0)),))
        self.assertEqual(moved[0].position, (400, 0, 0))
        moved = world.tick_monsters(112, ())
        self.assertEqual(moved[0].position, (0, 0, 0))
        self.assertEqual(world.tick_monsters(113, ()), ())

    def test_npc_definition_json_roundtrip(self):
        catalog = (
            NpcDefinition(
                "Guard",
                "g.ini",
                "gf.ini",
                level=10,
                spawn_offset=(1, 2, 3),
                shop_items=(4, 5),
                warehouse=True,
            ),
            NpcDefinition(
                "MapZero",
                "z.ini",
                area=0,
                global_scope=False,
            ),
            NpcDefinition(
                "Hound",
                "h.ini",
                monster=True,
                life_max=50,
                aggro_radius=99,
                move_speed=7,
                stop_distance=3,
                respawn_seconds=5,
                area=4,
                exp_reward=30,
                attack_interval=2,
                drop_groups=(
                    DropGroup(chance=2500, items=(0x01010100,)),
                ),
            ),
        )
        payload = json.loads(world_catalog_to_json(catalog))
        self.assertEqual(payload["version"], 1)
        self.assertEqual(parse_world_catalog(payload), catalog)

    def test_npc_char_info_template_is_preserved_in_packets_and_json(self):
        import base64

        raw = bytearray(p.SM_CHAR_INFO_SIZE)
        struct.pack_into("<I", raw, 156, 0x1234)  # ModelNameCode2
        struct.pack_into("<i", raw, 188, 321)  # Strength
        struct.pack_into("<i", raw, 204, 654)  # Health
        raw[400:404] = b"ABCD"
        definition = NpcDefinition(
            "Smith",
            "smith.ini",
            model_name2="smith2.ini",
            char_info=bytes(raw),
        )
        world = WorldState()
        npc = world.spawn(definition, (10, 20, 30), serial=9, state=5)
        packet = pack_npc_player_info(npc)
        char_info = packet[8 : 8 + p.SM_CHAR_INFO_SIZE]
        self.assertEqual(
            struct.unpack_from("<I", char_info, 156)[0], 0x1234
        )
        self.assertEqual(
            struct.unpack_from("<i", char_info, 188)[0], 321
        )
        self.assertEqual(
            struct.unpack_from("<i", char_info, 204)[0], 654
        )
        self.assertEqual(char_info[400:404], b"ABCD")
        self.assertEqual(
            char_info[0:32].split(b"\x00", 1)[0], b"Smith"
        )
        self.assertEqual(
            char_info[32:96].split(b"\x00", 1)[0], b"smith.ini"
        )
        self.assertEqual(
            char_info[96:156].split(b"\x00", 1)[0], b"smith2.ini"
        )
        self.assertEqual(
            struct.unpack_from("<I", char_info, 160)[0], 9
        )
        data = definition.to_dict()
        self.assertEqual(
            base64.b64decode(data["char_info_base64"]), bytes(raw)
        )
        self.assertEqual(NpcDefinition.from_dict(data), definition)
        invalid = dict(data)
        invalid["char_info_base64"] = "not base64!!!"
        with self.assertRaises(ValueError):
            NpcDefinition.from_dict(invalid)
        invalid["char_info_base64"] = base64.b64encode(b"short").decode()
        with self.assertRaises(ValueError):
            NpcDefinition.from_dict(invalid)
        with self.assertRaises(ValueError):
            NpcDefinition.from_dict(
                {"name": "X", "char_info_base64": 123}
            )

    def test_load_world_catalog_from_file(self):
        catalog = (NpcDefinition("Solo", "s.ini"),)
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "world.json"
            path.write_text(
                world_catalog_to_json(catalog), encoding="utf-8"
            )
            self.assertEqual(load_world_catalog(path), catalog)

    def test_world_catalog_rejects_invalid_entries(self):
        for payload in (
            {"npcs": [{}]},
            {"npcs": [{"name": "X", "spawn_offset": [1, 2]}]},
            {"npcs": [{"name": "X", "monster": "yes"}]},
            {"npcs": [{"name": "X", "level": True}]},
            {"npcs": "nope"},
        ):
            with self.assertRaises(ValueError):
                parse_world_catalog(payload)

    def test_world_state_uses_configured_catalog(self):
        solo = NpcDefinition("Solo", "s.ini")
        world = WorldState(catalog=(solo,))
        spawned = world.ensure_catalog((10, 20, 30))
        self.assertEqual([npc.definition.name for npc in spawned], ["Solo"])
        self.assertEqual(spawned[0].position, (10, 20, 30))
        other = NpcDefinition("Other", "o.ini")
        world = WorldState()
        spawned = world.ensure_catalog((0, 0, 0), (other,))
        self.assertEqual([npc.definition.name for npc in spawned], ["Other"])

    def test_fixed_position_ignores_player_position(self):
        fixed = NpcDefinition(
            "Smith",
            "s.ini",
            spawn_offset=(100, 200, 300),
            fixed_position=True,
        )
        world = WorldState(catalog=(fixed,))
        spawned = world.ensure_catalog((10, 20, 30))
        self.assertEqual(spawned[0].position, (100, 200, 300))
        self.assertEqual(world.ensure_catalog((99, 99, 99)), ())

    def test_default_catalog_includes_monsters(self):
        world = WorldState()
        spawned = world.ensure_catalog((0, 0, 0))
        monsters = [npc for npc in spawned if npc.definition.monster]
        self.assertEqual(len(monsters), 2)
        for monster in monsters:
            self.assertEqual(monster.life, monster.definition.life_max)
            self.assertEqual(monster.state, 1)

    def test_pack_npc_player_info_roundtrip(self):
        world = WorldState()
        npc = world.spawn(
            NpcDefinition("Guard", "char\\npc\\MN-001\\MN-001.ini", level=10, sound_code=7),
            (100, 200, 300),
            angle=(1, 2, 3),
        )
        packet = pack_npc_player_info(npc)
        self.assertEqual(len(packet), p.SM_TRNAS_PLAYERINFO_SIZE)
        self.assertEqual(struct.unpack_from("<i", packet, 0)[0], p.SM_TRNAS_PLAYERINFO_SIZE)
        self.assertEqual(struct.unpack_from("<i", packet, 4)[0], p.SM_TRANSCODE_PLAYERINFO)
        info = p.parse_player_info(packet)
        self.assertEqual(info.name, "Guard")
        self.assertEqual(info.model_name, "char\\npc\\MN-001\\MN-001.ini")
        self.assertEqual(info.object_serial, npc.serial)
        self.assertEqual((info.x, info.y, info.z), (100, 200, 300))
        self.assertEqual((info.ax, info.ay, info.az), (1, 2, 3))
        self.assertEqual(info.state, 0)
        self.assertEqual(struct.unpack_from("<i", packet, 8 + 184)[0], 10)

    def test_pack_play_data_and_group(self):
        world = WorldState()
        first = world.spawn(NpcDefinition("A", "a.ini"), (1, 2, 3))
        second = world.spawn(NpcDefinition("B", "b.ini"), (4, 5, 6))
        entry = pack_play_data(first)
        self.assertEqual(len(entry), p.SM_PLAYDATA_SIZE)
        self.assertEqual(struct.unpack_from("<ii", entry, 0), (40, p.SM_TRANSCODE_PLAYDATA1))
        self.assertEqual(struct.unpack_from("<I", entry, 8)[0], first.serial)
        self.assertEqual(struct.unpack_from("<iii", entry, 12), (1, 2, 3))
        group = pack_play_data_group((first, second))
        self.assertEqual(struct.unpack_from("<i", group, 0)[0], len(group))
        self.assertEqual(struct.unpack_from("<i", group, 4)[0], p.SM_TRANSCODE_PLAYDATAGROUP)
        self.assertEqual(struct.unpack_from("<i", group, 8)[0], 2)
        self.assertEqual(struct.unpack_from("<I", group, 12)[0], 0x80000000)
        self.assertEqual(
            struct.unpack_from("<I", group, p.SM_PLAYDATA_GROUP_HEADER_SIZE + 8)[0],
            first.serial,
        )
        self.assertEqual(
            struct.unpack_from("<I", group, p.SM_PLAYDATA_GROUP_HEADER_SIZE + 40 + 8)[0],
            second.serial,
        )
        self.assertEqual(pack_play_data_group(()), struct.pack("<iiiI", 40, p.SM_TRANSCODE_PLAYDATAGROUP, 0, 0x80000000) + b"\x00" * 24)
        many = tuple(
            world.spawn(NpcDefinition(f"M{i}", "m.ini"), (i, 0, 0))
            for i in range(17)
        )
        groups = pack_play_data_groups(many)
        self.assertEqual(len(groups), 3)
        counts = []
        serials = []
        for group in groups:
            self.assertEqual(
                struct.unpack_from("<i", group, 4)[0],
                p.SM_TRANSCODE_PLAYDATAGROUP,
            )
            count = struct.unpack_from("<i", group, 8)[0]
            counts.append(count)
            self.assertEqual(
                struct.unpack_from("<i", group, 0)[0], len(group)
            )
            for slot in range(count):
                offset = (
                    p.SM_PLAYDATA_GROUP_HEADER_SIZE
                    + slot * p.SM_PLAYDATA_SIZE
                    + 8
                )
                serials.append(struct.unpack_from("<I", group, offset)[0])
        self.assertEqual(counts, [8, 8, 1])
        self.assertEqual(serials, [npc.serial for npc in many])
        self.assertEqual(pack_play_data_groups(()), ())
        with self.assertRaises(ValueError):
            pack_play_data_groups(many, limit=0)
        raw_entries = [
            (npc.serial, npc.position, npc.angle) for npc in many
        ]
        entry_groups = pack_play_data_entry_groups(raw_entries, limit=4)
        self.assertEqual(len(entry_groups), 5)
        self.assertEqual(pack_play_data_entry_groups(()), ())
        with self.assertRaises(ValueError):
            pack_play_data_entry_groups(raw_entries, limit=0)
        raw = pack_play_data_raw(9, (1, 2, 3), (4, 5, 6), frame=7, auto_char_code=8)
        self.assertEqual(len(raw), p.SM_PLAYDATA_SIZE)
        self.assertEqual(struct.unpack_from("<I", raw, 8)[0], 9)
        self.assertEqual(struct.unpack_from("<iii4h", raw, 12), (1, 2, 3, 4, 5, 6, 0))
        self.assertEqual(struct.unpack_from("<II", raw, 32), (7, 8))
        entries = pack_play_data_entries(((9, (1, 2, 3), (0, 0, 0)), (10, (4, 5, 6), (0, 0, 1))))
        self.assertEqual(struct.unpack_from("<i", entries, 8)[0], 2)
        info = pack_player_info(bytes(p.SM_CHAR_INFO_SIZE), 55, (7, 8, 9), (1, 2, 3), 4)
        parsed_info = p.parse_player_info(info)
        self.assertEqual(parsed_info.outer_object_serial, 55)
        self.assertEqual((parsed_info.x, parsed_info.y, parsed_info.z), (7, 8, 9))
        self.assertEqual(parsed_info.state, 4)
        with self.assertRaises(ValueError):
            pack_player_info(b"short", 1, (0, 0, 0))


class InventoryStateTests(unittest.TestCase):
    def test_item_categories_and_equipment(self):
        self.assertEqual(item_family(0x01050003), 0x01050000)
        self.assertEqual(item_category(0x01050003), "weapon")
        self.assertEqual(item_category(0x02010001), "armor")
        self.assertEqual(item_category(0x03010001), "accessory")
        self.assertEqual(item_category(0x04010001), "potion")
        self.assertEqual(item_category(0x04020001), "potion")
        self.assertEqual(item_category(0x04030001), "potion")
        self.assertEqual(item_category(0x05010001), "money")
        self.assertEqual(item_category(0x07010001), "quest")
        self.assertEqual(item_category(0x08020001), "event")
        self.assertEqual(item_category(0x09010001), "craft")
        self.assertEqual(item_category(0x0A010001), "recipe")
        self.assertEqual(item_category(0x0B010001), "unknown")
        self.assertTrue(is_equipment(0x01050003))
        self.assertTrue(is_equipment(0x02010001))
        self.assertTrue(is_equipment(0x03010001))
        self.assertFalse(is_equipment(0x04010001))

    def test_apply_replaces_removes_and_reports_duplicates(self):
        inventory = InventoryState()
        first = inventory.apply_using_items(
            (
                p.UsingItem(0x01050003, (2, 10, 0, 0, 0, 0, 0, 0)),
                p.UsingItem(0x02010001, (4, 10, 0, 0, 0, 0, 0, 0)),
                p.UsingItem(0x01050004, (2, 10, 0, 0, 0, 0, 0, 0)),
            ),
            "equipped",
        )
        self.assertEqual((len(first.added), len(first.removed)), (2, 0))
        self.assertEqual(first.duplicates, (2,))
        self.assertEqual(first.revision, 1)
        self.assertEqual(inventory.count("equipped"), 2)
        self.assertEqual(inventory.summary("equipped"), {"armor": 1, "weapon": 1})
        second = inventory.apply_using_items(
            (
                p.UsingItem(0x01050009, (2, 20, 0, 0, 0, 0, 0, 0)),
                p.UsingItem(0x04010001, (5, 1, 0, 0, 0, 0, 0, 0)),
            ),
            "equipped",
        )
        self.assertEqual([item.position for item in second.added], [2, 5])
        self.assertEqual([item.position for item in second.removed], [4])
        self.assertEqual(inventory.count("equipped"), 2)
        self.assertEqual(inventory.summary(), {"potion": 1, "weapon": 1})
        inventory.apply_using_items(
            (p.UsingItem(0x02010001, (0x102, 10, 0, 0, 0, 0, 0, 0)),),
            "temp",
        )
        self.assertEqual(inventory.count(), 3)
        self.assertEqual(inventory.temp()[0].slot, 2)
        self.assertEqual(inventory.equipped()[0].source, "equipped")
        consumed = inventory.consume(0x01050009)
        self.assertIsNotNone(consumed)
        assert consumed is not None
        self.assertEqual(consumed.position, 2)
        self.assertEqual(inventory.count(), 2)
        self.assertIsNone(inventory.consume(0x0B010001))
        inventory.reset()
        self.assertEqual(inventory.count(), 0)
        self.assertEqual(inventory.revision, 0)

    def test_slots_stats_and_two_hand_mirror(self):
        self.assertEqual(slot_name(1), "right_hand")
        self.assertEqual(slot_name(0x102), "left_hand")
        self.assertEqual(slot_name(16), "premium_ring_2")
        self.assertEqual(slot_name(99), "slot_99")
        inventory = InventoryState()
        inventory.apply_using_items(
            (
                p.UsingItem(0x01050003, (1, 10, 0, 0, 0, 0, 0, 0)),
                p.UsingItem(0x02010001, (2, 0, 20, 5, 3, 7, 0, 0)),
                p.UsingItem(0x02010002, (3, 0, 30, 1, 1, 1, 0, 0)),
            ),
            "equipped",
        )
        self.assertEqual(
            inventory.slot_layout(),
            {
                "armor": (0x02010002,),
                "left_hand": (0x02010001,),
                "right_hand": (0x01050003,),
            },
        )
        self.assertEqual(
            inventory.stats(),
            {
                "damage": 10,
                "defence": 50,
                "block": 6,
                "absorb": 4,
                "attack_rating": 8,
            },
        )
        inventory.reset()
        inventory.apply_using_items(
            (
                p.UsingItem(0x01050009, (1, 15, 2, 0, 0, 0, 0, 0)),
                p.UsingItem(0x01050009, (2, 15, 2, 0, 0, 0, 0, 0)),
            ),
            "equipped",
        )
        self.assertEqual(inventory.count("equipped"), 2)
        self.assertEqual(len(inventory.effective_equipped()), 1)
        self.assertEqual(inventory.stats()["damage"], 15)
        self.assertEqual(inventory.stats()["defence"], 2)

    def test_stats_from_sums_item_performance(self):
        items = (
            InventoryItem(
                0x01010100, 1, (1, 2, 3, 4, 5, 6, 0, 0), "equipped"
            ),
            InventoryItem(
                0x02010001, 3, (3, 1, 0, 0, 0, 0, 0, 0), "equipped"
            ),
        )
        self.assertEqual(
            stats_from(items),
            {
                "damage": 3,
                "defence": 3,
                "block": 4,
                "absorb": 5,
                "attack_rating": 6,
            },
        )

    def test_inventory_issues_for_unknown_and_potion_slots(self):
        inventory = InventoryState()
        update = inventory.apply_using_items(
            (
                p.UsingItem(0x01050003, (13, 1, 0, 0, 0, 0, 0, 0)),
                p.UsingItem(0x04010001, (11, 1, 0, 0, 0, 0, 0, 0)),
                p.UsingItem(0x02010001, (99, 1, 0, 0, 0, 0, 0, 0)),
            ),
            "equipped",
        )
        self.assertEqual(
            update.issues,
            (
                "equipment_in_potion_slot:13:0x01050003",
                "unknown_slot:99:0x02010001",
            ),
        )


class SessionWorldInventoryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.protocol = GameProtocol(ServerConfig(), GameStorage(self.root))
        self.protocol.state.authenticated = True

    def tearDown(self):
        self._tmp.cleanup()

    def test_player_info_spawns_npcs_and_getplayerinfo_responds(self):
        replies = self.protocol.handle_packet(make_player_info_packet())
        self.assertEqual(len(replies), 2)
        self.assertEqual(struct.unpack_from("<i", replies[0], 4)[0], p.SM_TRANSCODE_CONNECTED)
        group = replies[1]
        self.assertEqual(struct.unpack_from("<i", group, 4)[0], p.SM_TRANSCODE_PLAYDATAGROUP)
        self.assertEqual(struct.unpack_from("<i", group, 8)[0], 5)
        npcs = self.protocol.state.world.snapshot()
        self.assertEqual(len(npcs), 5)
        serial = npcs[0].serial
        request = p.pack_command(p.SM_TRANSCODE_GETPLAYERINFO, wparam=serial)
        response = self.protocol.handle_packet(request)
        self.assertEqual(len(response), 2)
        self.assertEqual(struct.unpack_from("<i", response[0], 4)[0], p.SM_TRANSCODE_PLAYERINFO)
        info = p.parse_player_info(response[0])
        self.assertEqual(info.name, npcs[0].definition.name)
        self.assertEqual(info.object_serial, serial)
        self.assertEqual(struct.unpack_from("<i", response[1], 4)[0], p.SM_TRANSCODE_WHISPERMESSAGE)
        self.assertEqual(struct.unpack_from("<I", response[1], 12)[0], serial)
        self.assertEqual(response[1][16:].split(b"\x00", 1)[0], b"Hello, traveler.")
        self.assertEqual(len(self.protocol.handle_packet(request)), 1)
        self.assertEqual(self.protocol.handle_packet(p.pack_command(p.SM_TRANSCODE_GETPLAYERINFO, wparam=1)), [])

    def test_inventory_positions_update_domain_state(self):
        packet = using_items_packet(
            p.SM_TRANSCODE_INVEN_POSITION,
            (
                (0x01050003, (2, 10, 0, 0, 0, 0, 0, 0)),
                (0x02010001, (4, 10, 0, 0, 0, 0, 0, 0)),
            ),
        )
        self.assertEqual(self.protocol.handle_packet(packet), [])
        self.assertEqual(self.protocol.state.inventory.count("equipped"), 2)
        packet2 = using_items_packet(
            p.SM_TRANSCODE_INVEN_POSITION2,
            ((0x04010001, (0x105, 1, 0, 0, 0, 0, 0, 0)),),
        )
        self.assertEqual(self.protocol.handle_packet(packet2), [])
        self.assertEqual(self.protocol.state.inventory.count("temp"), 1)
        self.assertEqual(
            self.protocol.state.inventory.summary(),
            {"armor": 1, "potion": 1, "weapon": 1},
        )
        use = p.pack_command(
            p.SM_TRANSCODE_USEITEM_CODE,
            lparam=11,
            wparam=0x01050003,
            sparam=22,
            eparam=1,
        )
        self.assertEqual(self.protocol.handle_packet(use), [])
        used_item = self.protocol.state.used_item
        self.assertIsNotNone(used_item)
        assert used_item is not None
        self.assertEqual(used_item.wparam, 0x01050003)
        self.assertEqual(self.protocol.state.consumed_item_code, 0x01050003)
        self.assertEqual(self.protocol.state.inventory.count("equipped"), 1)
        self.assertEqual(
            self.protocol.state.inventory.summary(),
            {"armor": 1, "potion": 1},
        )

    def test_getplayerinfo_does_not_greet_monsters(self):
        self.protocol.state.world.spawn(
            NpcDefinition("Hound", "h.ini", monster=True),
            (0, 0, 0),
            serial=123,
        )
        response = self.protocol.handle_packet(
            p.pack_command(p.SM_TRANSCODE_GETPLAYERINFO, wparam=123)
        )
        self.assertEqual(len(response), 1)

    def test_reset_clears_world_and_inventory(self):
        state = SessionState()
        state.world.spawn(NpcDefinition("A", "a.ini"), (0, 0, 0))
        state.inventory.apply_using_items(
            (p.UsingItem(0x01050003, (2, 0, 0, 0, 0, 0, 0, 0)),), "equipped"
        )
        state.reset()
        self.assertEqual(state.world.snapshot(), ())
        self.assertEqual(state.inventory.count(), 0)


if __name__ == "__main__":
    unittest.main()
