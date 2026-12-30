from __future__ import annotations

import collections
import struct
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from math import isqrt

from .party import PartyMember
from .protocol import SM_CHAR_INFO_SIZE, decode_cstr, pack_server_chat_message
from .world import (
    CHAR_INFO_DEXTERITY_OFFSET,
    CHAR_INFO_HEALTH_OFFSET,
    CHAR_INFO_JOB_OFFSET,
    CHAR_INFO_LEVEL_OFFSET,
    CHAR_INFO_LIFE_OFFSET,
    CHAR_INFO_MANA_OFFSET,
    CHAR_INFO_MONEY_OFFSET,
    CHAR_INFO_SPIRIT_OFFSET,
    CHAR_INFO_STAMINA_OFFSET,
    CHAR_INFO_STATE_POINT_OFFSET,
    CHAR_INFO_STRENGTH_OFFSET,
    CHAR_INFO_TALENT_OFFSET,
    CHAR_INFO_WEIGHT_OFFSET,
    PLAY_DATA_GROUP_LIMIT,
    WorldState,
    pack_play_data_entries,
    pack_play_data_entry_groups,
    pack_player_info,
)

DEFAULT_VIEW_DISTANCE_SQ = 0x200000
DISCONNECT_DISTANCE_SQ = 0x320000
POSITION_SHIFT = 8
TRANS_VIEW_LIMIT = 64 * 64
INT32_MAX = 0x7FFFFFFF


@dataclass
class HubPlayer:
    serial: int
    name: str
    char_info: bytes
    position: tuple[int, int, int]
    angle: tuple[int, int, int]
    state: int
    area: int = 0
    visible: set[int] = field(default_factory=set)
    cell: tuple[int, int, int] | None = None
    outbox: collections.deque[bytes] = field(
        default_factory=collections.deque
    )
    owner: object | None = None
    connection: object | None = None
    account: str = ""
    remote_ip: str = ""
    connect_time: int = 0


class WorldHub:
    def __init__(
        self,
        view_distance_sq: int = DEFAULT_VIEW_DISTANCE_SQ,
        position_shift: int = POSITION_SHIFT,
    ) -> None:
        self._players: dict[int, HubPlayer] = {}
        self._cells: dict[tuple[int, int, int], set[int]] = {}
        self._npc_world = WorldState()
        self._lock = threading.RLock()
        self._observe_lock = threading.Lock()
        self._observe_seq = 0
        self._observe_events: collections.deque[dict[str, object]] = (
            collections.deque(maxlen=4000)
        )
        self._observe_trails: dict[
            int, collections.deque[dict[str, object]]
        ] = {}
        self._view_distance_sq = max(0, view_distance_sq)
        self._position_shift = max(0, position_shift)
        self._chunk_size = max(
            1, isqrt(self._view_distance_sq) << self._position_shift
        )
        self._despawn_offset = (
            isqrt(DISCONNECT_DISTANCE_SQ) + 1
        ) << self._position_shift

    @property
    def chunk_size(self) -> int:
        return self._chunk_size

    def _cell_of(
        self, position: tuple[int, int, int], area: int
    ) -> tuple[int, int, int]:
        return (
            area,
            position[0] // self._chunk_size,
            position[2] // self._chunk_size,
        )

    def _move_cell(self, player: HubPlayer) -> None:
        cell = self._cell_of(player.position, player.area)
        if player.cell == cell:
            return
        if player.cell is not None:
            previous = self._cells.get(player.cell)
            if previous is not None:
                previous.discard(player.serial)
                if not previous:
                    del self._cells[player.cell]
        self._cells.setdefault(cell, set()).add(player.serial)
        player.cell = cell

    def _candidates(self, player: HubPlayer) -> set[int]:
        if player.area == 0:
            return set(self._players) - {player.serial}
        area, cell_x, cell_z = self._cell_of(player.position, player.area)
        result: set[int] = set()
        for dx in (-1, 0, 1):
            for dz in (-1, 0, 1):
                result.update(
                    self._cells.get((area, cell_x + dx, cell_z + dz), ())
                )
        result.update(
            serial
            for serial, other in self._players.items()
            if other.area == 0
        )
        result.update(player.visible)
        result.discard(player.serial)
        return result

    def _shift_away(self, value: int) -> int:
        if value > INT32_MAX - self._despawn_offset:
            return value - self._despawn_offset
        return value + self._despawn_offset

    def _despawn_position(self, player: HubPlayer) -> tuple[int, int, int]:
        x, y, z = player.position
        return self._shift_away(x), y, self._shift_away(z)

    def _retire_pair(self, first: HubPlayer, second: HubPlayer) -> None:
        first.outbox.append(
            pack_play_data_entries(
                [
                    (
                        second.serial,
                        self._despawn_position(second),
                        second.angle,
                    )
                ]
            )
        )
        second.outbox.append(
            pack_play_data_entries(
                [
                    (
                        first.serial,
                        self._despawn_position(first),
                        first.angle,
                    )
                ]
            )
        )
        first.visible.discard(second.serial)
        second.visible.discard(first.serial)

    def _in_range(self, first: HubPlayer, second: HubPlayer) -> bool:
        if first.serial == second.serial:
            return False
        if first.area and second.area and first.area != second.area:
            return False
        dx = (first.position[0] - second.position[0]) >> self._position_shift
        dz = (first.position[2] - second.position[2]) >> self._position_shift
        return dx * dx + dz * dz <= self._view_distance_sq

    def _announce_pair(self, first: HubPlayer, second: HubPlayer) -> None:
        first.outbox.append(
            pack_play_data_entries(
                [(second.serial, second.position, second.angle)]
            )
        )
        second.outbox.append(
            pack_play_data_entries(
                [(first.serial, first.position, first.angle)]
            )
        )
        first.visible.add(second.serial)
        second.visible.add(first.serial)

    def _sync_visibility(self, player: HubPlayer, *, send_moves: bool) -> None:
        for other_serial in sorted(self._candidates(player)):
            other = self._players.get(other_serial)
            if other is None:
                player.visible.discard(other_serial)
                continue
            was_visible = other.serial in player.visible
            in_range = self._in_range(player, other)
            if in_range and not was_visible:
                self._announce_pair(player, other)
            elif in_range and was_visible and send_moves:
                other.outbox.append(
                    pack_play_data_entries(
                        [(player.serial, player.position, player.angle)]
                    )
                )
            elif not in_range and was_visible:
                self._retire_pair(player, other)

    def _observe(
        self,
        kind: str,
        player: HubPlayer,
        **extra: object,
    ) -> None:
        info = player.char_info
        level = struct.unpack_from("<i", info, CHAR_INFO_LEVEL_OFFSET)[0]
        job_code = struct.unpack_from("<I", info, CHAR_INFO_JOB_OFFSET)[0]
        life, life_max = struct.unpack_from(
            "<2h", info, CHAR_INFO_LIFE_OFFSET
        )
        with self._observe_lock:
            self._observe_seq += 1
            seq = self._observe_seq
            event: dict[str, object] = {
                "seq": seq,
                "time": round(time.time(), 3),
                "type": kind,
                "serial": player.serial,
                "name": player.name,
                "account": player.account,
                "ip": player.remote_ip,
                "area": int(player.area),
                "position": list(player.position),
                "angle": list(player.angle),
                "state": int(player.state),
                "level": int(level),
                "job_code": int(job_code),
                "life": int(life) & 0xFFFF,
                "life_max": int(life_max) & 0xFFFF,
                "visible": len(player.visible),
            }
            event.update(extra)
            self._observe_events.append(event)
            if kind in ("enter", "move", "area"):
                trail = self._observe_trails.get(player.serial)
                if trail is None:
                    trail = collections.deque(maxlen=600)
                    self._observe_trails[player.serial] = trail
                    while len(self._observe_trails) > 256:
                        oldest = next(iter(self._observe_trails))
                        if oldest == player.serial:
                            break
                        del self._observe_trails[oldest]
                trail.append(
                    {
                        "seq": seq,
                        "time": event["time"],
                        "type": kind,
                        "area": int(player.area),
                        "position": list(player.position),
                        "angle": list(player.angle),
                    }
                )

    @property
    def observer_last_seq(self) -> int:
        with self._observe_lock:
            return self._observe_seq

    def observer_events(
        self,
        *,
        after: int = 0,
        limit: int = 200,
        serial: int | None = None,
        account: str | None = None,
        types: Sequence[str] | None = None,
    ) -> tuple[list[dict[str, object]], int]:
        limit = max(1, min(int(limit), 500))
        allowed = {item.casefold() for item in types} if types else None
        wanted_account = account.casefold() if account else None
        with self._observe_lock:
            latest = self._observe_seq
            events = list(self._observe_events)

        def matches(event: dict[str, object]) -> bool:
            if serial is not None and int(event["serial"]) != serial:
                return False
            if wanted_account is not None and str(
                event.get("account", "")
            ).casefold() != wanted_account:
                return False
            if allowed is not None and str(event["type"]).casefold() not in allowed:
                return False
            return True

        if after > 0:
            selected = [
                event
                for event in events
                if int(event["seq"]) > after and matches(event)
            ][:limit]
        else:
            matching = [event for event in events if matches(event)]
            selected = matching[-limit:]
        return selected, latest

    def observer_trail(
        self, serial: int, limit: int = 300
    ) -> list[dict[str, object]]:
        serial &= 0xFFFFFFFF
        limit = max(1, min(int(limit), 600))
        with self._observe_lock:
            trail = self._observe_trails.get(serial)
            if trail is None:
                return []
            return list(trail)[-limit:]

    def observe_action(self, serial: int, kind: str, text: str) -> bool:
        serial &= 0xFFFFFFFF
        with self._lock:
            player = self._players.get(serial)
            if player is None:
                return False
            self._observe(kind, player, text=str(text)[:240])
            return True

    def sync_character_stats(
        self,
        name: str,
        attributes: dict[str, int],
        state_point: int,
    ) -> int:
        """Updates online copies of ``name`` after an HTML/API stat change."""
        wanted = name.casefold()
        offsets = {
            "strength": CHAR_INFO_STRENGTH_OFFSET,
            "spirit": CHAR_INFO_SPIRIT_OFFSET,
            "talent": CHAR_INFO_TALENT_OFFSET,
            "dexterity": CHAR_INFO_DEXTERITY_OFFSET,
            "health": CHAR_INFO_HEALTH_OFFSET,
        }
        changed = 0
        with self._lock:
            for player in self._players.values():
                if player.name.casefold() != wanted:
                    continue
                info = bytearray(player.char_info)
                for attribute, offset in offsets.items():
                    if attribute in attributes:
                        struct.pack_into(
                            "<i", info, offset, int(attributes[attribute])
                        )
                struct.pack_into(
                    "<i", info, CHAR_INFO_STATE_POINT_OFFSET, int(state_point)
                )
                player.char_info = bytes(info)
                connection = player.connection
                state = getattr(connection, "state", None)
                if state is not None:
                    stats = getattr(state, "character_stats", None)
                    if isinstance(stats, dict):
                        stats.update(
                            {
                                key: int(value)
                                for key, value in attributes.items()
                                if key in offsets
                            }
                        )
                self._observe(
                    "status",
                    player,
                    attributes={
                        key: int(value)
                        for key, value in attributes.items()
                        if key in offsets
                    },
                    state_point=int(state_point),
                )
                changed += 1
        return changed

    def sync_character_vitals(
        self,
        name: str,
        *,
        life: int,
        life_max: int,
        mana: int,
        mana_max: int,
        stamina: int,
        stamina_max: int,
        weight: int | None = None,
        weight_max: int | None = None,
    ) -> int:
        """Mirrors record vitals onto online copies after API potion use."""
        wanted = name.casefold()
        changed = 0
        with self._lock:
            for player in self._players.values():
                if player.name.casefold() != wanted:
                    continue
                info = bytearray(player.char_info)
                struct.pack_into(
                    "<2h",
                    info,
                    CHAR_INFO_LIFE_OFFSET,
                    max(0, min(0x7FFF, int(life))),
                    max(0, min(0x7FFF, int(life_max))),
                )
                struct.pack_into(
                    "<2h",
                    info,
                    CHAR_INFO_MANA_OFFSET,
                    max(0, min(0x7FFF, int(mana))),
                    max(0, min(0x7FFF, int(mana_max))),
                )
                struct.pack_into(
                    "<2h",
                    info,
                    CHAR_INFO_STAMINA_OFFSET,
                    max(0, min(0x7FFF, int(stamina))),
                    max(0, min(0x7FFF, int(stamina_max))),
                )
                if weight is not None and weight_max is not None:
                    struct.pack_into(
                        "<2H",
                        info,
                        CHAR_INFO_WEIGHT_OFFSET,
                        int(weight) & 0xFFFF,
                        int(weight_max) & 0xFFFF,
                    )
                player.char_info = bytes(info)
                connection = player.connection
                state = getattr(connection, "state", None)
                if state is not None:
                    for key, value in (
                        ("life", life),
                        ("life_max", life_max),
                        ("mana", mana),
                        ("mana_max", mana_max),
                        ("stamina", stamina),
                        ("stamina_max", stamina_max),
                    ):
                        if hasattr(state, key):
                            setattr(state, key, int(value))
                    if weight is not None and weight_max is not None:
                        if hasattr(state, "weight"):
                            state.weight = int(weight)
                        if hasattr(state, "weight_max"):
                            state.weight_max = int(weight_max)
                self._observe(
                    "life",
                    player,
                    vitals={
                        "life": int(life),
                        "life_max": int(life_max),
                        "mana": int(mana),
                        "mana_max": int(mana_max),
                        "stamina": int(stamina),
                        "stamina_max": int(stamina_max),
                    },
                    weight=weight,
                    weight_max=weight_max,
                )
                changed += 1
        return changed

    def sync_character_money_weight(
        self,
        name: str,
        *,
        money: int,
        weight: int,
        weight_max: int,
    ) -> int:
        wanted = name.casefold()
        changed = 0
        with self._lock:
            for player in self._players.values():
                if player.name.casefold() != wanted:
                    continue
                info = bytearray(player.char_info)
                struct.pack_into("<i", info, CHAR_INFO_MONEY_OFFSET, int(money))
                struct.pack_into(
                    "<2H",
                    info,
                    CHAR_INFO_WEIGHT_OFFSET,
                    int(weight) & 0xFFFF,
                    int(weight_max) & 0xFFFF,
                )
                player.char_info = bytes(info)
                connection = player.connection
                state = getattr(connection, "state", None)
                if state is not None:
                    if hasattr(state, "character_money"):
                        state.character_money = int(money)
                    if hasattr(state, "weight"):
                        state.weight = int(weight)
                    if hasattr(state, "weight_max"):
                        state.weight_max = int(weight_max)
                self._observe(
                    "inventory",
                    player,
                    money=int(money),
                    weight=int(weight),
                    weight_max=int(weight_max),
                )
                changed += 1
        return changed

    def register(
        self,
        serial: int,
        name: str,
        char_info: bytes,
        position: tuple[int, int, int],
        angle: tuple[int, int, int] = (0, 0, 0),
        state: int = 0,
        area: int = 0,
        owner: object | None = None,
        connection: object | None = None,
        account: str = "",
        remote_ip: str = "",
        connect_time: int = 0,
    ) -> bool:
        serial &= 0xFFFFFFFF
        if serial == 0:
            raise ValueError("player serial must not be zero")
        if len(char_info) != SM_CHAR_INFO_SIZE:
            raise ValueError("char_info must be SM_CHAR_INFO_SIZE bytes")
        with self._lock:
            existing = self._players.get(serial)
            if existing is not None:
                if (
                    owner is not None
                    and existing.owner is not None
                    and existing.owner is not owner
                ):
                    return False
                if owner is not None:
                    existing.owner = owner
                if connection is not None:
                    existing.connection = connection
                existing.name = name
                existing.char_info = bytes(char_info)
                existing.position = position
                existing.angle = angle
                existing.state = state
                existing.area = area
                existing.account = account
                existing.remote_ip = remote_ip
                existing.connect_time = connect_time
                self._move_cell(existing)
                self._sync_visibility(existing, send_moves=True)
                self._observe("enter", existing)
                return False
            player = HubPlayer(
                serial,
                name,
                bytes(char_info),
                position,
                angle,
                state,
                area,
                owner=owner,
                connection=connection,
                account=account,
                remote_ip=remote_ip,
                connect_time=connect_time,
            )
            self._players[serial] = player
            self._move_cell(player)
            self._sync_visibility(player, send_moves=False)
            self._observe("enter", player)
            return True

    def unregister(self, serial: int, owner: object | None = None) -> bool:
        serial &= 0xFFFFFFFF
        with self._lock:
            player = self._players.get(serial)
            if player is None:
                return False
            if (
                owner is not None
                and player.owner is not None
                and player.owner is not owner
            ):
                return False
            for other_serial in tuple(player.visible):
                other = self._players.get(other_serial)
                if other is not None:
                    self._retire_pair(player, other)
                else:
                    player.visible.discard(other_serial)
            if player.cell is not None:
                cell = self._cells.get(player.cell)
                if cell is not None:
                    cell.discard(serial)
                    if not cell:
                        del self._cells[player.cell]
            self._observe("leave", player)
            del self._players[serial]
            return True

    def owner_of(self, serial: int) -> object | None:
        with self._lock:
            player = self._players.get(serial & 0xFFFFFFFF)
            return player.owner if player is not None else None

    def connection_of(self, serial: int) -> object | None:
        with self._lock:
            player = self._players.get(serial & 0xFFFFFFFF)
            return player.connection if player is not None else None

    def unregister_owner(self, owner: object) -> tuple[int, ...]:
        with self._lock:
            serials = tuple(
                serial
                for serial, player in self._players.items()
                if player.owner is owner
            )
        for serial in serials:
            self.unregister(serial, owner=owner)
        return serials

    def update_position(
        self,
        serial: int,
        position: tuple[int, int, int],
        angle: tuple[int, int, int] = (0, 0, 0),
        area: int | None = None,
    ) -> bool:
        serial &= 0xFFFFFFFF
        with self._lock:
            player = self._players.get(serial)
            if player is None:
                return False
            if (
                player.position == position
                and player.angle == angle
                and (area is None or player.area == area)
            ):
                return False
            previous_area = player.area
            player.position = position
            player.angle = angle
            if area is not None:
                player.area = area
            self._move_cell(player)
            self._sync_visibility(player, send_moves=True)
            self._observe(
                "area" if player.area != previous_area else "move",
                player,
            )
            return True

    def info_packet(self, serial: int) -> bytes | None:
        with self._lock:
            player = self._players.get(serial & 0xFFFFFFFF)
            if player is None:
                return None
            return pack_player_info(
                player.char_info,
                player.serial,
                player.position,
                player.angle,
                player.state,
            )

    def update_life(self, serial: int, life: int, life_max: int) -> bool:
        serial &= 0xFFFFFFFF
        life = max(0, min(0x7FFF, int(life)))
        life_max = max(0, min(0x7FFF, int(life_max)))
        with self._lock:
            player = self._players.get(serial)
            if player is None:
                return False
            info = bytearray(player.char_info)
            current = struct.unpack_from("<2h", info, CHAR_INFO_LIFE_OFFSET)
            if current == (life, life_max):
                return False
            struct.pack_into(
                "<2h", info, CHAR_INFO_LIFE_OFFSET, life, life_max
            )
            player.char_info = bytes(info)
            self._observe("life", player)
            return True

    def member_info(self, serial: int) -> PartyMember | None:
        with self._lock:
            player = self._players.get(serial & 0xFFFFFFFF)
            if player is None:
                return None
            info = player.char_info
            life, life_max = struct.unpack_from(
                "<2h", info, CHAR_INFO_LIFE_OFFSET
            )
            return PartyMember(
                serial=player.serial,
                name=decode_cstr(info[0:32]),
                model_name=decode_cstr(info[32:96]),
                model_name2=decode_cstr(info[96:156]),
                level=struct.unpack_from("<i", info, CHAR_INFO_LEVEL_OFFSET)[0],
                life=life,
                life_max=life_max,
                x=player.position[0],
                z=player.position[2],
            )

    def broadcast_auto_players(self, npcs: Sequence[object]) -> int:
        """Reenvia o estado dos NPCs/monstros (autoplayers) visíveis.

        O cliente só mantém um autoplayer desenhado enquanto recebe
        ``PLAYDATAGROUP`` a cada menos de 7 s (``ActionPattern==99`` em
        ``smCHAR::Draw``); o servidor C++ faz isso em ``srAutoTransPlay`` ->
        ``srTransPlayData``. Respeita área, alcance X/Z e o limite de 8
        entradas por grupo do cliente. Devolve quantos lotes foram enfileirados.
        """
        sent = 0
        max_dx = TRANS_VIEW_LIMIT << self._position_shift
        with self._lock:
            if not npcs or not self._players:
                return 0
            for player in self._players.values():
                entries: list[
                    tuple[int, tuple[int, int, int], tuple[int, int, int]]
                ] = []
                for npc in npcs:
                    global_scope = getattr(npc, "global_scope", False)
                    npc_area = getattr(npc, "area", 0)
                    if not global_scope and npc_area != player.area:
                        continue
                    position = npc.position
                    dx = (position[0] - player.position[0]) >> self._position_shift
                    dz = (position[2] - player.position[2]) >> self._position_shift
                    if (
                        abs(dx) >= TRANS_VIEW_LIMIT
                        or abs(dz) >= TRANS_VIEW_LIMIT
                    ):
                        continue
                    if dx * dx + dz * dz > self._view_distance_sq:
                        continue
                    entries.append((npc.serial, position, npc.angle))
                if not entries:
                    continue
                packets = pack_play_data_entry_groups(
                    entries, limit=PLAY_DATA_GROUP_LIMIT
                )
                player.outbox.extend(packets)
                sent += len(packets)
        return sent

    def area_occupied(self, area: int, except_serial: int) -> bool:
        with self._lock:
            return any(
                player.area == area and serial != except_serial
                for serial, player in self._players.items()
            )

    def send_to(self, serial: int, packet: bytes) -> bool:
        with self._lock:
            player = self._players.get(serial & 0xFFFFFFFF)
            if player is None:
                return False
            player.outbox.append(packet)
            return True

    def broadcast_near(
        self,
        position: tuple[int, int, int],
        packet: bytes,
        radius_sq: int = DEFAULT_VIEW_DISTANCE_SQ,
        area: int | None = None,
    ) -> int:
        x, _, z = position
        sent = 0
        with self._lock:
            for player in self._players.values():
                if area is not None and player.area not in (0, area):
                    continue
                # positions are fixed point, radius_sq is in map units
                dx = (player.position[0] - x) >> self._position_shift
                dz = (player.position[2] - z) >> self._position_shift
                if dx * dx + dz * dz <= radius_sq:
                    player.outbox.append(packet)
                    sent += 1
        return sent

    def whisper_disabled(self, serial: int) -> bool:
        with self._lock:
            player = self._players.get(serial & 0xFFFFFFFF)
            connection = player.connection if player is not None else None
        state = getattr(connection, "state", None)
        return bool(getattr(state, "whisper_disabled", False))

    def find_by_name(self, name: str) -> int | None:
        wanted = name.casefold()
        with self._lock:
            for player in self._players.values():
                if player.name.casefold() == wanted:
                    return player.serial
        return None

    def broadcast_chat(self, serial: int, message: str | bytes) -> bool:
        serial &= 0xFFFFFFFF
        with self._lock:
            player = self._players.get(serial)
            if player is None:
                return False
            if isinstance(message, bytes):
                text: str | bytes = (
                    player.name.encode("utf-8") + b": " + message
                    if player.name
                    else message
                )
            else:
                text = f"{player.name}: {message}" if player.name else message
            packet = pack_server_chat_message(text)
            for other_serial in self._candidates(player):
                other = self._players.get(other_serial)
                if other is not None and self._in_range(player, other):
                    other.outbox.append(packet)
            return True

    def drain(self) -> dict[int, list[bytes]]:
        with self._lock:
            result: dict[int, list[bytes]] = {}
            for serial, player in self._players.items():
                if player.outbox:
                    result[serial] = list(player.outbox)
                    player.outbox.clear()
            return result

    def player_positions(
        self,
    ) -> tuple[tuple[int, tuple[int, int, int]], ...]:
        with self._lock:
            return tuple(
                (player.serial, player.position)
                for player in self._players.values()
            )

    def players(self) -> tuple[dict[str, object], ...]:
        with self._lock:
            result = []
            for player in sorted(
                self._players.values(), key=lambda item: item.serial
            ):
                info = player.char_info
                level = struct.unpack_from(
                    "<i", info, CHAR_INFO_LEVEL_OFFSET
                )[0]
                job_code = struct.unpack_from(
                    "<I", info, CHAR_INFO_JOB_OFFSET
                )[0]
                life, life_max = struct.unpack_from(
                    "<2h", info, CHAR_INFO_LIFE_OFFSET
                )
                result.append(
                    {
                        "serial": player.serial,
                        "name": player.name,
                        "position": player.position,
                        "angle": player.angle,
                        "area": player.area,
                        "state": player.state,
                        "level": int(level),
                        "job_code": int(job_code),
                        "life": int(life) & 0xFFFF,
                        "life_max": int(life_max) & 0xFFFF,
                        "account": player.account,
                        "ip": player.remote_ip,
                        "connect_time": player.connect_time,
                        "chunk": (
                            (player.cell[1], player.cell[2])
                            if player.cell is not None
                            else None
                        ),
                        "visible": sorted(player.visible),
                    }
                )
            return tuple(result)

    @property
    def npc_world(self) -> WorldState:
        return self._npc_world

    @property
    def player_count(self) -> int:
        with self._lock:
            return len(self._players)

    def clear(self) -> None:
        with self._lock:
            self._players.clear()
            self._cells.clear()


__all__ = [
    "DEFAULT_VIEW_DISTANCE_SQ",
    "DISCONNECT_DISTANCE_SQ",
    "HubPlayer",
    "POSITION_SHIFT",
    "WorldHub",
]
