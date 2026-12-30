"""Asyncio TCP server hosting the offline-compatible GameProtocol."""

from __future__ import annotations

import asyncio
import logging
import secrets
import struct
import time
from pathlib import Path
from typing import Callable, Sequence

from .config import ServerConfig
from .api import GameApi
from .admin import AdminPolicy, load_admin_policy
from .item_requirements import ItemRequirementCatalog
from .anticheat import (
    AnticheatConfig,
    MovementLedger,
    RateAuditLog,
    ShadowTracker,
    load_anticheat_config,
)
from .drops import DropLedger
from .force_orb import ForceOrbLedger
from .skill_ledger import SkillLedgerStore
from .clan import ClanRegistry, ClanRules
from .ground import GroundItems
from .progress import PrestigeLedger
from .sod import SodLedger, SodRules
from .item_recovery import (
    ItemRecoveryLog,
    RecoveryConfig,
    load_recovery_config,
)
from .party import PartyRegistry
from .trade import TradeRegistry
from .passwords import OfflinePasswordStore
from .protocol import (
    WRAPPED_CODES,
    wrap_packet,
    SOCKET_BUFFER_SIZE,
    ProtocolError,
    pack_version_packet,
    split_packets,
)
from .session import GameProtocol
from .storage import GameStorage
from .world import NpcDefinition, WorldSpawner
from .world_hub import WorldHub
from .wsbridge import WebSocketBridge

LOG = logging.getLogger("priston.server")


class PristonServer:
    def __init__(
        self,
        config: ServerConfig,
        storage: GameStorage,
        *,
        host: str = "0.0.0.0",
        port: int = 10007,
        max_packet_size: int = 1 << 20,
        max_users: int | None = None,
        password_store: OfflinePasswordStore | None = None,
        clock: Callable[[], int] | None = None,
        bridge_port: int | None = None,
        heartbeat_interval: float = 2.0,
        tick_interval: float = 1.0,
        world_hub: WorldHub | None = None,
        world_catalog: Sequence[NpcDefinition] | None = None,
        world_spawner: WorldSpawner | None = None,
        drop_ledger: DropLedger | None = None,
        recovery_log: ItemRecoveryLog | None = None,
        movement_ledger: MovementLedger | None = None,
        rate_audit: RateAuditLog | None = None,
        sod_ledger: SodLedger | None = None,
        force_orb_ledger: ForceOrbLedger | None = None,
        skill_ledger_store: SkillLedgerStore | None = None,
        api_host: str = "127.0.0.1",
        api_port: int | None = None,
        api_token: str | None = None,
    ) -> None:
        self.config = config
        self.storage = storage
        self.host = host
        self.port = port
        self.bound_port = port
        self.api_host = api_host
        self.api_port = api_port
        self.api_token = (
            api_token
            if api_token is not None
            else secrets.token_urlsafe(24)
        )
        self.api_bound_port: int | None = None
        self._api: GameApi | None = None
        self.started_at: float | None = None
        self.item_requirements = ItemRequirementCatalog()
        self.max_packet_size = max_packet_size
        if max_users is None:
            max_users = config.max_users if config.max_users > 0 else None
        self.max_users = max_users
        self.password_store = password_store
        self.clock = clock
        self.heartbeat_interval = heartbeat_interval
        self.tick_interval = tick_interval
        self._tick_task: asyncio.Task[None] | None = None
        self._server: asyncio.AbstractServer | None = None
        self._bridge: WebSocketBridge | None = None
        self.bridge_port = bridge_port
        self.bridge_bound_port: int | None = None
        self._connections = 0
        self.world_hub = world_hub or WorldHub()
        if world_catalog is not None:
            self.world_hub.npc_world.catalog = tuple(world_catalog)
        if world_spawner is not None:
            self.world_hub.npc_world.spawner = world_spawner
        anticheat_path = storage.data_root / "anticheat.json"
        anticheat = AnticheatConfig()
        if anticheat_path.is_file():
            try:
                anticheat = load_anticheat_config(anticheat_path)
            except (OSError, ValueError) as error:
                LOG.warning(
                    "invalid anticheat config %s: %s",
                    anticheat_path,
                    error,
                )
        if drop_ledger is None:
            drop_ledger = DropLedger(
                storage.data_root / "drop_audit.jsonl",
                config=anticheat,
            )
        self.drop_ledger = drop_ledger
        if movement_ledger is None:
            movement_ledger = MovementLedger(
                storage.data_root / "movement_audit.jsonl",
                config=anticheat,
            )
        self.movement_ledger = movement_ledger
        if rate_audit is None:
            rate_audit = RateAuditLog(
                storage.data_root / "rate_audit.jsonl"
            )
        self.rate_audit = rate_audit
        self.shadow_tracker = ShadowTracker(
            threshold=anticheat.shadow_warning_threshold,
            duration=float(anticheat.shadow_seconds),
            window=float(anticheat.window_seconds),
        )
        self.prestige_ledger = PrestigeLedger(storage)
        self.force_orb_ledger = (
            force_orb_ledger
            if force_orb_ledger is not None
            else ForceOrbLedger(storage.data_root, clock=self.clock)
        )
        self.skill_ledger_store = (
            skill_ledger_store
            if skill_ledger_store is not None
            else SkillLedgerStore(storage.data_root, clock=self.clock)
        )
        admin_path = storage.data_root / "admins.json"
        self.admin_policy = AdminPolicy()
        if admin_path.is_file():
            try:
                self.admin_policy = load_admin_policy(admin_path)
            except (OSError, ValueError) as error:
                LOG.warning(
                    "invalid admin config %s: %s", admin_path, error
                )
        if recovery_log is None:
            recovery_path = storage.data_root / "recovery.json"
            recovery = RecoveryConfig()
            if recovery_path.is_file():
                try:
                    recovery = load_recovery_config(recovery_path)
                except (OSError, ValueError) as error:
                    LOG.warning(
                        "invalid recovery config %s: %s",
                        recovery_path,
                        error,
                    )
            recovery_log = ItemRecoveryLog(
                storage.data_root / "item_recovery.jsonl",
                config=recovery,
            )
        self.recovery_log = recovery_log
        self.party_registry = PartyRegistry()
        self.trade_registry = TradeRegistry()
        self.ground_items = GroundItems()
        self.clan_registry = ClanRegistry(
            storage, rules=ClanRules.from_config(config)
        )
        self.sod_ledger = (
            sod_ledger
            if sod_ledger is not None
            else SodLedger(
                storage,
                rules=SodRules.from_config(config),
                clock=self.clock,
                server_dir=storage.data_root.parent,
            )
        )
        self._flushes: set[asyncio.Task[None]] = set()
        self._clients: dict[
            int, tuple[asyncio.StreamWriter, asyncio.Lock]
        ] = {}

    @property
    def connections(self) -> int:
        return self._connections

    @property
    def is_serving(self) -> bool:
        if self._server is None or not self._server.is_serving():
            return False
        if self.bridge_port is not None:
            if self._bridge is None or not self._bridge.is_serving:
                return False
        if self.api_port is not None:
            if self._api is None or not self._api.is_serving:
                return False
        return True

    @property
    def is_bridge_serving(self) -> bool:
        return self._bridge is not None and self._bridge.is_serving

    @property
    def is_api_serving(self) -> bool:
        return self._api is not None and self._api.is_serving

    async def _send_heartbeats(
        self,
        protocol: GameProtocol,
        writer: asyncio.StreamWriter,
        write_lock: asyncio.Lock,
    ) -> None:
        if self.heartbeat_interval <= 0:
            return
        try:
            while True:
                await asyncio.sleep(self.heartbeat_interval)
                if not protocol.state.in_world:
                    continue
                packet = protocol.keepalive_packet()
                async with write_lock:
                    if writer.is_closing():
                        return
                    LOG.debug(
                        "send heartbeat size=%d code=0x%08x",
                        len(packet),
                        struct.unpack_from("<i", packet, 4)[0] & 0xFFFFFFFF,
                    )
                    writer.write(packet)
                    await writer.drain()
        except (ConnectionError, OSError):
            return

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        if self.max_users is not None and self._connections >= self.max_users:
            writer.close()
            try:
                await writer.wait_closed()
            except OSError:
                pass
            return
        self._connections += 1
        peer = writer.get_extra_info("peername")
        remote_ip = (
            peer[0]
            if isinstance(peer, tuple) and peer
            else ""
        )
        protocol = GameProtocol(
            self.config,
            self.storage,
            self.password_store,
            clock=self.clock,
            world_hub=self.world_hub,
            party_registry=self.party_registry,
            trade_registry=self.trade_registry,
            drop_ledger=self.drop_ledger,
            recovery_log=self.recovery_log,
            movement_ledger=self.movement_ledger,
            rate_audit=self.rate_audit,
            shadow_tracker=self.shadow_tracker,
            prestige_ledger=self.prestige_ledger,
            admin_policy=self.admin_policy,
            ground_items=self.ground_items,
            clan_registry=self.clan_registry,
            sod_ledger=self.sod_ledger,
            force_orb_ledger=self.force_orb_ledger,
            skill_ledger_store=self.skill_ledger_store,
            remote_ip=remote_ip,
            server=self,
        )
        buffer = b""
        write_lock = asyncio.Lock()
        heartbeat_task: asyncio.Task[None] | None = None
        try:
            heartbeat_task = asyncio.create_task(
                self._send_heartbeats(protocol, writer, write_lock)
            )
            greeting = pack_version_packet()
            LOG.debug(
                "send reply size=%d code=0x%08x",
                len(greeting),
                struct.unpack_from("<i", greeting, 4)[0] & 0xFFFFFFFF,
            )
            async with write_lock:
                writer.write(greeting)
                await writer.drain()
            while True:
                data = await reader.read(SOCKET_BUFFER_SIZE)
                if not data:
                    break
                buffer += data
                try:
                    packets, buffer = split_packets(
                        buffer, max_packet_size=self.max_packet_size
                    )
                except ProtocolError as exc:
                    LOG.warning("closing client: %s", exc)
                    break
                close_connection = False
                for packet in packets:
                    LOG.debug("recv packet size=%d", len(packet))
                    try:
                        replies = protocol.handle_packet(packet)
                    except ProtocolError as exc:
                        LOG.warning("closing client: %s", exc)
                        close_connection = True
                        break
                    for reply in replies:
                        code = (
                            struct.unpack_from("<i", reply, 4)[0]
                            if len(reply) >= 8
                            else 0
                        )
                        LOG.debug(
                            "send reply size=%d code=0x%08x",
                            len(reply),
                            code & 0xFFFFFFFF,
                        )
                        async with write_lock:
                            writer.write(self._wire(writer, reply))
                            await writer.drain()
                    serial = protocol.state.object_serial
                    if serial:
                        self._clients[serial] = (writer, write_lock)
                    await self._flush_world()
                if close_connection:
                    break
        except (ConnectionError, asyncio.IncompleteReadError, OSError):
            pass
        finally:
            if heartbeat_task is not None:
                heartbeat_task.cancel()
                try:
                    await heartbeat_task
                except asyncio.CancelledError:
                    pass
            self._connections -= 1
            serial = protocol.state.object_serial
            client = self._clients.get(serial) if serial else None
            if client is not None and client[0] is writer:
                self._clients.pop(serial, None)
                protocol.cleanup_party()
                protocol.cleanup_trade()
                protocol.cleanup_shadow()
                protocol.release_world()
            for key, value in list(self._clients.items()):
                if value[0] is writer:
                    self._clients.pop(key, None)
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass

    @staticmethod
    def _wire(writer, packet: bytes) -> bytes:
        """Wrap the packets the client only accepts encoded."""
        if len(packet) < 8 or (
            struct.unpack_from("<I", packet, 4)[0] not in WRAPPED_CODES
        ):
            return packet
        # ponytail: 16-bit counter; past 65535 wrapped packets the client
        # ignores them until it reconnects.
        writer.pt_wrapped = getattr(writer, "pt_wrapped", 0) + 1
        return wrap_packet(packet, writer.pt_wrapped)

    def send_later(
        self,
        serial: int,
        delay: float,
        make_packet: Callable[[], bytes | None],
    ) -> None:
        """Send make_packet() to one player after delay seconds, unless None."""

        def fire() -> None:
            packet = make_packet()
            if packet is not None and self.world_hub.send_to(serial, packet):
                task = asyncio.ensure_future(self._flush_world())
                self._flushes.add(task)
                task.add_done_callback(self._flushes.discard)

        asyncio.get_running_loop().call_later(delay, fire)

    async def _flush_world(self) -> None:
        pending = self.world_hub.drain()
        for serial, packets in pending.items():
            client = self._clients.get(serial)
            if client is None:
                continue
            writer, lock = client
            async with lock:
                if writer.is_closing():
                    continue
                for packet in packets:
                    writer.write(self._wire(writer, packet))
                await writer.drain()

    def tick_world(self, now: int) -> None:
        npc_world = self.world_hub.npc_world
        players = self.world_hub.player_positions()
        if players:
            npc_world.tick_monsters(now, players)
        npc_world.respawn_due(now)
        self.world_hub.broadcast_auto_players(npc_world.snapshot())

    async def _world_tick_loop(self) -> None:
        while True:
            await asyncio.sleep(self.tick_interval)
            now = (
                int(self.clock())
                if self.clock is not None
                else int(time.time())
            )
            self.tick_world(now)
            await self._flush_world()

    async def start(self) -> asyncio.AbstractServer:
        self._server = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port,
            limit=self.max_packet_size,
        )
        sockets = self._server.sockets or []
        if sockets:
            self.bound_port = sockets[0].getsockname()[1]
            self.port = self.bound_port
        self.started_at = time.time()
        if self.bridge_port is not None:
            bridge = WebSocketBridge(
                "127.0.0.1",
                self.bound_port,
                host="127.0.0.1",
                port=self.bridge_port,
            )
            try:
                await bridge.start()
            except Exception:
                self._server.close()
                await self._server.wait_closed()
                self._server = None
                raise
            self._bridge = bridge
            self.bridge_bound_port = bridge.bound_port
            self.bridge_port = bridge.bound_port
        if self.api_port is not None:
            api = GameApi(
                self,
                host=self.api_host,
                port=self.api_port,
                token=self.api_token,
            )
            try:
                await api.start()
            except Exception:
                if self._bridge is not None:
                    await self._bridge.close()
                    self._bridge = None
                self._server.close()
                await self._server.wait_closed()
                self._server = None
                raise
            self._api = api
            self.api_bound_port = api.bound_port
        if self.tick_interval > 0:
            self._tick_task = asyncio.create_task(self._world_tick_loop())
        LOG.info(
            "listening on %s:%s (WebSocket bridge: %s)",
            self.host,
            self.bound_port,
            self.bridge_bound_port if self._bridge is not None else "off",
        )
        return self._server

    async def serve(self) -> None:
        server = await self.start()
        try:
            await server.serve_forever()
        finally:
            await self.close()

    async def close(self) -> None:
        if self._tick_task is not None:
            self._tick_task.cancel()
            try:
                await self._tick_task
            except asyncio.CancelledError:
                pass
            self._tick_task = None
        if self._api is not None:
            await self._api.close()
            self._api = None
        if self._bridge is not None:
            await self._bridge.close()
            self._bridge = None
        self.api_bound_port = None
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        self._server = None


def storage_for_config(
    config: ServerConfig,
    data_root: str | Path,
    *,
    name_list_dir: str | Path | None = None,
) -> GameStorage:
    return GameStorage(data_root, character_name_list_dir=name_list_dir)


__all__ = ["PristonServer", "storage_for_config"]
