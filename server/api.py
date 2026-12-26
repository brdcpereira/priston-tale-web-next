"""Local HTTP JSON API served by the game process.

The API is a loopback-only control/inspection surface for the running
``PristonServer``.  It shares the live objects (``WorldHub``, registries,
ledgers and storage) with the game loop, so every operation is scheduled on
the same asyncio loop that owns them.

Security: every route except ``GET /api/health`` requires the bearer token
configured for the process (``--api-token``/``PT_API_TOKEN`` or the token
file written next to the data root).  Keep the listener bound to loopback.
"""

from __future__ import annotations

import asyncio
import base64
import binascii
import dataclasses
import hmac
import json
import logging
import secrets
import struct
import time
import urllib.parse
from collections import deque
from pathlib import Path
from typing import Any, Sequence

from .warehouse import (
    add_warehouse_item,
    empty_warehouse,
    parse_warehouse_items,
    remove_warehouse_item,
    set_warehouse_money,
    warehouse_money,
)

LOG = logging.getLogger("priston.api")

MAX_HEADER_SIZE = 64 * 1024
MAX_BODY_SIZE = 1 << 20
REQUEST_TIMEOUT = 15.0
AUDIT_FILES = {
    "drops": "drop_audit.jsonl",
    "recovery": "item_recovery.jsonl",
    "movement": "movement_audit.jsonl",
    "rates": "rate_audit.jsonl",
}


class ApiError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _jsonable(value: Any) -> Any:
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return _jsonable(dataclasses.asdict(value))
    if isinstance(value, dict):
        return {str(key): _jsonable(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set, frozenset)):
        return [_jsonable(item) for item in value]
    if isinstance(value, bytes):
        return base64.b64encode(value).decode("ascii")
    return value


def _position(value: object, name: str = "position") -> tuple[int, int, int]:
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 3
        or any(
            isinstance(item, bool) or not isinstance(item, int)
            for item in value
        )
    ):
        raise ApiError(400, f"{name} must be three integers")
    return (int(value[0]), int(value[1]), int(value[2]))


def _body_int(
    body: dict[str, Any],
    key: str,
    *,
    default: int | None = None,
    required: bool = False,
    minimum: int | None = None,
) -> int | None:
    value = body.get(key, default)
    if value is None:
        if required:
            raise ApiError(400, f"missing {key}")
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise ApiError(400, f"{key} must be an integer")
    if minimum is not None and value < minimum:
        raise ApiError(400, f"{key} must be >= {minimum}")
    return value


def _body_text(
    body: dict[str, Any], key: str, *, required: bool = True
) -> str | None:
    value = body.get(key)
    if value is None:
        if required:
            raise ApiError(400, f"missing {key}")
        return None
    if not isinstance(value, str):
        raise ApiError(400, f"{key} must be a string")
    if required and not value.strip():
        raise ApiError(400, f"{key} must not be empty")
    return value


def _body_bool(
    body: dict[str, Any], key: str, *, default: bool = False
) -> bool:
    value = body.get(key, default)
    if not isinstance(value, bool):
        raise ApiError(400, f"{key} must be a boolean")
    return value


def _read_jsonl_tail(path: Path, limit: int) -> list[dict[str, Any]]:
    if limit <= 0 or not path.is_file():
        return []
    lines: deque[str] = deque(maxlen=limit)
    try:
        with path.open("r", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                if line.strip():
                    lines.append(line)
    except OSError:
        return []
    entries: list[dict[str, Any]] = []
    for line in lines:
        try:
            value = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            entries.append(value)
    return entries


def _npc_payload(npc: object) -> dict[str, Any]:
    return {
        "serial": npc.serial,
        "name": npc.definition.name,
        "monster": npc.definition.monster,
        "model_name": npc.definition.model_name,
        "level": npc.definition.level,
        "position": list(npc.position),
        "angle": list(npc.angle),
        "area": npc.area,
        "state": npc.state,
        "life": npc.life,
        "life_max": npc.definition.life_max,
        "home": list(npc.home) if npc.home is not None else None,
        "global_scope": npc.global_scope,
        "definition": npc.definition.to_dict(),
    }


class GameApi:
    """Minimal asyncio HTTP/1.1 JSON API bound to loopback."""

    def __init__(
        self,
        server: object,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        token: str,
    ) -> None:
        if not token:
            raise ValueError("api token must not be empty")
        self.server = server
        self.host = host
        self.port = port
        self.bound_port = port
        self.token = token
        self._http: asyncio.AbstractServer | None = None

    @property
    def is_serving(self) -> bool:
        return self._http is not None and self._http.is_serving()

    async def start(self) -> asyncio.AbstractServer:
        self._http = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port,
            limit=MAX_HEADER_SIZE,
        )
        sockets = self._http.sockets or []
        if sockets:
            self.bound_port = sockets[0].getsockname()[1]
            self.port = self.bound_port
        LOG.info("API listening on %s:%s", self.host, self.bound_port)
        return self._http

    async def close(self) -> None:
        if self._http is None:
            return
        self._http.close()
        await self._http.wait_closed()
        self._http = None

    # -- HTTP plumbing -----------------------------------------------------

    async def _read_request(
        self, reader: asyncio.StreamReader
    ) -> tuple[str, str, dict[str, str], bytes] | None:
        data = bytearray()
        while b"\r\n\r\n" not in data:
            chunk = await asyncio.wait_for(
                reader.read(4096), timeout=REQUEST_TIMEOUT
            )
            if not chunk:
                return None
            data.extend(chunk)
            if len(data) > MAX_HEADER_SIZE:
                raise ApiError(431, "request headers too large")
        head, _, extra = bytes(data).partition(b"\r\n\r\n")
        lines = head.decode("iso-8859-1").split("\r\n")
        parts = lines[0].split(" ")
        if len(parts) != 3:
            raise ApiError(400, "malformed request line")
        method, target, version = parts
        if not version.startswith("HTTP/1."):
            raise ApiError(400, "unsupported HTTP version")
        if method not in ("GET", "POST", "PUT", "DELETE", "HEAD"):
            raise ApiError(405, "method not allowed")
        headers: dict[str, str] = {}
        for line in lines[1:]:
            if not line:
                continue
            if ":" not in line:
                raise ApiError(400, "malformed header")
            name, value = line.split(":", 1)
            headers[name.strip().lower()] = value.strip()
        if "chunked" in headers.get("transfer-encoding", "").lower():
            raise ApiError(400, "chunked body not supported")
        try:
            length = int(headers.get("content-length", "0") or "0")
        except ValueError:
            raise ApiError(400, "invalid content-length") from None
        if length < 0:
            raise ApiError(400, "invalid content-length")
        if length > MAX_BODY_SIZE:
            raise ApiError(413, "request body too large")
        body = bytearray(extra[:length])
        while len(body) < length:
            chunk = await asyncio.wait_for(
                reader.read(length - len(body)), timeout=REQUEST_TIMEOUT
            )
            if not chunk:
                raise ApiError(400, "truncated request body")
            body.extend(chunk)
        return method, target, headers, bytes(body)

    async def _send_json(
        self, writer: asyncio.StreamWriter, status: int, payload: object
    ) -> None:
        reasons = {
            200: "OK",
            201: "Created",
            400: "Bad Request",
            401: "Unauthorized",
            403: "Forbidden",
            404: "Not Found",
            405: "Method Not Allowed",
            409: "Conflict",
            413: "Payload Too Large",
            415: "Unsupported Media Type",
            431: "Request Header Fields Too Large",
            500: "Internal Server Error",
            502: "Bad Gateway",
            503: "Service Unavailable",
        }
        reason = reasons.get(status, "Error")
        body = json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        ).encode("utf-8")
        head = (
            f"HTTP/1.1 {status} {reason}\r\n"
            "Content-Type: application/json; charset=utf-8\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Cache-Control: no-store\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii")
        writer.write(head + body)
        await writer.drain()

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        try:
            request = await self._read_request(reader)
            if request is None:
                return
            method, target, headers, raw_body = request
            parsed = urllib.parse.urlsplit(target)
            path = parsed.path
            query = urllib.parse.parse_qs(parsed.query)
            if path != "/api/health":
                auth = headers.get("authorization", "")
                expected = f"Bearer {self.token}"
                if not hmac.compare_digest(auth, expected):
                    await self._send_json(
                        writer, 401, {"ok": False, "error": "unauthorized"}
                    )
                    return
            body: dict[str, Any] = {}
            if method in ("POST", "PUT", "DELETE"):
                if raw_body:
                    content_type = (
                        headers.get("content-type", "")
                        .split(";", 1)[0]
                        .strip()
                        .lower()
                    )
                    if content_type != "application/json":
                        await self._send_json(
                            writer,
                            415,
                            {
                                "ok": False,
                                "error": "application/json required",
                            },
                        )
                        return
                    try:
                        decoded = json.loads(raw_body.decode("utf-8"))
                    except (UnicodeDecodeError, json.JSONDecodeError):
                        await self._send_json(
                            writer, 400, {"ok": False, "error": "invalid json"}
                        )
                        return
                    if not isinstance(decoded, dict):
                        await self._send_json(
                            writer,
                            400,
                            {
                                "ok": False,
                                "error": "invalid json object",
                            },
                        )
                        return
                    body = decoded
            status, payload = await self._dispatch(
                method, path, query, body
            )
            if method == "HEAD":
                payload = {}
            await self._send_json(writer, status, payload)
        except ApiError as exc:
            await self._send_json(
                writer,
                exc.status,
                {"ok": False, "error": exc.message},
            )
        except (asyncio.TimeoutError, ConnectionError, OSError):
            pass
        except Exception:  # noqa: BLE001 - never crash the game loop
            LOG.exception("API request failed")
            try:
                await self._send_json(
                    writer,
                    500,
                    {"ok": False, "error": "internal server error"},
                )
            except (ConnectionError, OSError):
                pass
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass

    # -- routing -----------------------------------------------------------

    async def _dispatch(
        self,
        method: str,
        path: str,
        query: dict[str, list[str]],
        body: dict[str, Any],
    ) -> tuple[int, dict[str, Any]]:
        if not path.startswith("/api/"):
            raise ApiError(404, "not found")
        raw_segments = [part for part in path.split("/") if part]
        segments = [urllib.parse.unquote(part) for part in raw_segments]
        if any(
            not part or part in (".", "..") or "/" in part or "\\" in part
            or "\x00" in part
            for part in segments
        ):
            raise ApiError(400, "invalid path")
        if method == "HEAD":
            method = "GET"
        route = tuple(segments[1:])  # drop "api"
        handler = self._match(method, route)
        if handler is None:
            raise ApiError(404, "not found")
        result = await handler(route, query, body)
        if isinstance(result, tuple):
            return result
        return 200, result

    def _match(self, method: str, route: tuple[str, ...]):
        name = method
        length = len(route)
        if length == 0:
            return None
        first = route[0]
        if name == "GET":
            if first == "health" and length == 1:
                return self._health
            if first == "status" and length == 1:
                return self._status
            if first == "config" and length == 1:
                return self._config
            if first == "world":
                if length == 1:
                    return self._world
                if length == 2 and route[1] == "catalog":
                    return self._world_catalog
                if length == 2 and route[1] == "npcs":
                    return self._world_npcs
                if length == 2 and route[1] == "maps":
                    return self._world_maps
                if length == 3 and route[1] == "npcs":
                    return self._world_npc
                if length == 4 and route[1] == "npcs":
                    if route[3] == "shop":
                        return self._npc_shop
                    if route[3] == "quests":
                        return self._npc_quests
                    if route[3] == "warehouse":
                        return self._npc_warehouse
            if first == "preview":
                if length == 2 and route[1] == "players":
                    return self._preview_players
                if length == 3 and route[1] == "players":
                    return self._preview_player
                if length == 2 and route[1] == "events":
                    return self._preview_events
                if length == 3 and route[1] == "trail":
                    return self._preview_trail
            if first == "players":
                if length == 1:
                    return self._players
                if length == 2:
                    return self._player
            if first == "ground" and length == 1:
                return self._ground
            if first == "parties" and length == 1:
                return self._parties
            if first == "trades" and length == 1:
                return self._trades
            if first == "clans" and length == 1:
                return self._clans
            if first == "accounts":
                if length == 1:
                    return self._accounts
                if length == 2:
                    return self._account
                if length == 3 and route[2] == "characters":
                    return self._account_characters
                if length == 5 and route[2] == "characters" and route[4] == "record":
                    return self._account_record
            if first == "characters" and length >= 2:
                if length == 2:
                    return self._character
                if length == 3 and route[2] in (
                    "currency",
                    "warehouse",
                    "quests",
                    "prestige",
                    "force-orb",
                    "skills",
                    "sheet",
                    "status",
                    "buffs",
                ):
                    return self._character_part
            if first == "skills" and length == 1 and name == "GET":
                return self._skills_catalog
            if first == "audits":
                if length == 1:
                    return self._audits
                if length == 2:
                    return self._audit
            if first == "ledgers":
                if length == 2 and route[1] in ("drops", "recovery", "force-orbs"):
                    return self._ledger
            if first == "admin" and length == 2 and route[1] == "policy":
                return self._admin_policy
        elif name == "POST":
            if first == "world" and length == 2:
                if route[1] == "spawn":
                    return self._world_spawn
                if route[1] == "damage":
                    return self._world_damage
                if route[1] == "respawn":
                    return self._world_respawn
                if route[1] == "tick":
                    return self._world_tick
                if route[1] == "clear":
                    return self._world_clear
                if route[1] == "activate":
                    return self._world_activate
            if first == "players" and length == 3:
                if route[2] == "message":
                    return self._player_message
                if route[2] == "kick":
                    return self._player_kick
            if first == "broadcast" and length == 1:
                return self._broadcast
            if first == "accounts":
                if length == 1:
                    return self._account_create
                if length == 3 and route[2] == "characters":
                    return self._character_create
            if first == "characters" and length == 4:
                if route[2] == "shop" and route[3] == "buy":
                    return self._shop_buy
                if route[2] == "shop" and route[3] == "sell":
                    return self._shop_sell
                if route[2] == "warehouse" and route[3] == "deposit":
                    return self._warehouse_deposit
                if route[2] == "warehouse" and route[3] == "withdraw":
                    return self._warehouse_withdraw
                if route[2] == "warehouse" and route[3] == "money":
                    return self._warehouse_money
                if route[2] == "items" and route[3] == "use":
                    return self._item_use
                if route[2] == "skills" and route[3] == "learn":
                    return self._skill_learn
                if route[2] == "skills" and route[3] == "use":
                    return self._skill_use
                if route[2] == "quests" and route[3] == "accept":
                    return self._quest_accept
                if route[2] == "quests" and route[3] == "abandon":
                    return self._quest_abandon
                if route[2] == "status" and route[3] == "allocate":
                    return self._status_allocate
            if (
                first == "characters"
                and length == 5
                and route[2] == "buffs"
            ):
                return self._character_buff_toggle
            if first == "admin" and length == 2 and route[1] == "command":
                return self._admin_command
            if first == "parties" and length == 2 and route[1] in (
                "invite",
                "accept",
                "leave",
                "kick",
                "transfer",
                "chat",
            ):
                return self._party_action
            if first == "trades" and length == 2 and route[1] in (
                "request",
                "accept",
                "confirm",
                "cancel",
            ):
                return self._trade_action
        elif name == "PUT":
            if first == "accounts" and length == 5 and route[2] == "characters" and route[4] == "record":
                return self._record_save
        elif name == "DELETE":
            if first == "world" and length == 3 and route[1] == "npcs":
                return self._world_despawn
            if first == "ground" and length == 2:
                return self._ground_remove
            if first == "accounts" and length == 4 and route[2] == "characters":
                return self._character_delete
        return None

    # -- basic info --------------------------------------------------------

    async def _health(self, route, query, body):
        return 200, {"ok": True, "time": int(time.time())}

    async def _status(self, route, query, body):
        server = self.server
        hub = server.world_hub
        players = hub.players()
        npcs = hub.npc_world.snapshot()
        areas = sorted({int(player["area"]) for player in players})
        return 200, {
            "ok": True,
            "time": int(time.time()),
            "host": server.host,
            "port": server.bound_port,
            "bridge_port": server.bridge_bound_port,
            "api_port": self.bound_port,
            "connections": server.connections,
            "max_users": server.max_users,
            "players": len(players),
            "areas": areas,
            "npcs": len(npcs),
            "monsters": sum(1 for npc in npcs if npc.definition.monster),
            "catalog": len(hub.npc_world.catalog),
            "data_root": str(server.storage.data_root),
            "started_at": getattr(server, "started_at", None),
            "world_tick": server.tick_interval,
        }

    async def _config(self, route, query, body):
        return 200, {"ok": True, "config": _jsonable(self.server.config)}

    # -- world -------------------------------------------------------------

    def _pending_respawns_payload(self) -> list[dict[str, Any]]:
        world = self.server.world_hub.npc_world
        return [
            {
                "serial": item.serial,
                "name": item.definition.name,
                "position": list(item.position),
                "angle": list(item.angle),
                "area": item.area,
                "state": item.state,
                "respawn_at": item.respawn_at,
                "global_scope": item.global_scope,
            }
            for item in world.pending_respawns()
        ]

    async def _world(self, route, query, body):
        world = self.server.world_hub.npc_world
        return 200, {
            "ok": True,
            "catalog": [item.to_dict() for item in world.catalog],
            "npcs": [_npc_payload(npc) for npc in world.snapshot()],
            "pending_respawns": self._pending_respawns_payload(),
        }

    async def _world_catalog(self, route, query, body):
        world = self.server.world_hub.npc_world
        return 200, {
            "ok": True,
            "catalog": [item.to_dict() for item in world.catalog],
        }

    async def _world_npcs(self, route, query, body):
        world = self.server.world_hub.npc_world
        return 200, {
            "ok": True,
            "npcs": [_npc_payload(npc) for npc in world.snapshot()],
            "pending_respawns": self._pending_respawns_payload(),
        }

    async def _world_maps(self, route, query, body):
        from .field_map import field_name

        world = self.server.world_hub.npc_world
        maps: dict[int, dict[str, Any]] = {}

        def entry(area: int) -> dict[str, Any]:
            bucket = maps.setdefault(
                area,
                {
                    "area": area,
                    "name": field_name(area) or f"area-{area}",
                    "catalog_npcs": 0,
                    "catalog_monsters": 0,
                    "live_npcs": 0,
                    "live_monsters": 0,
                    "min_x": None,
                    "max_x": None,
                    "min_z": None,
                    "max_z": None,
                },
            )
            return bucket

        def bounds(bucket: dict[str, Any], position: tuple[int, int, int]):
            x, _y, z = position
            for key, value in (("min_x", x), ("max_x", x), ("min_z", z), ("max_z", z)):
                current = bucket[key]
                if current is None:
                    bucket[key] = value
                elif key.startswith("min"):
                    bucket[key] = min(current, value)
                else:
                    bucket[key] = max(current, value)

        for definition in world.catalog:
            bucket = entry(int(definition.area or 0))
            if definition.monster:
                bucket["catalog_monsters"] += 1
            else:
                bucket["catalog_npcs"] += 1
            if definition.fixed_position:
                bounds(bucket, definition.spawn_offset)
        for npc in world.snapshot():
            bucket = entry(int(npc.area or 0))
            if npc.definition.monster:
                bucket["live_monsters"] += 1
            else:
                bucket["live_npcs"] += 1
            bounds(bucket, npc.position)
        result = []
        for area in sorted(maps):
            bucket = maps[area]
            if bucket["min_x"] is not None:
                bucket["center"] = [
                    (bucket["min_x"] + bucket["max_x"]) // 2,
                    0,
                    (bucket["min_z"] + bucket["max_z"]) // 2,
                ]
            result.append(bucket)
        return 200, {"ok": True, "maps": result}

    async def _skills_catalog(self, route, query, body):
        from .skills import SKILL_REGISTRY

        entries = [
            {
                "code": definition.code,
                "name": definition.name,
                "tier": definition.tier,
                "level_required": definition.level_required,
                "sp_cost": definition.sp_cost,
                "cooldown_seconds": definition.cooldown_seconds,
                "max_rank": definition.max_rank,
                "damage_multiplier": definition.damage_multiplier,
                "description": definition.description,
            }
            for definition in sorted(
                SKILL_REGISTRY.values(), key=lambda item: item.code
            )
        ]
        return 200, {"ok": True, "skills": entries}

    async def _world_npc(self, route, query, body):
        serial = self._route_serial(route[2], "serial")
        npc = self.server.world_hub.npc_world.get(serial)
        if npc is None:
            raise ApiError(404, "npc not found")
        return 200, {"ok": True, "npc": _npc_payload(npc)}

    def _route_serial(self, text: str, name: str = "serial") -> int:
        try:
            value = int(text, 0)
        except ValueError:
            raise ApiError(400, f"{name} must be an integer") from None
        if not 0 < value <= 0xFFFFFFFF:
            raise ApiError(400, f"{name} out of range")
        return value

    def _shop_item_payload(self, code: int) -> dict[str, Any]:
        requirement = self.server.item_requirements.get(code)
        payload: dict[str, Any] = {
            "code": code,
            "code_hex": f"0x{code & 0xFFFFFFFF:08x}",
            "available": requirement is not None,
        }
        if requirement is not None:
            payload.update(
                {
                    "code_name": requirement.code_name,
                    "name": requirement.name or requirement.code_name,
                    "price": requirement.price,
                    "weight": requirement.weight,
                    "level": requirement.level,
                    "strength": requirement.strength,
                    "spirit": requirement.spirit,
                    "talent": requirement.talent,
                    "dexterity": requirement.dexterity,
                    "health": requirement.health,
                    "life_restore": requirement.life_restore,
                    "mana_restore": requirement.mana_restore,
                    "stamina_restore": requirement.stamina_restore,
                }
            )
        return payload

    async def _npc_shop(self, route, query, body):
        serial = self._route_serial(route[2])
        npc = self.server.world_hub.npc_world.get(serial)
        if npc is None:
            raise ApiError(404, "npc not found")
        if npc.definition.monster:
            raise ApiError(400, "monsters have no shop")
        return 200, {
            "ok": True,
            "npc": {
                "serial": npc.serial,
                "name": npc.definition.name,
                "position": list(npc.position),
                "warehouse": npc.definition.warehouse,
            },
            "items": [
                self._shop_item_payload(code)
                for code in npc.definition.shop_items
            ],
        }

    @staticmethod
    def _quest_payload(quest: object, progress: tuple[int, int] | None = None):
        payload = {
            "quest_id": quest.quest_id,
            "title": quest.title,
            "description": quest.description,
            "giver": quest.giver,
            "target_npc": quest.target_npc,
            "required_item": quest.required_item,
            "required_quest": quest.required_quest,
            "kill_target": quest.kill_target,
            "kill_count": quest.kill_count,
            "reward_money": quest.reward_money,
            "reward_item": quest.reward_item,
            "reward_life": quest.reward_life,
            "reward_mana": quest.reward_mana,
            "reward_stamina": quest.reward_stamina,
        }
        if progress is not None:
            payload["progress"] = list(progress)
        return payload

    def _quest_log(self, character: str | None):
        from .quest import QuestLog

        log = QuestLog()
        if character:
            state = self.server.storage.load_quest_state(character)
            if state is not None:
                log.load_state(state)
        return log

    async def _npc_quests(self, route, query, body):
        serial = self._route_serial(route[2])
        npc = self.server.world_hub.npc_world.get(serial)
        if npc is None:
            raise ApiError(404, "npc not found")
        if npc.definition.monster:
            raise ApiError(400, "monsters have no quests")
        character = query.get("character", [""])[0].strip() or None
        if character is not None:
            from .storage import validate_character_name

            if not validate_character_name(character):
                raise ApiError(400, "invalid character name")
        log = self._quest_log(character)
        offers = [
            self._quest_payload(quest)
            for quest in log.available(npc.definition.name)
        ]
        active = [
            self._quest_payload(
                quest, progress=log.progress(quest.quest_id)
            )
            for quest in log.active_quests()
        ]
        return 200, {
            "ok": True,
            "npc": {
                "serial": npc.serial,
                "name": npc.definition.name,
                "position": list(npc.position),
                "warehouse": npc.definition.warehouse,
            },
            "character": character,
            "offers": offers,
            "active": active,
        }

    async def _shop_buy(self, route, query, body):
        from . import protocol as proto
        from .inventory import item_category
        from .item_info import item_info_from_requirement

        name = route[1]
        from .storage import validate_character_name

        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        record = self.server.storage.load_named_record(name)
        if record is None:
            raise ApiError(404, "character not found")
        serial = _body_int(body, "serial", required=True, minimum=1)
        item_code = _body_int(body, "item_code", required=True, minimum=1)
        count = _body_int(body, "count", default=1, minimum=1) or 1
        assert serial is not None and item_code is not None
        npc = self.server.world_hub.npc_world.get(serial)
        if npc is None or npc.definition.monster:
            raise ApiError(404, "merchant not found")
        if item_code not in npc.definition.shop_items:
            raise ApiError(400, "item is not sold by this merchant")
        requirement = self.server.item_requirements.get(item_code)
        if requirement is None:
            raise ApiError(400, "item has no OpenItem data")
        potion = item_category(item_code) == "potion"
        if not potion and count != 1:
            raise ApiError(400, "equipment can only be bought one at a time")
        try:
            header = proto.parse_record_header(record)
            items = proto.parse_record_items(record)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        attrs = {
            "strength": header.strength,
            "spirit": header.spirit,
            "talent": header.talent,
            "dexterity": header.dexterity,
            "health": header.health,
        }
        issues = self.server.item_requirements.check(
            item_code, header.level, header.job_code, attrs
        )
        if issues:
            raise ApiError(400, "requirements not met: " + ", ".join(issues))
        if potion and header.potion_space > 0:
            owned = sum(
                item.item_count for item in items if item.code == item_code
            )
            if owned + count > header.potion_space:
                raise ApiError(400, "potion space exceeded")
        total = requirement.price * count
        if total > header.money:
            raise ApiError(400, "not enough money")
        added_weight = requirement.weight * count
        if (
            header.weight_max > 0
            and header.weight + added_weight > header.weight_max
        ):
            raise ApiError(400, "overweight")
        head = secrets.randbits(30) | 1
        info = item_info_from_requirement(requirement, head=head)
        info_bytes = info.to_bytes()
        checksum = struct.unpack_from("<I", info_bytes, 16)[0]
        record_item = proto.RecordItem(
            item_count=count,
            x=0,
            y=0,
            position=0,
            info=info_bytes,
            code=item_code,
            head=head,
            checksum=checksum,
            price=requirement.price,
            weight=requirement.weight,
            name=requirement.name or requirement.code_name,
        )
        try:
            updated = proto.append_record_item(record, record_item)
        except (proto.ProtocolError, ValueError) as exc:
            raise ApiError(400, str(exc)) from None
        payload = bytearray(updated)
        new_money = header.money - total
        new_weight = header.weight + added_weight
        struct.pack_into("<i", payload, proto.CHAR_MONEY_OFFSET, new_money)
        struct.pack_into(
            "<2H",
            payload,
            proto.CHAR_WEIGHT_OFFSET,
            new_weight & 0xFFFF,
            header.weight_max & 0xFFFF,
        )
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_record(name, bytes(payload)):
            raise ApiError(500, "could not save character record")
        synced = self.server.world_hub.sync_character_money_weight(
            name,
            money=new_money,
            weight=new_weight,
            weight_max=header.weight_max,
        )
        if synced:
            self._notify_online_character(
                name,
                f"Compra no painel: {count}x {requirement.name or requirement.code_name}; "
                "relogue para ver o item no cliente 3D.",
            )
        return 201, {
            "ok": True,
            "character": name,
            "npc": npc.definition.name,
            "item": {
                "code": item_code,
                "name": requirement.name or requirement.code_name,
                "count": count,
                "unit_price": requirement.price,
                "total": total,
                "weight": added_weight,
            },
            "money": new_money,
            "weight": new_weight,
            "weight_max": header.weight_max,
            "live_synced": synced,
        }

    def _record_warehouse(self, name: str) -> bytes:
        return (
            self.server.storage.load_warehouse(name)
            or empty_warehouse()
        )

    @staticmethod
    def _warehouse_payload(data: bytes) -> dict[str, Any]:
        return {
            "money": warehouse_money(data),
            "items": [
                {
                    "index": item.index,
                    "code": item.code,
                    "name": item.name,
                    "head": item.head,
                    "checksum": item.checksum,
                    "weight": item.weight,
                    "price": item.price,
                }
                for item in parse_warehouse_items(data)
            ],
        }

    def _require_warehouse_npc(self, serial: int):
        npc = self.server.world_hub.npc_world.get(serial)
        if npc is None or npc.definition.monster:
            raise ApiError(404, "warehouse NPC not found")
        if not npc.definition.warehouse:
            raise ApiError(400, "this NPC has no warehouse")
        return npc

    async def _npc_warehouse(self, route, query, body):
        serial = self._route_serial(route[2])
        npc = self._require_warehouse_npc(serial)
        character = query.get("character", [""])[0].strip()
        from .storage import validate_character_name

        if not character or not validate_character_name(character):
            raise ApiError(400, "invalid character name")
        data = self._record_warehouse(character)
        return 200, {
            "ok": True,
            "npc": {
                "serial": npc.serial,
                "name": npc.definition.name,
                "position": list(npc.position),
            },
            "character": character,
            "warehouse": self._warehouse_payload(data),
        }

    async def _shop_sell(self, route, query, body):
        from . import protocol as proto
        from .inventory import item_category
        from .item_info import sell_price
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        record = self.server.storage.load_named_record(name)
        if record is None:
            raise ApiError(404, "character not found")
        serial = _body_int(body, "serial", required=True, minimum=1)
        item_code = _body_int(body, "item_code", required=True, minimum=1)
        item_index = _body_int(body, "item_index")
        assert serial is not None and item_code is not None
        npc = self.server.world_hub.npc_world.get(serial)
        if npc is None or npc.definition.monster:
            raise ApiError(404, "merchant not found")
        if item_category(item_code) in ("potion", "quest", "money"):
            raise ApiError(400, "this item category cannot be sold")
        try:
            header = proto.parse_record_header(record)
            items = proto.parse_record_items(record)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        selected_index = None
        for index, item in enumerate(items):
            if item.code != item_code:
                continue
            if item_index is not None and index != item_index:
                continue
            selected_index = index
            break
        if selected_index is None:
            raise ApiError(400, "item not owned")
        item = items[selected_index]
        requirement = self.server.item_requirements.get(item_code)
        if requirement is None:
            raise ApiError(400, "item has no OpenItem data")
        price = sell_price(requirement.price, 0, 0)
        new_items = list(items)
        del new_items[selected_index]
        try:
            updated = proto.replace_record_items(record, new_items)
        except (proto.ProtocolError, ValueError) as exc:
            raise ApiError(400, str(exc)) from None
        payload = bytearray(updated)
        new_money = header.money + price
        removed_weight = (
            1 if item_category(item_code) == "potion" else max(0, item.weight)
        )
        new_weight = max(0, header.weight - removed_weight)
        struct.pack_into("<i", payload, proto.CHAR_MONEY_OFFSET, new_money)
        struct.pack_into(
            "<2H",
            payload,
            proto.CHAR_WEIGHT_OFFSET,
            new_weight & 0xFFFF,
            header.weight_max & 0xFFFF,
        )
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_record(name, bytes(payload)):
            raise ApiError(500, "could not save character record")
        synced = self.server.world_hub.sync_character_money_weight(
            name,
            money=new_money,
            weight=new_weight,
            weight_max=header.weight_max,
        )
        if synced:
            self._notify_online_character(
                name,
                f"Venda no painel: {item.name or requirement.name}; "
                "relogue para atualizar o inventário no cliente 3D.",
            )
        return 200, {
            "ok": True,
            "character": name,
            "npc": npc.definition.name,
            "item": {
                "code": item_code,
                "name": item.name or requirement.name,
                "price": price,
            },
            "money": new_money,
            "weight": new_weight,
            "live_synced": synced,
        }

    async def _warehouse_deposit(self, route, query, body):
        from . import protocol as proto
        from .inventory import item_category
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        record = self.server.storage.load_named_record(name)
        if record is None:
            raise ApiError(404, "character not found")
        serial = _body_int(body, "serial", required=True, minimum=1)
        item_index = _body_int(body, "item_index", required=True, minimum=0)
        assert serial is not None and item_index is not None
        npc = self._require_warehouse_npc(serial)
        try:
            header = proto.parse_record_header(record)
            items = proto.parse_record_items(record)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        if item_index >= len(items):
            raise ApiError(404, "inventory item not found")
        item = items[item_index]
        requirement = self.server.item_requirements.get(item.code)
        item_name = item.name or (
            requirement.name if requirement is not None else ""
        )
        old_warehouse = self._record_warehouse(name)
        added = add_warehouse_item(
            old_warehouse,
            code=item.code,
            head=item.head,
            checksum=item.checksum,
            name=item_name,
            weight=item.weight,
            price=item.price,
        )
        if added is None:
            raise ApiError(400, "warehouse is full")
        new_warehouse, slot_index = added
        new_items = list(items)
        if item.item_count > 1:
            new_items[item_index] = dataclasses.replace(
                item, item_count=item.item_count - 1
            )
        else:
            del new_items[item_index]
        try:
            updated = proto.replace_record_items(record, new_items)
        except (proto.ProtocolError, ValueError) as exc:
            raise ApiError(400, str(exc)) from None
        payload = bytearray(updated)
        removed_weight = (
            1 if item_category(item.code) == "potion" else max(0, item.weight)
        )
        new_weight = max(0, header.weight - removed_weight)
        struct.pack_into(
            "<2H",
            payload,
            proto.CHAR_WEIGHT_OFFSET,
            new_weight & 0xFFFF,
            header.weight_max & 0xFFFF,
        )
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_warehouse(name, new_warehouse):
            raise ApiError(500, "could not save warehouse")
        if not self.server.storage.save_record(name, bytes(payload)):
            self.server.storage.save_warehouse(name, old_warehouse)
            raise ApiError(500, "could not save character record")
        synced = self.server.world_hub.sync_character_money_weight(
            name,
            money=header.money,
            weight=new_weight,
            weight_max=header.weight_max,
        )
        if synced:
            self._notify_online_character(
                name,
                f"Item depositado no baú pelo painel ({item_name}); "
                "relogue para atualizar o inventário no cliente 3D.",
            )
        return 200, {
            "ok": True,
            "character": name,
            "npc": npc.definition.name,
            "slot_index": slot_index,
            "warehouse": self._warehouse_payload(new_warehouse),
            "weight": new_weight,
            "live_synced": synced,
        }

    async def _warehouse_withdraw(self, route, query, body):
        from . import protocol as proto
        from .inventory import item_category
        from .item_info import item_info_from_requirement
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        record = self.server.storage.load_named_record(name)
        if record is None:
            raise ApiError(404, "character not found")
        serial = _body_int(body, "serial", required=True, minimum=1)
        slot_index = _body_int(body, "slot_index", required=True, minimum=0)
        assert serial is not None and slot_index is not None
        npc = self._require_warehouse_npc(serial)
        try:
            header = proto.parse_record_header(record)
            items = proto.parse_record_items(record)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        old_warehouse = self._record_warehouse(name)
        removed = remove_warehouse_item(old_warehouse, slot_index)
        if removed is None:
            raise ApiError(404, "warehouse slot not found")
        new_warehouse, stored_item = removed
        requirement = self.server.item_requirements.get(stored_item.code)
        if requirement is None:
            raise ApiError(400, "item has no OpenItem data")
        added_weight = (
            1
            if item_category(stored_item.code) == "potion"
            else max(0, stored_item.weight or requirement.weight)
        )
        if (
            header.weight_max > 0
            and header.weight + added_weight > header.weight_max
        ):
            raise ApiError(400, "overweight")
        head = stored_item.head or (secrets.randbits(30) | 1)
        info = item_info_from_requirement(requirement, head=head)
        info_bytes = info.to_bytes()
        checksum = struct.unpack_from("<I", info_bytes, 16)[0]
        record_item = proto.RecordItem(
            item_count=1,
            x=0,
            y=0,
            position=0,
            info=info_bytes,
            code=stored_item.code,
            head=head,
            checksum=checksum,
            price=requirement.price,
            weight=requirement.weight,
            name=requirement.name or requirement.code_name,
        )
        try:
            updated = proto.replace_record_items(
                record, list(items) + [record_item]
            )
        except (proto.ProtocolError, ValueError) as exc:
            raise ApiError(400, str(exc)) from None
        payload = bytearray(updated)
        new_weight = header.weight + added_weight
        struct.pack_into(
            "<2H",
            payload,
            proto.CHAR_WEIGHT_OFFSET,
            new_weight & 0xFFFF,
            header.weight_max & 0xFFFF,
        )
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_warehouse(name, new_warehouse):
            raise ApiError(500, "could not save warehouse")
        if not self.server.storage.save_record(name, bytes(payload)):
            self.server.storage.save_warehouse(name, old_warehouse)
            raise ApiError(500, "could not save character record")
        synced = self.server.world_hub.sync_character_money_weight(
            name,
            money=header.money,
            weight=new_weight,
            weight_max=header.weight_max,
        )
        if synced:
            self._notify_online_character(
                name,
                f"Item retirado do baú pelo painel ({record_item.name}); "
                "relogue para atualizar o inventário no cliente 3D.",
            )
        return 200, {
            "ok": True,
            "character": name,
            "npc": npc.definition.name,
            "item": {
                "code": record_item.code,
                "name": record_item.name,
                "head": head,
                "checksum": checksum,
            },
            "warehouse": self._warehouse_payload(new_warehouse),
            "weight": new_weight,
            "live_synced": synced,
        }

    async def _warehouse_money(self, route, query, body):
        from . import protocol as proto
        from .currency import CURRENCY_UNIT
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        record = self.server.storage.load_named_record(name)
        if record is None:
            raise ApiError(404, "character not found")
        serial = _body_int(body, "serial", required=True, minimum=1)
        amount = _body_int(body, "amount", required=True, minimum=1)
        action = _body_text(body, "action", required=False) or "deposit"
        action = action.casefold()
        assert serial is not None and amount is not None
        if action not in ("deposit", "withdraw"):
            raise ApiError(400, "action must be deposit or withdraw")
        npc = self._require_warehouse_npc(serial)
        try:
            header = proto.parse_record_header(record)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        old_warehouse = self._record_warehouse(name)
        stored_money = warehouse_money(old_warehouse)
        if action == "deposit":
            if header.money < amount:
                raise ApiError(400, "not enough money")
            if stored_money + amount > CURRENCY_UNIT:
                raise ApiError(400, "warehouse money limit reached")
            new_money = header.money - amount
            new_stored = stored_money + amount
        else:
            if stored_money < amount:
                raise ApiError(400, "not enough warehouse money")
            if header.money + amount > CURRENCY_UNIT:
                raise ApiError(400, "money limit reached")
            new_money = header.money + amount
            new_stored = stored_money - amount
        new_warehouse = set_warehouse_money(old_warehouse, new_stored)
        payload = bytearray(record)
        struct.pack_into("<i", payload, proto.CHAR_MONEY_OFFSET, new_money)
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_warehouse(name, new_warehouse):
            raise ApiError(500, "could not save warehouse")
        if not self.server.storage.save_record(name, bytes(payload)):
            self.server.storage.save_warehouse(name, old_warehouse)
            raise ApiError(500, "could not save character record")
        synced = self.server.world_hub.sync_character_money_weight(
            name,
            money=new_money,
            weight=header.weight,
            weight_max=header.weight_max,
        )
        if synced:
            self._notify_online_character(
                name,
                f"Baú atualizado pelo painel ({action} {amount}); "
                "relogue para atualizar o dinheiro no cliente 3D.",
            )
        return 200, {
            "ok": True,
            "character": name,
            "npc": npc.definition.name,
            "action": action,
            "amount": amount,
            "money": new_money,
            "warehouse": self._warehouse_payload(new_warehouse),
            "live_synced": synced,
        }

    async def _item_use(self, route, query, body):
        from . import protocol as proto
        from .inventory import item_category
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        record = self.server.storage.load_named_record(name)
        if record is None:
            raise ApiError(404, "character not found")
        item_index = _body_int(body, "item_index", minimum=0)
        item_code = _body_int(body, "item_code", minimum=1)
        if item_index is None and item_code is None:
            raise ApiError(400, "missing item_index or item_code")
        try:
            header = proto.parse_record_header(record)
            items = proto.parse_record_items(record)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        if item_index is not None:
            if item_index >= len(items):
                raise ApiError(404, "inventory item not found")
            item = items[item_index]
            if item_code is not None and item.code != item_code:
                raise ApiError(400, "item_code does not match item_index")
        else:
            assert item_code is not None
            found = next(
                (
                    (index, item)
                    for index, item in enumerate(items)
                    if item.code == item_code
                ),
                None,
            )
            if found is None:
                raise ApiError(404, "inventory item not found")
            item_index, item = found
        if item_category(item.code) != "potion":
            raise ApiError(400, "item is not a potion")
        requirement = self.server.item_requirements.get(item.code)
        if requirement is None:
            raise ApiError(400, "item has no OpenItem data")
        if not (
            requirement.life_restore
            or requirement.mana_restore
            or requirement.stamina_restore
        ):
            raise ApiError(400, "potion has no restore effect")
        new_items = list(items)
        remaining = item.item_count - 1
        if remaining > 0:
            new_items[item_index] = dataclasses.replace(item, item_count=remaining)
        else:
            del new_items[item_index]
            remaining = 0
        try:
            updated = proto.replace_record_items(record, new_items)
        except (proto.ProtocolError, ValueError) as exc:
            raise ApiError(400, str(exc)) from None
        payload = bytearray(updated)
        life = header.life
        mana = header.mana
        stamina = header.stamina
        if requirement.life_restore > 0 and header.life_max > 0:
            life = min(header.life_max, header.life + requirement.life_restore)
        if requirement.mana_restore > 0 and header.mana_max > 0:
            mana = min(header.mana_max, header.mana + requirement.mana_restore)
        if requirement.stamina_restore > 0 and header.stamina_max > 0:
            stamina = min(
                header.stamina_max, header.stamina + requirement.stamina_restore
            )
        restored = {
            "life": max(0, life - header.life),
            "mana": max(0, mana - header.mana),
            "stamina": max(0, stamina - header.stamina),
        }
        vital_max = 0x7FFF
        struct.pack_into(
            "<2h",
            payload,
            proto.CHAR_LIFE_OFFSET,
            max(0, min(vital_max, life)),
            max(0, min(vital_max, header.life_max)),
        )
        struct.pack_into(
            "<2h",
            payload,
            proto.CHAR_MANA_OFFSET,
            max(0, min(vital_max, mana)),
            max(0, min(vital_max, header.mana_max)),
        )
        struct.pack_into(
            "<2h",
            payload,
            proto.CHAR_STAMINA_OFFSET,
            max(0, min(vital_max, stamina)),
            max(0, min(vital_max, header.stamina_max)),
        )
        new_weight = max(0, header.weight - 1)
        struct.pack_into(
            "<2H",
            payload,
            proto.CHAR_WEIGHT_OFFSET,
            new_weight & 0xFFFF,
            header.weight_max & 0xFFFF,
        )
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_record(name, bytes(payload)):
            raise ApiError(500, "could not save character record")
        synced = self.server.world_hub.sync_character_vitals(
            name,
            life=life,
            life_max=header.life_max,
            mana=mana,
            mana_max=header.mana_max,
            stamina=stamina,
            stamina_max=header.stamina_max,
            weight=new_weight,
            weight_max=header.weight_max,
        )
        if synced:
            self._notify_online_character(
                name,
                f"Potion used via panel ({item.name or requirement.name}); "
                "relogue se o cliente 3D ainda mostrar os vitais antigos.",
            )
        return 200, {
            "ok": True,
            "character": name,
            "item_index": item_index,
            "item": {
                "code": item.code,
                "name": item.name or requirement.name,
                "remaining": remaining,
            },
            "restored": restored,
            "vitals": {
                "life": life,
                "life_max": header.life_max,
                "mana": mana,
                "mana_max": header.mana_max,
                "stamina": stamina,
                "stamina_max": header.stamina_max,
                "weight": new_weight,
                "weight_max": header.weight_max,
            },
            "live_synced": synced,
        }

    async def _skill_learn(self, route, query, body):
        from . import protocol as proto
        from .skills import get_skill
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        raw = self.server.storage.load_named_record(name)
        if raw is None:
            raise ApiError(404, "character not found")
        code = _body_int(body, "code", required=True, minimum=1)
        assert code is not None
        definition = get_skill(code)
        if definition is None:
            raise ApiError(404, "skill not found")
        try:
            header = proto.parse_record_header(raw)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        level_quest_log = 0
        if len(raw) >= proto.SAVE_LEVEL_QUEST_LOG_OFFSET + 4:
            level_quest_log = struct.unpack_from(
                "<I", raw, proto.SAVE_LEVEL_QUEST_LOG_OFFSET
            )[0]
        ledger = self.server.skill_ledger_store.get_or_create(name)
        ledger.top_up_level_budget(header.level, level_quest_log)
        rank = ledger.skill_rank(code)
        if rank >= definition.max_rank:
            raise ApiError(400, "skill already at max rank")
        if header.level < definition.level_required:
            raise ApiError(
                400,
                f"level {header.level} below required {definition.level_required}",
            )
        if not ledger.can_learn(code, header.level):
            available = (
                ledger.tier5_points_available()
                if definition.tier >= 5
                else ledger.skill_points_available()
            )
            raise ApiError(
                400,
                f"not enough skill points (need {definition.sp_cost}, have {available})",
            )
        if not ledger.learn(code, header.level):
            raise ApiError(400, "cannot learn skill")
        self.server.skill_ledger_store.save(ledger)
        return 200, {
            "ok": True,
            "character": name,
            "skill": {
                "code": definition.code,
                "name": definition.name,
                "tier": definition.tier,
                "rank": ledger.skill_rank(code),
                "max_rank": definition.max_rank,
                "sp_cost": definition.sp_cost,
                "damage_multiplier": definition.damage_multiplier,
            },
            "skills": ledger.to_dict(),
        }

    async def _skill_use(self, route, query, body):
        from . import protocol as proto
        from .skills import get_skill
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        raw = self.server.storage.load_named_record(name)
        if raw is None:
            raise ApiError(404, "character not found")
        code = _body_int(body, "code", required=True, minimum=1)
        assert code is not None
        definition = get_skill(code)
        if definition is None:
            raise ApiError(404, "skill not found")
        ledger = self.server.skill_ledger_store.get(name)
        if ledger is None or ledger.skill_rank(code) <= 0:
            raise ApiError(400, "skill not learned")
        now = _body_int(body, "now")
        if now is None:
            now = self._now()
        instance = ledger.get_skill(code)
        assert instance is not None
        if not instance.can_use(now):
            remaining = max(
                1,
                definition.cooldown_seconds - (now - instance.last_used_epoch),
            )
            raise ApiError(409, f"skill on cooldown ({remaining}s remaining)")
        target_serial = _body_int(body, "target_serial", minimum=1)
        outcome = None
        damage = 0
        if target_serial is not None:
            if definition.damage_multiplier <= 0:
                raise ApiError(400, "skill does not deal damage")
            base_damage = _body_int(body, "base_damage", minimum=1)
            if base_damage is None:
                try:
                    header = proto.parse_record_header(raw)
                except proto.ProtocolError as exc:
                    raise ApiError(
                        400, f"invalid character record: {exc}"
                    ) from None
                base_damage = max(
                    1, 10 + header.level * 2 + header.strength // 4
                )
            damage = max(
                1, int(round(base_damage * definition.damage_multiplier))
            )
            world = self.server.world_hub.npc_world
            before = world.get(target_serial)
            if before is None:
                raise ApiError(404, "monster not found")
            result = world.damage_monster(target_serial, damage, now=now)
            if result is None:
                raise ApiError(404, "monster not found")
            if result.killed:
                from .world import (
                    MOTION_STATE_DEAD,
                    pack_play_data_entries,
                )

                packet = pack_play_data_entries(
                    [(result.serial, result.position, result.angle)],
                    motion_state=MOTION_STATE_DEAD,
                )
                self.server.world_hub.broadcast_near(
                    result.position, packet, area=before.area
                )
                try:
                    await self.server._flush_world()
                except Exception:  # noqa: BLE001 - API result already saved
                    pass
            outcome = {
                "serial": result.serial,
                "name": result.definition.name,
                "damage": result.damage,
                "life": result.life,
                "killed": result.killed,
                "position": list(result.position),
                "angle": list(result.angle),
            }
        if not ledger.use_skill(code, now):
            raise ApiError(409, "skill cannot be used now")
        self.server.skill_ledger_store.save(ledger)
        remaining_seconds = max(0, definition.cooldown_seconds)
        return 200, {
            "ok": True,
            "character": name,
            "skill": {
                "code": definition.code,
                "name": definition.name,
                "tier": definition.tier,
                "rank": ledger.skill_rank(code),
                "damage_multiplier": definition.damage_multiplier,
                "cooldown_seconds": definition.cooldown_seconds,
            },
            "used_at": now,
            "next_use_epoch": now + remaining_seconds,
            "damage": damage,
            "result": outcome,
            "skills": ledger.to_dict(),
        }

    async def _quest_accept(self, route, query, body):
        from .storage import validate_character_name
        from .quest import QUESTS

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        if self.server.storage.load_named_record(name) is None:
            raise ApiError(404, "character not found")
        quest_id = _body_int(body, "quest_id", required=True, minimum=1)
        giver = _body_text(body, "giver")
        assert quest_id is not None and giver is not None
        log = self._quest_log(name)
        quest = log.accept(quest_id, giver)
        if quest is None:
            raise ApiError(409, "quest unavailable")
        if not self.server.storage.save_quest_state(name, log.to_state()):
            raise ApiError(500, "could not save quest state")
        return 200, {
            "ok": True,
            "character": name,
            "quest": self._quest_payload(quest),
            "state": log.to_state(),
        }

    async def _quest_abandon(self, route, query, body):
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        if self.server.storage.load_named_record(name) is None:
            raise ApiError(404, "character not found")
        quest_id = _body_int(body, "quest_id", required=True, minimum=1)
        assert quest_id is not None
        log = self._quest_log(name)
        quest = log.abandon(quest_id)
        if quest is None:
            raise ApiError(409, "quest is not active")
        if not self.server.storage.save_quest_state(name, log.to_state()):
            raise ApiError(500, "could not save quest state")
        return 200, {
            "ok": True,
            "character": name,
            "abandoned": self._quest_payload(quest),
            "state": log.to_state(),
        }

    def _resolve_definition(self, body: dict[str, Any]):
        from .world import NpcDefinition

        world = self.server.world_hub.npc_world
        if "definition" in body:
            try:
                definition = NpcDefinition.from_dict(body["definition"])
            except ValueError as exc:
                raise ApiError(400, str(exc)) from None
            return definition
        if "index" in body:
            index = _body_int(body, "index", required=True, minimum=0)
            assert index is not None
            if index >= len(world.catalog):
                raise ApiError(404, "catalog index out of range")
            return world.catalog[index]
        name = _body_text(body, "name")
        assert name is not None
        monster = body.get("monster")
        if monster is not None and not isinstance(monster, bool):
            raise ApiError(400, "monster must be a boolean")
        for definition in world.catalog:
            if definition.name.casefold() != name.casefold():
                continue
            if monster is not None and definition.monster != monster:
                continue
            return definition
        raise ApiError(404, "definition not found")

    async def _world_spawn(self, route, query, body):
        world = self.server.world_hub.npc_world
        definition = self._resolve_definition(body)
        if "position" in body:
            position = _position(body["position"])
        else:
            position = definition.spawn_offset
        angle = (
            _position(body["angle"], "angle")
            if "angle" in body
            else definition.angle
        )
        serial = _body_int(body, "serial", minimum=1)
        area = _body_int(body, "area", default=definition.area, minimum=0)
        state = _body_int(body, "state", default=0, minimum=0)
        global_scope = _body_bool(
            body, "global_scope", default=definition.global_scope
        )
        assert area is not None and state is not None
        try:
            npc = world.spawn(
                definition,
                position,
                serial=serial,
                angle=angle,
                area=area,
                state=state,
                global_scope=global_scope,
            )
        except ValueError as exc:
            raise ApiError(400, str(exc)) from None
        return 201, {"ok": True, "npc": _npc_payload(npc)}

    async def _world_despawn(self, route, query, body):
        serial = self._route_serial(route[2])
        world = self.server.world_hub.npc_world
        removed = world.remove(serial)
        if not removed:
            raise ApiError(404, "npc not found")
        return 200, {"ok": True, "serial": serial}

    async def _world_damage(self, route, query, body):
        serial = _body_int(body, "serial", required=True, minimum=1)
        amount = _body_int(body, "amount", required=True, minimum=0)
        assert serial is not None and amount is not None
        now = _body_int(body, "now")
        if now is None:
            now = self._now()
        world = self.server.world_hub.npc_world
        before = world.get(serial)
        result = world.damage_monster(serial, amount, now=now)
        if result is None:
            raise ApiError(404, "monster not found")
        if result.killed:
            from .world import MOTION_STATE_DEAD, pack_play_data_entries

            area = before.area if before is not None else 0
            packet = pack_play_data_entries(
                [(result.serial, result.position, result.angle)],
                motion_state=MOTION_STATE_DEAD,
            )
            self.server.world_hub.broadcast_near(
                result.position, packet, area=area
            )
            try:
                await self.server._flush_world()
            except Exception:  # noqa: BLE001 - API result already saved
                pass
        return 200, {
            "ok": True,
            "result": {
                "serial": result.serial,
                "name": result.definition.name,
                "damage": result.damage,
                "life": result.life,
                "killed": result.killed,
                "position": list(result.position),
                "angle": list(result.angle),
            },
        }

    def _now(self) -> int:
        clock = getattr(self.server, "clock", None)
        return int(clock()) if clock is not None else int(time.time())

    async def _world_respawn(self, route, query, body):
        now = _body_int(body, "now")
        if now is None:
            now = self._now()
        world = self.server.world_hub.npc_world
        respawned = world.respawn_due(now)
        return 200, {
            "ok": True,
            "now": now,
            "respawned": [_npc_payload(npc) for npc in respawned],
        }

    async def _world_tick(self, route, query, body):
        now = _body_int(body, "now")
        if now is None:
            now = self._now()
        self.server.tick_world(now)
        await self.server._flush_world()
        return 200, {"ok": True, "now": now}

    async def _world_activate(self, route, query, body):
        area = _body_int(body, "area", required=True, minimum=0)
        assert area is not None
        position = (
            _position(body["position"])
            if "position" in body
            else (0, 0, 0)
        )
        world = self.server.world_hub.npc_world
        spawned = world.ensure_catalog(position, area=area)
        return 200, {
            "ok": True,
            "area": area,
            "count": len(spawned),
            "spawned": [_npc_payload(npc) for npc in spawned],
        }

    async def _world_clear(self, route, query, body):
        reset = _body_bool(body, "reset_serials", default=False)
        self.server.world_hub.npc_world.clear(reset_serials=reset)
        return 200, {"ok": True}

    # -- admin preview / observer -----------------------------------------

    async def _preview_players(self, route, query, body):
        hub = self.server.world_hub
        return 200, {
            "ok": True,
            "players": _jsonable(hub.players()),
            "last_seq": hub.observer_last_seq,
        }

    async def _preview_player(self, route, query, body):
        serial = self._route_serial(route[2])
        hub = self.server.world_hub
        entry = self._player_entry(serial)
        if entry is None:
            raise ApiError(404, "player not found")
        trail = hub.observer_trail(serial, limit=300)
        return 200, {
            "ok": True,
            "player": _jsonable(entry),
            "trail": _jsonable(trail),
            "last_seq": hub.observer_last_seq,
        }

    async def _preview_events(self, route, query, body):
        hub = self.server.world_hub

        def query_int(name: str, default: int, minimum: int, maximum: int) -> int:
            raw = query.get(name, [str(default)])[0]
            try:
                value = int(raw)
            except ValueError:
                raise ApiError(400, f"invalid {name}") from None
            if value < minimum or value > maximum:
                raise ApiError(400, f"{name} out of range")
            return value

        after = query_int("after", 0, 0, 0x7FFFFFFF)
        limit = query_int("limit", 200, 1, 500)
        serial = None
        if "serial" in query and query["serial"][0] != "":
            serial = query_int("serial", 0, 1, 0xFFFFFFFF)
        account = query.get("account", [""])[0].strip() or None
        raw_types = query.get("type", [""])[0].strip()
        types = (
            [item.strip() for item in raw_types.split(",") if item.strip()]
            if raw_types
            else None
        )
        events, last_seq = hub.observer_events(
            after=after,
            limit=limit,
            serial=serial,
            account=account,
            types=types,
        )
        return 200, {
            "ok": True,
            "events": _jsonable(events),
            "last_seq": last_seq,
        }

    async def _preview_trail(self, route, query, body):
        serial = self._route_serial(route[2])
        raw_limit = query.get("limit", ["300"])[0]
        try:
            limit = int(raw_limit)
        except ValueError:
            raise ApiError(400, "invalid limit") from None
        limit = max(1, min(limit, 600))
        hub = self.server.world_hub
        trail = hub.observer_trail(serial, limit=limit)
        if not trail and self._player_entry(serial) is None:
            raise ApiError(404, "player not found")
        return 200, {
            "ok": True,
            "serial": serial,
            "trail": _jsonable(trail),
        }

    # -- players -----------------------------------------------------------

    def _player_entry(self, serial: int) -> dict[str, Any] | None:
        for entry in self.server.world_hub.players():
            if int(entry["serial"]) == serial:
                return entry
        return None

    async def _players(self, route, query, body):
        players = list(self.server.world_hub.players())
        return 200, {
            "ok": True,
            "count": len(players),
            "players": _jsonable(players),
        }

    async def _player(self, route, query, body):
        serial = self._route_serial(route[1])
        entry = self._player_entry(serial)
        if entry is None:
            raise ApiError(404, "player not found")
        return 200, {"ok": True, "player": _jsonable(entry)}

    async def _player_message(self, route, query, body):
        from .protocol import pack_server_chat_message
        from .protocol import CHAT_MESSAGE_MAX

        serial = self._route_serial(route[1])
        text = _body_text(body, "text")
        assert text is not None
        if len(text.encode("utf-8")) > CHAT_MESSAGE_MAX:
            raise ApiError(400, "text too long")
        entry = self._player_entry(serial)
        if entry is None:
            raise ApiError(404, "player not found")
        packet = pack_server_chat_message(text)
        self.server.world_hub.send_to(serial, packet)
        return 200, {"ok": True, "serial": serial}

    async def _player_kick(self, route, query, body):
        serial = self._route_serial(route[1])
        entry = self._player_entry(serial)
        if entry is None:
            raise ApiError(404, "player not found")
        client = self.server._clients.get(serial)
        if client is None:
            raise ApiError(409, "player has no connection")
        writer, _lock = client
        writer.close()
        return 200, {"ok": True, "serial": serial}

    async def _broadcast(self, route, query, body):
        from .protocol import CHAT_MESSAGE_MAX, pack_server_chat_message

        text = _body_text(body, "text")
        assert text is not None
        if len(text.encode("utf-8")) > CHAT_MESSAGE_MAX:
            raise ApiError(400, "text too long")
        packet = pack_server_chat_message(text)
        sent = 0
        hub = self.server.world_hub
        for entry in hub.players():
            if hub.send_to(int(entry["serial"]), packet):
                sent += 1
        return 200, {"ok": True, "sent": sent}

    # -- ground / parties / trades / clans ---------------------------------

    async def _ground(self, route, query, body):
        items = []
        with self.server.ground_items._lock:
            ground_items = list(self.server.ground_items._items.values())
        for item in ground_items:
            items.append(
                {
                    "serial": item.serial,
                    "code": item.code,
                    "name": item.name,
                    "x": item.x,
                    "y": item.y,
                    "z": item.z,
                    "owner": item.owner,
                    "money": item.money,
                    "item_base64": base64.b64encode(item.item).decode(
                        "ascii"
                    ),
                }
            )
        return 200, {"ok": True, "ground": items}

    async def _ground_remove(self, route, query, body):
        serial = self._route_serial(route[1])
        removed = self.server.ground_items.remove(serial)
        if removed is None:
            raise ApiError(404, "ground item not found")
        return 200, {"ok": True, "serial": serial}

    def _require_online(self, serial: int, label: str) -> dict[str, Any]:
        entry = self._player_entry(serial)
        if entry is None:
            raise ApiError(404, f"{label} player not online")
        return entry

    def _party_payload(self, party) -> dict[str, Any]:
        names: dict[str, str] = {}
        for serial in party.members:
            entry = self._player_entry(serial)
            names[str(serial)] = str(entry["name"]) if entry is not None else ""
        return {
            "master": party.master,
            "members": list(party.members),
            "names": names,
        }

    def _party_broadcast(self, party, *, release: Sequence[int] = ()) -> None:
        from .protocol import (
            pack_party_playupdate,
            pack_party_release,
            pack_party_update,
        )

        hub = self.server.world_hub
        members = [
            info
            for serial in party.members
            if (info := hub.member_info(serial)) is not None
        ]
        update = pack_party_update(party.master, members)
        playupdate = pack_party_playupdate(party.master, members)
        for serial in tuple(party.members):
            hub.send_to(serial, update)
            hub.send_to(serial, playupdate)
        if release:
            packet = pack_party_release()
            for serial in release:
                hub.send_to(serial, packet)

    async def _party_action(self, route, query, body):
        from .protocol import (
            pack_party_request,
            pack_whisper_message,
        )

        action = route[1]
        registry = self.server.party_registry
        hub = self.server.world_hub

        def serial_field(key: str, label: str) -> int:
            value = _body_int(body, key, required=True, minimum=1)
            assert value is not None
            self._require_online(value, label)
            return value

        if action == "invite":
            inviter = serial_field("inviter", "inviter")
            target = serial_field("target", "target")
            inviter_entry = self._player_entry(inviter)
            assert inviter_entry is not None
            if not registry.invite(inviter, target):
                raise ApiError(409, "party invite rejected")
            packet = pack_party_request(inviter, str(inviter_entry["name"]))
            if not hub.send_to(target, packet):
                registry.cancel_invites(inviter)
                raise ApiError(409, "target player not reachable")
            hub.observe_action(inviter, "party", f"convite de party para #{target}")
            return 200, {
                "ok": True,
                "action": action,
                "invite": {"inviter": inviter, "target": target},
            }
        if action == "accept":
            inviter = serial_field("inviter", "inviter")
            target = serial_field("target", "target")
            party = registry.accept(inviter, target)
            if party is None:
                raise ApiError(409, "no pending invite or already in party")
            self._party_broadcast(party)
            hub.observe_action(target, "party", f"entrou na party de #{inviter}")
            return 200, {
                "ok": True,
                "action": action,
                "party": self._party_payload(party),
            }
        if action == "leave":
            serial = serial_field("serial", "player")
            party, disbanded = registry.leave(serial)
            if party is None:
                raise ApiError(409, "player is not in a party")
            if disbanded:
                self._party_broadcast(party, release=(serial, *party.members))
            else:
                self._party_broadcast(party, release=(serial,))
            hub.observe_action(serial, "party", "saiu da party")
            return 200, {
                "ok": True,
                "action": action,
                "disbanded": disbanded,
                "party": (
                    None if disbanded else self._party_payload(party)
                ),
                "remaining": list(party.members),
            }
        if action == "kick":
            master = serial_field("master", "master")
            target = serial_field("target", "target")
            party = registry.kick(master, target)
            if party is None:
                raise ApiError(409, "cannot kick target from party")
            self._party_broadcast(party, release=(target,))
            hub.observe_action(master, "party", f"expulsou #{target}")
            return 200, {
                "ok": True,
                "action": action,
                "party": self._party_payload(party),
            }
        if action == "transfer":
            master = serial_field("master", "master")
            target = serial_field("target", "target")
            party = registry.transfer(master, target)
            if party is None:
                raise ApiError(409, "cannot transfer party leadership")
            self._party_broadcast(party)
            hub.observe_action(master, "party", f"transferiu liderança para #{target}")
            return 200, {
                "ok": True,
                "action": action,
                "party": self._party_payload(party),
            }
        # chat
        serial = serial_field("serial", "player")
        text = _body_text(body, "text")
        assert text is not None
        party = registry.party_of(serial)
        if party is None:
            raise ApiError(409, "player is not in a party")
        try:
            message = pack_whisper_message(serial, text, dw_ip=4)
        except ValueError as exc:
            raise ApiError(400, str(exc)) from None
        sent = 0
        for member in tuple(party.members):
            if member != serial and hub.send_to(member, message):
                sent += 1
        hub.observe_action(serial, "chat", f"[party] {text}")
        return 200, {
            "ok": True,
            "action": action,
            "sent": sent,
        }

    async def _trade_action(self, route, query, body):
        from .protocol import (
            SM_TRANSCODE_TRADE_REQUST,
            pack_command,
        )

        action = route[1]
        registry = self.server.trade_registry
        hub = self.server.world_hub

        def serial_field(key: str, label: str) -> int:
            value = _body_int(body, key, required=True, minimum=1)
            assert value is not None
            self._require_online(value, label)
            return value

        def relay(target: int, packet: bytes, serial: int, flag: int) -> None:
            if not hub.send_to(target, packet):
                raise ApiError(409, "target player not reachable")
            hub.observe_action(
                serial,
                "trade",
                {
                    0: f"pedido de troca para #{target}",
                    1: f"aceitou troca de #{target}",
                    2: f"confirmou troca com #{target}",
                    3: f"cancelou troca com #{target}",
                }[flag],
            )

        if action == "request":
            sender = serial_field("sender", "sender")
            target = serial_field("target", "target")
            if not registry.request(sender, target):
                raise ApiError(409, "trade request rejected")
            packet = pack_command(
                SM_TRANSCODE_TRADE_REQUST,
                wparam=target,
                lparam=0,
                sparam=sender,
            )
            try:
                relay(target, packet, sender, 0)
            except ApiError:
                registry.cancel(sender)
                raise
            return 200, {
                "ok": True,
                "action": action,
                "pending": {"requester": sender, "target": target},
            }
        if action == "accept":
            acceptor = serial_field("acceptor", "acceptor")
            requester = serial_field("requester", "requester")
            if not registry.accept(acceptor, requester):
                raise ApiError(409, "no pending trade request")
            packet = pack_command(
                SM_TRANSCODE_TRADE_REQUST,
                wparam=requester,
                lparam=1,
                sparam=acceptor,
            )
            relay(requester, packet, acceptor, 1)
            return 200, {
                "ok": True,
                "action": action,
                "pair": {"first": acceptor, "second": requester},
            }
        if action == "confirm":
            sender = serial_field("sender", "sender")
            target = serial_field("target", "target")
            if registry.partner(sender) != target:
                raise ApiError(409, "player is not trading with target")
            packet = pack_command(
                SM_TRANSCODE_TRADE_REQUST,
                wparam=target,
                lparam=2,
                sparam=sender,
            )
            relay(target, packet, sender, 2)
            return 200, {
                "ok": True,
                "action": action,
                "pair": {"first": sender, "second": target},
            }
        # cancel
        serial = _body_int(body, "serial", required=True, minimum=1)
        assert serial is not None
        self._require_online(serial, "player")
        peer = registry.partner(serial)
        if peer is None:
            for target, requester in list(registry.pending.items()):
                if requester == serial:
                    peer = target
                    break
                if target == serial:
                    peer = requester
                    break
        if peer is None:
            raise ApiError(409, "no pending request or trade to cancel")
        pair = registry.cancel(serial)
        self._require_online(peer, "peer")
        packet = pack_command(
            SM_TRANSCODE_TRADE_REQUST,
            wparam=peer,
            lparam=3,
            sparam=serial,
        )
        relay(peer, packet, serial, 3)
        return 200, {
            "ok": True,
            "action": action,
            "cancelled_pair": (
                {"first": pair.first, "second": pair.second}
                if pair is not None
                else None
            ),
            "peer": peer,
        }

    async def _parties(self, route, query, body):
        registry = self.server.party_registry
        seen: dict[int, dict[str, Any]] = {}
        for serial, party in registry._by_serial.items():
            key = party.master
            if key not in seen:
                seen[key] = {
                    "master": party.master,
                    "members": list(party.members),
                }
        return 200, {
            "ok": True,
            "parties": [seen[key] for key in sorted(seen)],
            "invites": [
                {"inviter": inviter, "target": target}
                for inviter, target in sorted(registry._invites)
            ],
        }

    async def _trades(self, route, query, body):
        registry = self.server.trade_registry
        return 200, {
            "ok": True,
            "pairs": [
                {"first": pair.first, "second": pair.second}
                for pair in registry.pairs()
            ],
            "pending": [
                {"requester": pair.first, "target": pair.second}
                for pair in registry.pending_pairs()
            ],
            "credits": {
                str(serial): {
                    "money": credit.money,
                    "items": [
                        {
                            "code": item.code,
                            "head": item.head,
                            "checksum": item.checksum,
                            "count": item.count,
                        }
                        for item in credit.items
                    ],
                }
                for serial, credit in sorted(registry.credits.items())
            },
            "transfers": [
                {
                    "sender": transfer.sender,
                    "receiver": transfer.receiver,
                    "money": transfer.money,
                    "claimed": transfer.claimed,
                    "items": [
                        {
                            "code": item.code,
                            "head": item.head,
                            "checksum": item.checksum,
                            "count": item.count,
                        }
                        for item in transfer.items
                    ],
                }
                for serial, transfer in sorted(registry.transfers.items())
            ],
        }

    async def _clans(self, route, query, body):
        registry = self.server.clan_registry
        with registry._lock:
            clans = _jsonable(registry.clans)
        return 200, {"ok": True, "clans": clans, "next_id": registry.next_id}

    # -- accounts / characters ---------------------------------------------

    def _check_account(self, user_id: str):
        from .storage import is_safe_account_id

        if not is_safe_account_id(user_id):
            raise ApiError(400, "invalid account id")
        account = self.server.storage.load_account(user_id)
        if account is None:
            raise ApiError(404, "account not found")
        return account

    def _check_character(self, user_id: str, name: str):
        from .storage import validate_character_name

        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        self._check_account(user_id)
        stored = self.server.storage.account_character_name(user_id, name)
        if stored is None:
            raise ApiError(404, "character not found")
        return stored

    async def _accounts(self, route, query, body):
        accounts = self.server.storage.list_accounts()
        return 200, {"ok": True, "accounts": accounts}

    async def _account(self, route, query, body):
        user_id = route[1]
        account = self._check_account(user_id)
        characters = _jsonable(self.server.storage.list_characters(user_id))
        return 200, {
            "ok": True,
            "account": account.user_id,
            "characters": characters,
        }

    async def _account_characters(self, route, query, body):
        user_id = route[1]
        self._check_account(user_id)
        characters = _jsonable(self.server.storage.list_characters(user_id))
        return 200, {"ok": True, "account": user_id, "characters": characters}

    async def _account_create(self, route, query, body):
        user_id = _body_text(body, "account")
        assert user_id is not None
        try:
            account = self.server.storage.ensure_account(user_id)
        except ValueError as exc:
            raise ApiError(400, str(exc)) from None
        return 201, {
            "ok": True,
            "account": account.user_id,
            "characters": list(account.characters),
        }

    async def _character_create(self, route, query, body):
        user_id = route[1]
        self._check_account(user_id)
        name = _body_text(body, "name")
        assert name is not None
        from .storage import validate_character_name

        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        starter = _body_bool(body, "starter", default=False)
        if not self.server.storage.create_character(user_id, name):
            raise ApiError(409, "character could not be created")
        if starter:
            from . import protocol as proto

            record = proto.build_record(
                size=16384,
                name=name,
                level=1,
                life=100,
                life_max=100,
                mana=50,
                mana_max=50,
                stamina=100,
                stamina_max=100,
                weight_max=1000,
                money=10000,
                potion_space=10,
                start_field=1,
                state_point=99,
            )
            if not self.server.storage.save_record(name, record):
                raise ApiError(500, "could not save starter record")
        return 201, {"ok": True, "account": user_id, "name": name}

    async def _character_delete(self, route, query, body):
        user_id = route[1]
        name = route[3]
        stored = self._check_character(user_id, name)
        self.server.storage.delete_character(user_id, stored)
        return 200, {"ok": True, "account": user_id, "name": stored}

    async def _account_record(self, route, query, body):
        user_id = route[1]
        stored = self._check_character(user_id, route[3])
        raw = self.server.storage.load_character_record(user_id, stored)
        if raw is None:
            raise ApiError(404, "character record not available")
        return 200, {
            "ok": True,
            "account": user_id,
            "name": stored,
            "size": len(raw),
            "record_base64": base64.b64encode(raw).decode("ascii"),
        }

    async def _record_save(self, route, query, body):
        user_id = route[1]
        stored = self._check_character(user_id, route[3])
        from . import protocol as proto

        encoded = _body_text(body, "record_base64")
        assert encoded is not None
        try:
            raw = base64.b64decode(encoded, validate=True)
        except (ValueError, binascii.Error):
            raise ApiError(400, "invalid base64") from None
        if len(raw) < 8:
            raise ApiError(400, "record too short")
        try:
            proto.parse_record_header(raw)
        except proto.ProtocolError as exc:
            raise ApiError(400, str(exc)) from None
        if not self.server.storage.save_record(stored, raw):
            raise ApiError(400, "record rejected")
        saved = self.server.storage.character_summary(stored)
        return 200, {
            "ok": True,
            "account": user_id,
            "name": stored,
            "summary": _jsonable(saved) if saved is not None else None,
        }

    # -- character aggregate -----------------------------------------------

    async def _character(self, route, query, body):
        name = route[1]
        from .storage import validate_character_name

        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        summary = self.server.storage.character_summary(name)
        if summary is None:
            raise ApiError(404, "character not found")
        parts = await self._character_parts(name)
        return 200, {"ok": True, "name": name, **parts}

    async def _character_part(self, route, query, body):
        name = route[1]
        from .storage import validate_character_name

        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        if self.server.storage.character_summary(name) is None:
            raise ApiError(404, "character not found")
        part = route[2]
        data = (await self._character_parts(name))[part]
        return 200, {"ok": True, "name": name, part: data}

    async def _character_parts(self, name: str) -> dict[str, Any]:
        server = self.server
        storage = server.storage
        from .warehouse import parse_warehouse_items, warehouse_money

        warehouse_raw = storage.load_warehouse(name)
        warehouse: dict[str, Any] = {
            "exists": warehouse_raw is not None,
            "items": [],
            "money": 0,
        }
        if warehouse_raw is not None:
            try:
                warehouse["items"] = _jsonable(
                    parse_warehouse_items(warehouse_raw)
                )
                warehouse["money"] = warehouse_money(warehouse_raw)
            except Exception:  # noqa: BLE001 - report corrupt file, no crash
                warehouse["corrupt"] = True
        orb = server.force_orb_ledger.get(name)
        skills = server.skill_ledger_store.get(name)
        return {
            "summary": _jsonable(storage.character_summary(name)),
            "currency": storage.load_currency(name),
            "prestige": storage.load_prestige(name),
            "quests": storage.load_quest_state(name),
            "warehouse": warehouse,
            "force-orb": (
                {
                    **orb.to_dict(),
                    "seconds_left": orb.seconds_left,
                    "active": orb.active,
                }
                if orb is not None
                else None
            ),
            "skills": skills.to_dict() if skills is not None else None,
            "sheet": self._character_sheet(name),
            "status": self._character_status(name),
            "buffs": self._character_buffs(name),
        }

    def _online_protocol(self, name: str):
        wanted = name.casefold()
        hub = self.server.world_hub
        for entry in hub.players():
            if str(entry.get("name", "")).casefold() != wanted:
                continue
            connection = hub.connection_of(int(entry["serial"]))
            if connection is not None and hasattr(
                connection, "premium_buff_status"
            ):
                return connection
        return None

    def _character_buffs(self, name: str) -> dict[str, Any]:
        from . import protocol as proto
        from .premium_buffs import (
            COMBAT_PAUSE_SECONDS,
            buff_status_payload,
        )

        now = self._now()
        connection = self._online_protocol(name)
        if connection is not None:
            status = connection.premium_buff_status(now)
            status["online"] = True
            return _jsonable(status)
        raw = self.server.storage.load_named_record(name)
        if raw is None:
            return {"online": False, "beginner": None, "xmas": None}
        try:
            parsed = proto.parse_record_premium_buffs(raw)
            save_time = proto.parse_record_header(raw).save_time
        except proto.ProtocolError:
            parsed = proto.RecordPremiumBuffs()
            save_time = 0
        reference = save_time if save_time > 0 else now
        beginner_remaining = (
            max(0, parsed.beginner_time - reference)
            if parsed.beginner_time > 0
            else 0
        )
        xmas_remaining = (
            max(0, parsed.xmas_time - reference)
            if parsed.xmas_time > 0
            else 0
        )
        beginner = buff_status_payload(
            "beginner",
            remaining=beginner_remaining,
            info=parsed.beginner_info,
            hp_mp=parsed.beginner_hpmp,
            absorb=parsed.beginner_absorb,
            manual_pause=False,
            in_city=False,
            last_monster_hit_time=0,
            now=now,
        )
        xmas = buff_status_payload(
            "xmas",
            remaining=xmas_remaining,
            info=parsed.xmas_info,
            hp_mp=parsed.xmas_hpmp,
            absorb=parsed.xmas_absorb,
            manual_pause=False,
            in_city=False,
            last_monster_hit_time=0,
            now=now,
        )
        for entry in (beginner, xmas):
            if entry["active"]:
                entry["running"] = False
                entry["paused_reason"] = "offline"
        return {
            "online": False,
            "in_city": None,
            "last_monster_hit_time": 0,
            "combat_window_open": False,
            "pause_seconds": COMBAT_PAUSE_SECONDS,
            "beginner": beginner,
            "xmas": xmas,
            "remaining_seconds": max(
                beginner_remaining, xmas_remaining
            ),
            "beginner_day": parsed.beginner_day,
        }

    async def _character_buff_toggle(self, route, query, body):
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        if self.server.storage.character_summary(name) is None:
            raise ApiError(404, "character not found")
        kind = route[3].casefold()
        action = route[4].casefold()
        if kind not in ("beginner", "xmas"):
            raise ApiError(400, "kind must be beginner or xmas")
        if action not in ("play", "pause"):
            raise ApiError(400, "action must be play or pause")
        connection = self._online_protocol(name)
        if connection is None:
            raise ApiError(409, "character is not online")
        try:
            status = connection.set_premium_buff_paused(
                kind, action == "pause", self._now()
            )
        except ValueError as exc:
            raise ApiError(400, str(exc)) from None
        serial = int(getattr(connection.state, "object_serial", 0) or 0)
        if serial:
            from .protocol import (
                SM_TRANSCODE_BEGINNER_BUFF,
                SM_TRANSCODE_XMAS_HAT,
            )

            code = (
                SM_TRANSCODE_BEGINNER_BUFF
                if kind == "beginner"
                else SM_TRANSCODE_XMAS_HAT
            )
            packet = connection._buff_state_packet(code, kind, self._now())
            self.server.world_hub.send_to(serial, packet)
        status["online"] = True
        return 200, {
            "ok": True,
            "character": name,
            "kind": kind,
            "action": action,
            "buffs": _jsonable(status),
        }

    def _character_status(self, name: str) -> dict[str, Any] | None:
        from . import protocol as proto

        raw = self.server.storage.load_named_record(name)
        if raw is None:
            return None
        try:
            header = proto.parse_record_header(raw)
        except proto.ProtocolError as exc:
            return {"error": str(exc)}
        level_quest_log = 0
        if len(raw) >= proto.SAVE_LEVEL_QUEST_LOG_OFFSET + 4:
            level_quest_log = struct.unpack_from(
                "<I", raw, proto.SAVE_LEVEL_QUEST_LOG_OFFSET
            )[0]
        budget = proto.state_point_budget(header.level, level_quest_log)
        quest_bonus = proto.quest_state_points(header.level, level_quest_log)
        attributes = {
            "strength": header.strength,
            "spirit": header.spirit,
            "talent": header.talent,
            "dexterity": header.dexterity,
            "health": header.health,
        }
        total = sum(attributes.values())
        free = max(0, budget - total)
        skills = self.server.skill_ledger_store.get(name)
        live = [
            entry
            for entry in self.server.world_hub.players()
            if str(entry["name"]).casefold() == name.casefold()
        ]
        return {
            "level": header.level,
            "job_code": header.job_code,
            "level_quest_log": level_quest_log,
            "state_point_budget": budget,
            "quest_state_points": quest_bonus,
            "stats_total": total,
            "state_point": free,
            "stored_state_point": header.state_point,
            "attributes": attributes,
            "vitals": {
                "life": header.life,
                "life_max": header.life_max,
                "mana": header.mana,
                "mana_max": header.mana_max,
                "stamina": header.stamina,
                "stamina_max": header.stamina_max,
                "weight": header.weight,
                "weight_max": header.weight_max,
            },
            "money": header.money,
            "skills": skills.to_dict() if skills is not None else None,
            "online": bool(live),
            "live": _jsonable(live),
        }

    def _notify_online_character(self, name: str, text: str) -> int:
        from .protocol import pack_server_chat_message

        hub = self.server.world_hub
        packet = pack_server_chat_message(f"[API] {text}")
        sent = 0
        for entry in hub.players():
            if str(entry["name"]).casefold() != name.casefold():
                continue
            if hub.send_to(int(entry["serial"]), packet):
                sent += 1
        return sent

    async def _status_allocate(self, route, query, body):
        from . import protocol as proto
        from .storage import validate_character_name

        name = route[1]
        if not validate_character_name(name):
            raise ApiError(400, "invalid character name")
        raw = self.server.storage.load_named_record(name)
        if raw is None:
            raise ApiError(404, "character not found")
        offsets = {
            "strength": proto.CHAR_STRENGTH_OFFSET,
            "spirit": proto.CHAR_SPIRIT_OFFSET,
            "talent": proto.CHAR_TALENT_OFFSET,
            "dexterity": proto.CHAR_DEXTERITY_OFFSET,
            "health": proto.CHAR_HEALTH_OFFSET,
        }
        increments: dict[str, int] = {}
        if "attribute" in body:
            attribute = body.get("attribute")
            if not isinstance(attribute, str) or attribute not in offsets:
                raise ApiError(400, "unknown attribute")
            points = _body_int(body, "points", default=1, minimum=1)
            assert points is not None
            increments[attribute] = points
        else:
            for attribute in offsets:
                if attribute in body:
                    amount = _body_int(body, attribute, minimum=0)
                    if amount:
                        increments[attribute] = amount
            if not increments:
                raise ApiError(400, "missing attribute/points")
        try:
            header = proto.parse_record_header(raw)
        except proto.ProtocolError as exc:
            raise ApiError(400, f"invalid character record: {exc}") from None
        level_quest_log = 0
        if len(raw) >= proto.SAVE_LEVEL_QUEST_LOG_OFFSET + 4:
            level_quest_log = struct.unpack_from(
                "<I", raw, proto.SAVE_LEVEL_QUEST_LOG_OFFSET
            )[0]
        budget = proto.state_point_budget(header.level, level_quest_log)
        current = {
            "strength": header.strength,
            "spirit": header.spirit,
            "talent": header.talent,
            "dexterity": header.dexterity,
            "health": header.health,
        }
        free = max(0, budget - sum(current.values()))
        total_added = sum(increments.values())
        if total_added <= 0:
            raise ApiError(400, "points must be positive")
        if total_added > free:
            raise ApiError(
                400,
                f"not enough status points (have {free}, requested {total_added})",
            )
        payload = bytearray(raw)
        for attribute, amount in increments.items():
            struct.pack_into(
                "<i", payload, offsets[attribute], current[attribute] + amount
            )
        remaining = free - total_added
        struct.pack_into(
            "<i", payload, proto.CHAR_STATE_POINT_OFFSET, remaining
        )
        proto.set_record_save_time(payload, int(time.time()) & 0x7FFFFFFF)
        if not self.server.storage.save_record(name, bytes(payload)):
            raise ApiError(500, "could not save character record")
        updated = {
            attribute: current[attribute] + increments.get(attribute, 0)
            for attribute in current
        }
        hub = self.server.world_hub
        synced = hub.sync_character_stats(name, updated, remaining)
        if synced:
            self._notify_online_character(
                name,
                "Status atualizado pelo painel HTML; relogue se a tela "
                "do cliente 3D ainda mostrar os valores antigos.",
            )
        return 200, {
            "ok": True,
            "character": name,
            "allocated": increments,
            "state_point": remaining,
            "live_synced": synced,
            "status": self._character_status(name),
        }

    def _character_sheet(self, name: str) -> dict[str, Any] | None:
        from . import protocol as proto
        from .inventory import item_category, is_equipment, slot_name

        raw = self.server.storage.load_named_record(name)
        if raw is None:
            return None
        sheet: dict[str, Any] = {"inventory": [], "skills": None}
        try:
            sheet["header"] = _jsonable(proto.parse_record_header(raw))
        except proto.ProtocolError as exc:
            sheet["header_error"] = str(exc)
        try:
            items = []
            for item in proto.parse_record_items(raw):
                requirement = self.server.item_requirements.get(item.code)
                category = item_category(item.code)
                items.append(
                    {
                        "code": item.code,
                        "name": item.name,
                        "count": item.item_count,
                        "x": item.x,
                        "y": item.y,
                        "position": item.position,
                        "slot": slot_name(item.position),
                        "category": category,
                        "equipment": is_equipment(item.code),
                        "price": item.price,
                        "weight": item.weight,
                        "life_restore": (
                            requirement.life_restore if requirement else 0
                        ),
                        "mana_restore": (
                            requirement.mana_restore if requirement else 0
                        ),
                        "stamina_restore": (
                            requirement.stamina_restore if requirement else 0
                        ),
                        "usable": bool(
                            category == "potion"
                            and requirement is not None
                            and (
                                requirement.life_restore
                                or requirement.mana_restore
                                or requirement.stamina_restore
                            )
                        ),
                    }
                )
            sheet["inventory"] = items
            sheet["inventory_count"] = len(items)
        except proto.ProtocolError as exc:
            sheet["inventory_error"] = str(exc)
        try:
            skills = proto.parse_record_skills(raw)
            sheet["skills"] = {
                "points": list(skills.points),
                "tier5": list(skills.tier5),
                "regular": skills.regular,
                "elite": skills.elite,
            }
        except proto.ProtocolError as exc:
            sheet["skills_error"] = str(exc)
        return sheet

    # -- audits / ledgers --------------------------------------------------

    async def _audits(self, route, query, body):
        root = Path(self.server.storage.data_root)
        return 200, {
            "ok": True,
            "audits": [
                {"name": name, "path": str(root / filename)}
                for name, filename in sorted(AUDIT_FILES.items())
            ],
        }

    async def _audit(self, route, query, body):
        name = route[1]
        filename = AUDIT_FILES.get(name)
        if filename is None:
            raise ApiError(404, "unknown audit")
        raw_limit = query.get("limit", ["100"])[0]
        try:
            limit = int(raw_limit)
        except ValueError:
            raise ApiError(400, "invalid limit") from None
        limit = max(1, min(limit, 500))
        path = Path(self.server.storage.data_root) / filename
        return 200, {
            "ok": True,
            "name": name,
            "limit": limit,
            "entries": _read_jsonl_tail(path, limit),
        }

    async def _ledger(self, route, query, body):
        name = route[1]
        server = self.server
        if name == "drops":
            entries = [entry.to_dict() for entry in server.drop_ledger.entries()]
        elif name == "recovery":
            entries = [
                entry.to_dict() for entry in server.recovery_log.entries()
            ]
        else:
            entries = [
                {
                    **orb.to_dict(),
                    "seconds_left": orb.seconds_left,
                    "active": orb.active,
                }
                for orb in server.force_orb_ledger.active_orbs()
            ]
        return 200, {"ok": True, "name": name, "entries": entries}

    # -- admin -------------------------------------------------------------

    async def _admin_policy(self, route, query, body):
        return 200, {
            "ok": True,
            "policy": self.server.admin_policy.to_dict(),
        }

    async def _admin_command(self, route, query, body):
        from .admin_client import (
            AdminClientError,
            load_admin_credentials,
            run_admin_command,
        )

        text = _body_text(body, "command")
        assert text is not None
        data_root = Path(self.server.storage.data_root)
        credentials = load_admin_credentials(data_root=data_root)
        if credentials is None:
            raise ApiError(
                503,
                "admin client not configured; create admin_client.json "
                "next to the data root or set PT_ADMIN_* variables",
            )
        try:
            result = await asyncio.to_thread(
                run_admin_command,
                "127.0.0.1",
                self.server.bound_port,
                text,
                credentials,
                timeout=10.0,
            )
        except AdminClientError as exc:
            raise ApiError(502, str(exc)) from None
        if not result.get("ok"):
            raise ApiError(502, str(result.get("error", "command failed")))
        lines = result.get("lines", [])
        return 200, {
            "ok": True,
            "lines": lines,
            "response": "\n".join(lines),
        }


__all__ = [
    "AUDIT_FILES",
    "ApiError",
    "GameApi",
    "MAX_BODY_SIZE",
    "MAX_HEADER_SIZE",
]
