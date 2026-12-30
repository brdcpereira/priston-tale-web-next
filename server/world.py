from __future__ import annotations

import base64
import binascii
import json
import math
import random
import struct
import time
from dataclasses import dataclass, replace
from functools import lru_cache
from math import isqrt
from pathlib import Path
from typing import Sequence

from .drops import DropEntry, DropGroup, parse_drop_entries, parse_drop_groups
from .protocol import (
    SM_CHAR_INFO_SIZE,
    SM_PLAYDATA_GROUP_HEADER_SIZE,
    SM_PLAYDATA_SIZE,
    SM_TRANSCODE_PLAYDATA1,
    SM_TRANSCODE_PLAYDATAGROUP,
    SM_TRANSCODE_PLAYERINFO,
    SM_TRANSCODE_TRANSPLAYDATA,
    SM_TRNAS_PLAYERINFO_SIZE,
    encode_cstr,
    pack_whisper_message,
)

SM_TRANS_COMMAND_SIZE = 24
SERIAL_BASE_NPC = 0x70000000
MOTION_STATE_DEAD = 0x120
MOTION_STATE_DAMAGE = 0x110
MOTION_STATE_ATTACK = 0x100
MOTION_STATE_SKILL = 0x150
DAWN_RESPAWN_HOUR = 6
CHAR_STATE_ENEMY = 1  # smCHAR_STATE_ENEMY (smPacket.h)

GAME_DATA_ROOT = Path(__file__).resolve().parents[1] / "[project]" / "game"
# smMODELINFO (smType.h): MotionInfo[512] follows the names and model groups;
# each smMOTIONINFO is 172 bytes and starts with its State.
MODEL_MOTION_OFFSET = 396
MODEL_MOTION_SIZE = 172
MODEL_MOTION_MAX = 512
MODEL_MOTION_EVENT_OFFSET = 20  # first EventFrame: when the swing lands
CLIENT_TICKS_PER_SECOND = 80 * 70  # a remote character advances 80 a tick


def next_dawn(now: int, dawn_hour: int = DAWN_RESPAWN_HOUR) -> int:
    """Timestamp local do próximo amanhecer (``dawn_hour``:00)."""
    if not 0 <= dawn_hour <= 23:
        raise ValueError("dawn_hour must be 0..23")
    now = int(now)
    tm = time.localtime(now)
    dawn = int(
        time.mktime(
            (
                tm.tm_year,
                tm.tm_mon,
                tm.tm_mday,
                dawn_hour,
                0,
                0,
                0,
                0,
                -1,
            )
        )
    )
    if dawn <= now:
        dawn = int(
            time.mktime(
                (
                    tm.tm_year,
                    tm.tm_mon,
                    tm.tm_mday + 1,
                    dawn_hour,
                    0,
                    0,
                    0,
                    0,
                    -1,
                )
            )
        )
    return dawn

CHAR_INFO_OBJECT_SERIAL_OFFSET = 160
CHAR_INFO_CLASS_CLAN_OFFSET = 164
CHAR_INFO_STATE_OFFSET = 168
CHAR_INFO_SOUND_OFFSET = 176
CHAR_INFO_JOB_OFFSET = 180
CHAR_INFO_LEVEL_OFFSET = 184
CHAR_INFO_STRENGTH_OFFSET = 188
CHAR_INFO_SPIRIT_OFFSET = 192
CHAR_INFO_TALENT_OFFSET = 196
CHAR_INFO_DEXTERITY_OFFSET = 200
CHAR_INFO_HEALTH_OFFSET = 204
CHAR_INFO_WEIGHT_OFFSET = 256
CHAR_INFO_LIFE_OFFSET = 292
CHAR_INFO_MANA_OFFSET = 296
CHAR_INFO_STAMINA_OFFSET = 300
CHAR_INFO_MONEY_OFFSET = 324
CHAR_INFO_STATE_POINT_OFFSET = 336


@dataclass(frozen=True)
class NpcDefinition:
    name: str
    model_name: str
    model_name2: str = ""
    level: int = 1
    sound_code: int = 0
    stun_percent: int = 100
    absorption: int = 0
    attack_power_min: int = 0
    resist_fire: int = 0
    resist_ice: int = 0
    resist_lightning: int = 0
    job_code: int = 0
    event_code: int = 0
    spawn_offset: tuple[int, int, int] = (0, 0, 0)
    angle: tuple[int, int, int] = (0, 0, 0)
    shop_items: tuple[int, ...] = ()
    shop_kinds: tuple[int, ...] = ()  # client tab of each shop item (1, 2 or 3)
    warehouse: bool = False
    skill_menu: int = -1  # smTRANSCODE_SKILL_MENU mode, -1 = not a skill master
    clan_menu: bool = False
    messages: tuple[str, ...] = ()
    monster: bool = False
    life_max: int = 100
    attack_power: int = 0
    defence: int = 0
    respawn_seconds: int = 0
    aggro_radius: int = 0
    move_speed: int = 0
    stop_distance: int = 0
    drops: tuple[DropEntry, ...] = ()
    drop_groups: tuple[DropGroup, ...] = ()
    area: int = 0
    exp_reward: int = 0
    attack_interval: int = 0
    fixed_position: bool = False
    global_scope: bool = True
    char_info: bytes = b""

    def to_dict(self) -> dict[str, object]:
        payload = {
            "name": self.name,
            "model_name": self.model_name,
            "model_name2": self.model_name2,
            "level": self.level,
            "sound_code": self.sound_code,
            "stun_percent": self.stun_percent,
            "absorption": self.absorption,
            "attack_power_min": self.attack_power_min,
            "resist_fire": self.resist_fire,
            "resist_ice": self.resist_ice,
            "resist_lightning": self.resist_lightning,
            "job_code": self.job_code,
            "event_code": self.event_code,
            "spawn_offset": list(self.spawn_offset),
            "angle": list(self.angle),
            "shop_items": list(self.shop_items),
            "shop_kinds": list(self.shop_kinds),
            "warehouse": self.warehouse,
            "skill_menu": self.skill_menu,
            "clan_menu": self.clan_menu,
            "messages": list(self.messages),
            "monster": self.monster,
            "life_max": self.life_max,
            "attack_power": self.attack_power,
            "defence": self.defence,
            "respawn_seconds": self.respawn_seconds,
            "aggro_radius": self.aggro_radius,
            "move_speed": self.move_speed,
            "stop_distance": self.stop_distance,
            "drops": [entry.to_dict() for entry in self.drops],
            "drop_groups": [
                group.to_dict() for group in self.drop_groups
            ],
            "area": self.area,
            "exp_reward": self.exp_reward,
            "attack_interval": self.attack_interval,
            "fixed_position": self.fixed_position,
            "global_scope": self.global_scope,
        }
        if self.char_info:
            payload["char_info_base64"] = base64.b64encode(
                self.char_info
            ).decode("ascii")
        return payload

    @classmethod
    def from_dict(cls, data: object) -> NpcDefinition:
        if not isinstance(data, dict):
            raise ValueError("npc entry must be an object")
        name = data.get("name")
        if not isinstance(name, str) or not name.strip():
            raise ValueError("npc entry requires a name")
        model_name = data.get("model_name", "")
        model_name2 = data.get("model_name2", "")
        if not isinstance(model_name, str):
            raise ValueError(f"npc {name}: model_name must be a string")
        if not isinstance(model_name2, str):
            raise ValueError(f"npc {name}: model_name2 must be a string")

        def number(key: str, default: int) -> int:
            value = data.get(key, default)
            if isinstance(value, bool) or not isinstance(value, int):
                raise ValueError(f"npc {name}: {key} must be an integer")
            return value

        def flag(key: str, default: bool) -> bool:
            value = data.get(key, default)
            if not isinstance(value, bool):
                raise ValueError(f"npc {name}: {key} must be a boolean")
            return value

        offset = data.get("spawn_offset", [0, 0, 0])
        if (
            not isinstance(offset, (list, tuple))
            or len(offset) != 3
            or any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in offset
            )
        ):
            raise ValueError(
                f"npc {name}: spawn_offset must be three integers"
            )
        angle = data.get("angle", [0, 0, 0])
        if (
            not isinstance(angle, (list, tuple))
            or len(angle) != 3
            or any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in angle
            )
        ):
            raise ValueError(
                f"npc {name}: angle must be three integers"
            )
        shop_items = data.get("shop_items", [])
        if not isinstance(shop_items, (list, tuple)) or any(
            isinstance(value, bool) or not isinstance(value, int)
            for value in shop_items
        ):
            raise ValueError(
                f"npc {name}: shop_items must be a list of integers"
            )
        shop_kinds = data.get("shop_kinds", [])
        if (
            not isinstance(shop_kinds, (list, tuple))
            or any(type(value) is not int for value in shop_kinds)
            or not set(shop_kinds) <= {1, 2, 3}
            or len(shop_kinds) not in (0, len(shop_items))
        ):
            raise ValueError(
                f"npc {name}: shop_kinds must give 1, 2 or 3 per shop item"
            )
        messages = data.get("messages", [])
        if not isinstance(messages, (list, tuple)) or any(
            not isinstance(value, str) for value in messages
        ):
            raise ValueError(
                f"npc {name}: messages must be a list of strings"
            )
        encoded_char_info = data.get("char_info_base64", "")
        if not isinstance(encoded_char_info, str):
            raise ValueError(
                f"npc {name}: char_info_base64 must be a string"
            )
        if encoded_char_info:
            try:
                char_info = base64.b64decode(
                    encoded_char_info, validate=True
                )
            except (ValueError, binascii.Error) as exc:
                raise ValueError(
                    f"npc {name}: invalid char_info_base64"
                ) from exc
            if len(char_info) != SM_CHAR_INFO_SIZE:
                raise ValueError(
                    f"npc {name}: char_info_base64 must decode to "
                    f"{SM_CHAR_INFO_SIZE} bytes"
                )
        else:
            char_info = b""
        return cls(
            name=name,
            model_name=model_name,
            model_name2=model_name2,
            level=number("level", 1),
            sound_code=number("sound_code", 0),
            stun_percent=number("stun_percent", 100),
            absorption=number("absorption", 0),
            attack_power_min=number("attack_power_min", 0),
            resist_fire=number("resist_fire", 0),
            resist_ice=number("resist_ice", 0),
            resist_lightning=number("resist_lightning", 0),
            job_code=number("job_code", 0),
            event_code=number("event_code", 0),
            spawn_offset=(offset[0], offset[1], offset[2]),
            angle=(angle[0], angle[1], angle[2]),
            shop_items=tuple(shop_items),
            shop_kinds=tuple(shop_kinds),
            warehouse=flag("warehouse", False),
            skill_menu=number("skill_menu", -1),
            clan_menu=flag("clan_menu", False),
            messages=tuple(messages),
            monster=flag("monster", False),
            life_max=number("life_max", 100),
            attack_power=number("attack_power", 0),
            defence=number("defence", 0),
            respawn_seconds=number("respawn_seconds", 0),
            aggro_radius=number("aggro_radius", 0),
            move_speed=number("move_speed", 0),
            stop_distance=number("stop_distance", 0),
            drops=parse_drop_entries(data.get("drops")),
            drop_groups=parse_drop_groups(data.get("drop_groups")),
            area=number("area", 0),
            exp_reward=number("exp_reward", 0),
            attack_interval=number("attack_interval", 0),
            fixed_position=flag("fixed_position", False),
            global_scope=flag("global_scope", True),
            char_info=char_info,
        )


@dataclass(frozen=True)
class WorldNpc:
    serial: int
    definition: NpcDefinition
    position: tuple[int, int, int]
    angle: tuple[int, int, int] = (0, 0, 0)
    area: int = 0
    state: int = 0
    life: int = 100
    home: tuple[int, int, int] | None = None
    global_scope: bool = False


@dataclass(frozen=True)
class MonsterDamage:
    serial: int
    definition: NpcDefinition
    damage: int
    life: int
    killed: bool
    position: tuple[int, int, int] = (0, 0, 0)
    angle: tuple[int, int, int] = (0, 0, 0)


@dataclass(frozen=True)
class MonsterAttack:
    serial: int
    definition: NpcDefinition
    target_serial: int
    damage: int
    position: tuple[int, int, int] = (0, 0, 0)
    angle: tuple[int, int, int] = (0, 0, 0)
    life: int = 0


@dataclass(frozen=True)
class PendingRespawn:
    serial: int
    definition: NpcDefinition
    position: tuple[int, int, int]
    angle: tuple[int, int, int]
    area: int
    state: int
    respawn_at: int
    global_scope: bool = False


DEFAULT_NPC_CATALOG = (
    NpcDefinition(
        "Guard",
        "char\\npc\\MN-001\\MN-001.ini",
        "char\\npc\\MN-001\\MN-001f.ini",
        level=10,
        spawn_offset=(2048, 0, 1024),
        shop_items=(0x04020100, 0x04010100),
        warehouse=True,
    ),
    NpcDefinition(
        "Buma",
        "char\\monster\\Buma\\buma.ini",
        level=5,
        spawn_offset=(-2048, 0, 1024),
        shop_items=(0x04030100,),
    ),
    NpcDefinition(
        "Derik",
        "char\\npc\\Derik\\Derik.ini",
        "char\\npc\\Derik\\Derikf.ini",
        level=10,
        spawn_offset=(0, 0, -2048),
        shop_items=(0x01010100,),
    ),
)


DEFAULT_MONSTER_CATALOG = (
    NpcDefinition(
        "Wild Buma",
        "char\\monster\\Buma\\buma.ini",
        level=5,
        spawn_offset=(4096, 0, -4096),
        monster=True,
        life_max=120,
        attack_power=10,
        respawn_seconds=10,
        aggro_radius=4096,
        move_speed=512,
        stop_distance=256,
        drops=(DropEntry(0x04020100, chance=50),),
        exp_reward=30,
    ),
    NpcDefinition(
        "Elder Buma",
        "char\\monster\\Buma\\buma.ini",
        level=9,
        spawn_offset=(-4096, 0, -4096),
        monster=True,
        life_max=220,
        attack_power=18,
        defence=3,
        respawn_seconds=10,
        aggro_radius=6144,
        move_speed=256,
        stop_distance=256,
        drops=(DropEntry(0x01010100, chance=25),),
        exp_reward=80,
    ),
)

DEFAULT_WORLD_CATALOG = DEFAULT_NPC_CATALOG + DEFAULT_MONSTER_CATALOG


def parse_world_catalog(data: object) -> tuple[NpcDefinition, ...]:
    entries = data.get("npcs") if isinstance(data, dict) else data
    if not isinstance(entries, list):
        raise ValueError("world catalog must be a list of npcs")
    return tuple(NpcDefinition.from_dict(entry) for entry in entries)


def world_catalog_to_json(
    catalog: Sequence[NpcDefinition], *, indent: int = 2
) -> str:
    payload = {
        "version": 1,
        "npcs": [definition.to_dict() for definition in catalog],
    }
    return json.dumps(payload, indent=indent, ensure_ascii=False) + "\n"


def load_world_catalog(path: str | Path) -> tuple[NpcDefinition, ...]:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return parse_world_catalog(data)


@dataclass(frozen=True)
class WorldSpawner:
    """Spawner contínuo de monstros a partir de um campo (.spm)."""

    monsters: tuple[tuple[NpcDefinition, int], ...] = ()
    limit_max: int = 0
    interval_min: int = 1
    interval_max: int = 1
    batch: int = 1
    radius_min: int = 256
    radius_max: int = 4096

    def __post_init__(self) -> None:
        if self.interval_min < 0 or self.interval_max < self.interval_min:
            raise ValueError("invalid spawn interval")
        if self.batch < 1:
            raise ValueError("spawn batch must be positive")
        if self.radius_min < 0 or self.radius_max < self.radius_min:
            raise ValueError("invalid spawn radius")
        if any(weight < 0 for _definition, weight in self.monsters):
            raise ValueError("spawn weight must not be negative")

    def total_weight(self) -> int:
        return sum(
            max(0, weight) for _definition, weight in self.monsters
        )

    def choose(self, rng: random.Random) -> NpcDefinition | None:
        entries = [
            (definition, max(0, weight))
            for definition, weight in self.monsters
        ]
        if not entries:
            return None
        total = sum(weight for _definition, weight in entries)
        if total <= 0:
            return entries[rng.randrange(len(entries))][0]
        roll = rng.randrange(total)
        for definition, weight in entries:
            if roll < weight:
                return definition
            roll -= weight
        return entries[-1][0]


class WorldState:
    def __init__(
        self,
        serial_base: int = SERIAL_BASE_NPC,
        catalog: Sequence[NpcDefinition] | None = None,
        *,
        dawn_hour: int = DAWN_RESPAWN_HOUR,
    ) -> None:
        if not 0 <= dawn_hour <= 23:
            raise ValueError("dawn_hour must be 0..23")
        self.dawn_hour = int(dawn_hour)
        self._serial_base = serial_base
        self.catalog = tuple(
            DEFAULT_WORLD_CATALOG if catalog is None else catalog
        )
        self._next_serial = serial_base
        self._npcs: dict[int, WorldNpc] = {}
        self._pending_respawns: dict[int, PendingRespawn] = {}
        self._last_tick: dict[int, int] = {}
        self._last_monster_attack: dict[tuple[int, int], int] = {}
        self._staggers: dict[int, int] = {}
        self._spawned_keys: set[tuple[int, int | None]] = set()
        self.spawner: WorldSpawner | None = None
        self._next_spawn = 0
        self._spawn_rng = random.Random()

    def _allocate_serial(self) -> int:
        while self._next_serial in self._npcs or self._next_serial == 0:
            self._next_serial = (self._next_serial + 1) & 0xFFFFFFFF
        serial = self._next_serial
        self._next_serial = (self._next_serial + 1) & 0xFFFFFFFF
        return serial

    def spawn(
        self,
        definition: NpcDefinition,
        position: tuple[int, int, int],
        *,
        serial: int | None = None,
        angle: tuple[int, int, int] = (0, 0, 0),
        area: int = 0,
        state: int = 0,
        global_scope: bool = False,
    ) -> WorldNpc:
        if serial is None:
            serial = self._allocate_serial()
        serial &= 0xFFFFFFFF
        if serial == 0:
            raise ValueError("NPC serial must not be zero")
        if serial in self._npcs:
            raise ValueError(f"NPC serial already exists: {serial}")
        if definition.monster and state == 0:
            state = 1
        npc = WorldNpc(
            serial,
            definition,
            position,
            angle,
            area,
            state,
            life=definition.life_max,
            home=position,
            global_scope=global_scope,
        )
        self._npcs[serial] = npc
        return npc

    def damage_monster(
        self, serial: int, amount: int, now: int = 0
    ) -> MonsterDamage | None:
        serial &= 0xFFFFFFFF
        npc = self._npcs.get(serial)
        if npc is None or not npc.definition.monster:
            return None
        damage = max(0, min(int(amount), npc.life))
        life = npc.life - damage
        if life <= 0:
            del self._npcs[serial]
            self._last_tick.pop(serial, None)
            delay = npc.definition.respawn_seconds
            respawn_at = (
                int(now) + delay
                if delay > 0
                else next_dawn(int(now), self.dawn_hour)
            )
            self._pending_respawns[serial] = PendingRespawn(
                serial,
                npc.definition,
                npc.position,
                npc.angle,
                npc.area,
                npc.state,
                respawn_at,
                npc.global_scope,
            )
            return MonsterDamage(
                serial,
                npc.definition,
                damage,
                0,
                True,
                npc.position,
                npc.angle,
            )
        updated = replace(npc, life=life)
        self._npcs[serial] = updated
        return MonsterDamage(
            serial,
            npc.definition,
            damage,
            life,
            False,
            npc.position,
            npc.angle,
        )

    def respawn_due(self, now: int) -> tuple[WorldNpc, ...]:
        due = sorted(
            (
                pending
                for pending in self._pending_respawns.values()
                if pending.respawn_at <= int(now)
            ),
            key=lambda pending: pending.serial,
        )
        respawned = []
        for pending in due:
            del self._pending_respawns[pending.serial]
            serial = (
                pending.serial
                if pending.serial not in self._npcs
                else self._allocate_serial()
            )
            respawned.append(
                self.spawn(
                    pending.definition,
                    pending.position,
                    serial=serial,
                    angle=pending.angle,
                    area=pending.area,
                    state=pending.state,
                    global_scope=pending.global_scope,
                )
            )
        return tuple(respawned)

    @staticmethod
    def _nearest_player_entry(
        position: tuple[int, int, int],
        players: Sequence[tuple[int, tuple[int, int, int]]],
        radius: int,
    ) -> tuple[int, tuple[int, int, int]] | None:
        limit = max(0, radius) ** 2
        best = None
        best_distance = limit + 1
        for serial, other in players:
            dx = other[0] - position[0]
            dy = other[1] - position[1]
            dz = other[2] - position[2]
            distance = dx * dx + dy * dy + dz * dz
            if distance <= limit and distance < best_distance:
                best_distance = distance
                best = (serial, other)
        return best

    @staticmethod
    def _nearest_player(
        position: tuple[int, int, int],
        players: Sequence[tuple[int, tuple[int, int, int]]],
        radius: int,
    ) -> tuple[int, int, int] | None:
        entry = WorldState._nearest_player_entry(
            position, players, radius
        )
        return entry[1] if entry is not None else None

    def monster_attacks(
        self,
        now: int,
        players: Sequence[tuple[int, tuple[int, int, int]]],
    ) -> tuple[MonsterAttack, ...]:
        now = int(now)
        attacks = []
        for serial, npc in list(self._npcs.items()):
            definition = npc.definition
            if (
                not definition.monster
                or definition.attack_power <= 0
                or definition.attack_interval <= 0
            ):
                continue
            target = self._nearest_player_entry(
                npc.position,
                players,
                # tick_monsters truncates each step, so a chasing monster can
                # rest a few position units past stop_distance: allow one unit.
                max(256, definition.stop_distance) + 256,
            )
            if target is None:
                continue
            target_serial, target_position = target
            key = (serial, target_serial)
            last = self._last_monster_attack.get(key)
            if (
                last is not None
                and now - last < definition.attack_interval
            ):
                continue
            self._last_monster_attack[key] = now
            npc = replace(npc, angle=facing(npc.position, target_position))
            self._npcs[serial] = npc
            attacks.append(
                MonsterAttack(
                    serial,
                    definition,
                    target_serial,
                    definition.attack_power,
                    npc.position,
                    npc.angle,
                    npc.life,
                )
            )
        return tuple(attacks)

    def tick_monsters(
        self,
        now: int,
        players: Sequence[tuple[int, tuple[int, int, int]]],
    ) -> tuple[WorldNpc, ...]:
        now = int(now)
        moved = []
        for serial, npc in list(self._npcs.items()):
            definition = npc.definition
            if (
                not definition.monster
                or definition.aggro_radius <= 0
                or definition.move_speed <= 0
            ):
                continue
            previous = self._last_tick.get(serial)
            self._last_tick[serial] = now
            if previous is None:
                continue
            elapsed = min(max(now - previous, 0), 5)
            if elapsed <= 0:
                continue
            home = npc.home or npc.position
            leash = max(
                definition.aggro_radius, definition.stop_distance
            ) * 2
            dx_home = npc.position[0] - home[0]
            dy_home = npc.position[1] - home[1]
            dz_home = npc.position[2] - home[2]
            within_leash = (
                dx_home * dx_home + dy_home * dy_home + dz_home * dz_home
                <= leash * leash
            )
            target = (
                self._nearest_player(
                    npc.position, players, definition.aggro_radius
                )
                if within_leash
                else None
            )
            stop = max(0, definition.stop_distance)
            if target is None:
                target = home
                stop = 0
            dx = target[0] - npc.position[0]
            dy = target[1] - npc.position[1]
            dz = target[2] - npc.position[2]
            distance = isqrt(dx * dx + dy * dy + dz * dz)
            if distance <= stop:
                continue
            step = min(definition.move_speed * elapsed, distance - stop)
            updated = replace(
                npc,
                angle=facing(npc.position, target),
                position=(
                    npc.position[0] + dx * step // distance,
                    npc.position[1] + dy * step // distance,
                    npc.position[2] + dz * step // distance,
                ),
            )
            self._npcs[serial] = updated
            moved.append(updated)
        return tuple(moved)

    def get(self, serial: int) -> WorldNpc | None:
        return self._npcs.get(serial & 0xFFFFFFFF)

    def stagger(self, serial: int) -> None:
        """A hit reaction cuts the monster's swing short."""
        self._staggers[serial] = self._staggers.get(serial, 0) + 1

    def staggers(self, serial: int) -> int:
        return self._staggers.get(serial, 0)

    def _forget_attack_history(self, serial: int) -> None:
        for key in [
            key
            for key in self._last_monster_attack
            if key[0] == serial
        ]:
            del self._last_monster_attack[key]

    def remove(self, serial: int) -> bool:
        serial &= 0xFFFFFFFF
        self._last_tick.pop(serial, None)
        self._forget_attack_history(serial)
        return self._npcs.pop(serial, None) is not None

    def nearby(
        self, position: tuple[int, int, int], radius: int
    ) -> tuple[WorldNpc, ...]:
        limit = max(0, radius) ** 2
        result = []
        for npc in self._npcs.values():
            dx = npc.position[0] - position[0]
            dy = npc.position[1] - position[1]
            dz = npc.position[2] - position[2]
            if dx * dx + dy * dy + dz * dz <= limit:
                result.append(npc)
        return tuple(sorted(result, key=lambda npc: npc.serial))

    def ensure_catalog(
        self,
        position: tuple[int, int, int],
        catalog: Sequence[NpcDefinition] | None = None,
        *,
        area: int = 0,
    ) -> tuple[WorldNpc, ...]:
        spawned = []
        entries = self.catalog if catalog is None else catalog
        for index, definition in enumerate(entries):
            is_global = definition.area == 0 and definition.global_scope
            if not is_global and definition.area != area:
                continue
            key = (index, None if is_global else area)
            if key in self._spawned_keys:
                continue
            offset = definition.spawn_offset
            if definition.fixed_position:
                at = offset
            else:
                at = (
                    position[0] + offset[0],
                    position[1] + offset[1],
                    position[2] + offset[2],
                )
            spawned.append(
                self.spawn(
                    definition,
                    at,
                    angle=definition.angle,
                    area=0 if is_global else area,
                    global_scope=is_global,
                )
            )
            self._spawned_keys.add(key)
        return tuple(spawned)

    def forget_area(self, area: int) -> tuple[int, ...]:
        removed = []
        for serial, npc in list(self._npcs.items()):
            if not npc.global_scope and npc.area == area:
                del self._npcs[serial]
                self._last_tick.pop(serial, None)
                self._forget_attack_history(serial)
                removed.append(serial)
        for serial, pending in list(self._pending_respawns.items()):
            if not pending.global_scope and pending.area == area:
                del self._pending_respawns[serial]
        self._spawned_keys = {
            key for key in self._spawned_keys if key[1] != area
        }
        self._next_spawn = 0
        return tuple(removed)

    def tick_spawner(
        self,
        now: int,
        players: Sequence[tuple[int, tuple[int, int, int]]],
        *,
        area: int = 0,
        rng: random.Random | None = None,
    ) -> tuple[WorldNpc, ...]:
        """Cria monstros do campo respeitando intervalo e limite simultâneo."""
        spawner = self.spawner
        if spawner is None or not players or not spawner.monsters:
            return ()
        now = int(now)
        if now < self._next_spawn:
            return ()
        rng = rng or self._spawn_rng
        alive = sum(
            1
            for npc in self._npcs.values()
            if npc.definition.monster
        )
        space = (
            spawner.limit_max - alive
            if spawner.limit_max > 0
            else spawner.batch
        )
        count = min(spawner.batch, max(0, space))
        spawned: list[WorldNpc] = []
        for _index in range(count):
            definition = spawner.choose(rng)
            if definition is None:
                break
            _serial, (px, py, pz) = players[rng.randrange(len(players))]
            angle = rng.random() * math.tau
            radius = rng.randint(
                spawner.radius_min, spawner.radius_max
            )
            position = (
                px + int(math.cos(angle) * radius),
                py,
                pz + int(math.sin(angle) * radius),
            )
            spawned.append(
                self.spawn(definition, position, area=area)
            )
        self._next_spawn = now + rng.randint(
            spawner.interval_min, spawner.interval_max
        )
        return tuple(spawned)

    def pending_respawns(self) -> tuple[PendingRespawn, ...]:
        return tuple(
            sorted(
                self._pending_respawns.values(),
                key=lambda pending: pending.serial,
            )
        )

    def snapshot(self) -> tuple[WorldNpc, ...]:
        return tuple(sorted(self._npcs.values(), key=lambda npc: npc.serial))

    def clear(self, *, reset_serials: bool = False) -> None:
        self._npcs.clear()
        self._pending_respawns.clear()
        self._last_tick.clear()
        self._last_monster_attack.clear()
        self._spawned_keys.clear()
        self._next_spawn = 0
        if reset_serials:
            self._next_serial = self._serial_base


# smCHAR_INFO Attack_Damage[2] and Defence (smPacket.h)
CHAR_INFO_ATTACK_DAMAGE_OFFSET = 216
CHAR_INFO_DEFENCE_OFFSET = 236


def _char_state(npc: WorldNpc) -> int:
    # world.json has no state; the client only animates and sounds enemies
    return npc.state or (CHAR_STATE_ENEMY if npc.definition.monster else 0)


def _char_info_bytes(npc: WorldNpc) -> bytes:
    template = npc.definition.char_info
    if len(template) == SM_CHAR_INFO_SIZE:
        info = bytearray(template)
    else:
        info = bytearray(SM_CHAR_INFO_SIZE)
    info[0:32] = encode_cstr(npc.definition.name, 32)
    if npc.definition.model_name:
        info[32:96] = encode_cstr(npc.definition.model_name, 64)
    # Always written: a spawn template keeps the NPC's script path here, which
    # the C++ server clears on decode; the client would load it as a head model.
    info[96:156] = encode_cstr(npc.definition.model_name2, 60)
    struct.pack_into("<I", info, CHAR_INFO_OBJECT_SERIAL_OFFSET, npc.serial)
    struct.pack_into("<i", info, CHAR_INFO_CLASS_CLAN_OFFSET, 0)
    struct.pack_into("<i", info, CHAR_INFO_STATE_OFFSET, _char_state(npc))
    struct.pack_into("<I", info, CHAR_INFO_SOUND_OFFSET, npc.definition.sound_code)
    struct.pack_into("<I", info, CHAR_INFO_JOB_OFFSET, npc.definition.job_code)
    struct.pack_into("<i", info, CHAR_INFO_LEVEL_OFFSET, npc.definition.level)
    struct.pack_into(
        "<2h",
        info,
        CHAR_INFO_LIFE_OFFSET,
        npc.life,
        npc.definition.life_max,
    )
    if npc.definition.monster and len(template) != SM_CHAR_INFO_SIZE:
        power = npc.definition.attack_power
        struct.pack_into("<2i", info, CHAR_INFO_ATTACK_DAMAGE_OFFSET, power, power)
        struct.pack_into(
            "<i", info, CHAR_INFO_DEFENCE_OFFSET, npc.definition.defence
        )
    struct.pack_into("<2h", info, CHAR_INFO_MANA_OFFSET, 100, 100)
    struct.pack_into("<2h", info, CHAR_INFO_STAMINA_OFFSET, 100, 100)
    return bytes(info)


def pack_player_info(
    char_info: bytes,
    serial: int,
    position: tuple[int, int, int],
    angle: tuple[int, int, int] = (0, 0, 0),
    state: int = 0,
) -> bytes:
    if len(char_info) != SM_CHAR_INFO_SIZE:
        raise ValueError("char_info must be SM_CHAR_INFO_SIZE bytes")
    x, y, z = position
    ax, ay, az = angle
    header = struct.pack(
        "<ii", SM_TRNAS_PLAYERINFO_SIZE, SM_TRANSCODE_PLAYERINFO
    )
    tail = struct.pack(
        "<I7i", serial & 0xFFFFFFFF, x, y, z, ax, ay, az, state
    )
    return header + char_info + tail


def pack_npc_player_info(npc: WorldNpc) -> bytes:
    return pack_player_info(
        _char_info_bytes(npc), npc.serial, npc.position, npc.angle, _char_state(npc)
    )


def pack_npc_message(npc: WorldNpc, message: str | bytes) -> bytes:
    return pack_whisper_message(npc.serial, message)


def pack_play_data_raw(
    serial: int,
    position: tuple[int, int, int],
    angle: tuple[int, int, int] = (0, 0, 0),
    *,
    frame: int = 0,
    auto_char_code: int = 0,
    motion_state: int = 0,
) -> bytes:
    x, y, z = position
    ax, ay, az = angle
    return struct.pack(
        "<iiIiii4hII",
        SM_PLAYDATA_SIZE,
        SM_TRANSCODE_PLAYDATA1,
        serial & 0xFFFFFFFF,
        x,
        y,
        z,
        ax,
        ay,
        az,
        motion_state,
        frame & 0xFFFFFFFF,
        auto_char_code & 0xFFFFFFFF,
    )


def pack_play_data_entries(
    entries: Sequence[tuple[int, tuple[int, int, int], tuple[int, int, int]]],
    *,
    send_code: int = 0x80000000,
    motion_state: int = 0,
) -> bytes:
    body = b"".join(
        pack_play_data_raw(
            serial, position, angle, motion_state=motion_state
        )
        for serial, position, angle in entries
    )
    trailer = b"\x00" * SM_TRANS_COMMAND_SIZE
    size = SM_PLAYDATA_GROUP_HEADER_SIZE + len(body) + len(trailer)
    header = struct.pack(
        "<iiiI", size, SM_TRANSCODE_PLAYDATAGROUP, len(entries), send_code & 0xFFFFFFFF
    )
    return header + body + trailer


def _model_motions(model_name: str, root: Path) -> bytes:
    """Bytes of a model's ``.inx`` (empty if unreadable)."""
    path = root
    parts = model_name.replace("\\", "/").split("/")
    parts[-1] = parts[-1].rsplit(".", 1)[0] + ".inx"
    try:
        for part in parts:
            path = next(
                p for p in path.iterdir() if p.name.casefold() == part.casefold()
            )
        return path.read_bytes()
    except (OSError, StopIteration):
        return b""


@lru_cache(maxsize=1024)
def attack_motions(
    model_name: str,
    root: Path = GAME_DATA_ROOT,
    state: int = MOTION_STATE_ATTACK,
) -> tuple[int, ...]:
    """Motion indices of one state in a model's ``.inx`` (empty if none)."""
    data = _model_motions(model_name, root)
    return tuple(
        index
        for index in range(1, MODEL_MOTION_MAX)
        if data[
            MODEL_MOTION_OFFSET + index * MODEL_MOTION_SIZE :
        ][:4] == struct.pack("<I", state)
    )


@lru_cache(maxsize=1024)
def monster_motions(
    model_name: str, state: int, root: Path = GAME_DATA_ROOT
) -> tuple[tuple[int, int], ...]:
    """(motion index, first frame) pairs of one state of a model.

    Some models keep a state in a second file named in the ``.inx`` header;
    the client picks that file from the top byte of the frame number.
    """
    motions = attack_motions(model_name, root, state)
    if motions:
        return tuple((index, 0) for index in motions)
    link = _linked_model(model_name, root)
    if not link:
        return ()
    motions = attack_motions(link, root, state)
    return tuple((index, 1 << 24) for index in motions)


def _linked_model(model_name: str, root: Path) -> str:
    link = _model_motions(model_name, root)[128:192].split(b"\0")[0]
    return link.decode("ascii", "replace")


def motion_hit_delay(
    model_name: str, index: int, first_frame: int, root: Path = GAME_DATA_ROOT
) -> float:
    """Seconds from the start of a monster motion until its blow lands."""
    if first_frame:
        model_name = _linked_model(model_name, root)
    data = _model_motions(model_name, root)
    at = MODEL_MOTION_OFFSET + index * MODEL_MOTION_SIZE
    at += MODEL_MOTION_EVENT_OFFSET
    if len(data) < at + 4:
        return 0.0
    ticks = struct.unpack_from("<I", data, at)[0]
    return min(ticks / CLIENT_TICKS_PER_SECOND, 2.0)


def facing(
    source: tuple[int, int, int], target: tuple[int, int, int]
) -> tuple[int, int, int]:
    """Angle turning source to target (0 is +z, 1024 is +x), as GetRadian2D."""
    turn = math.atan2(target[0] - source[0], target[2] - source[2])
    return (0, round(turn * 2048 / math.pi) & 4095, 0)


def pack_attack_motion(
    serial: int,
    target_serial: int,
    position: tuple[int, int, int],
    angle: tuple[int, int, int],
    motion: int,
    life: int,
    life_max: int,
    frames: tuple[tuple[int, int], ...] = ((0, 0), (70, 0xFFFF0000 | 80)),
) -> bytes:
    """Group with one TRANSPLAYDATA that makes the client play ``motion``.

    PLAYDATA1 only moves a character; the client takes the animation (and its
    sound) from a PlayBuff. Frame 0 starts it, FRAME_NONE lets it run alone.
    It spans 70 ticks because the next standing position would cut it, and
    the client skips any older backlog beyond 70. A single frame queues no
    motion and only updates the monster's HP.
    """
    buffs = b"".join(
        struct.pack(
            "<i3iI4h4hI",
            count,
            *position,
            frame,
            angle[0],
            angle[1],
            angle[2],
            motion,
            -1, -1, -1, -1,
            target_serial & 0xFFFFFFFF,
        )
        for count, frame in frames
    )
    head = struct.pack(
        "<iiIIii2hI2h4s4s",
        44 + len(buffs),
        SM_TRANSCODE_TRANSPLAYDATA,
        serial & 0xFFFFFFFF,
        target_serial & 0xFFFFFFFF,
        len(frames),
        0,
        min(life, 0x7FFF),
        min(life_max, 0x7FFF),
        0,
        0,
        0,
        b"",
        b"",
    )
    body = head + buffs
    trailer = b"\x00" * SM_TRANS_COMMAND_SIZE
    size = SM_PLAYDATA_GROUP_HEADER_SIZE + len(body) + len(trailer)
    group = struct.pack("<iiiI", size, SM_TRANSCODE_PLAYDATAGROUP, 1, 0x80000000)
    return group + body + trailer


def pack_play_data(npc: WorldNpc) -> bytes:
    return pack_play_data_raw(npc.serial, npc.position, npc.angle)


PLAY_DATA_GROUP_LIMIT = 8


def pack_play_data_group(
    npcs: Sequence[WorldNpc], *, send_code: int = 0x80000000
) -> bytes:
    return pack_play_data_entries(
        [(npc.serial, npc.position, npc.angle) for npc in npcs],
        send_code=send_code,
    )


def pack_play_data_entry_groups(
    entries: Sequence[tuple[int, tuple[int, int, int], tuple[int, int, int]]],
    *,
    send_code: int = 0x80000000,
    limit: int = PLAY_DATA_GROUP_LIMIT,
    motion_state: int = 0,
) -> tuple[bytes, ...]:
    if limit < 1:
        raise ValueError("play data group limit must be positive")
    return tuple(
        pack_play_data_entries(
            entries[start : start + limit],
            send_code=send_code,
            motion_state=motion_state,
        )
        for start in range(0, len(entries), limit)
    )


def pack_play_data_groups(
    npcs: Sequence[WorldNpc],
    *,
    send_code: int = 0x80000000,
    limit: int = PLAY_DATA_GROUP_LIMIT,
    motion_state: int = 0,
) -> tuple[bytes, ...]:
    entries = [(npc.serial, npc.position, npc.angle) for npc in npcs]
    return pack_play_data_entry_groups(
        entries,
        send_code=send_code,
        limit=limit,
        motion_state=motion_state,
    )


__all__ = [
    "DAWN_RESPAWN_HOUR",
    "DEFAULT_MONSTER_CATALOG",
    "DEFAULT_NPC_CATALOG",
    "DEFAULT_WORLD_CATALOG",
    "MOTION_STATE_ATTACK",
    "MOTION_STATE_DEAD",
    "death_motion",
    "MonsterAttack",
    "MonsterDamage",
    "PLAY_DATA_GROUP_LIMIT",
    "PendingRespawn",
    "NpcDefinition",
    "SERIAL_BASE_NPC",
    "WorldNpc",
    "WorldState",
    "WorldSpawner",
    "load_world_catalog",
    "next_dawn",
    "pack_npc_message",
    "pack_npc_player_info",
    "pack_play_data",
    "pack_play_data_entries",
    "pack_play_data_entry_groups",
    "pack_play_data_group",
    "pack_play_data_groups",
    "pack_play_data_raw",
    "pack_player_info",
    "parse_world_catalog",
    "world_catalog_to_json",
]
