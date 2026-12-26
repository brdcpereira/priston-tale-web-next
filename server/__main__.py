from __future__ import annotations

import argparse
import asyncio
import logging
import os
import secrets
from collections.abc import Mapping
from pathlib import Path

from .app import PristonServer
from .config import ServerConfig, load_config
from .field_catalog import load_field_npcs, placed_definitions
from .field_map import field_area, field_files, field_name
from .field_monsters import MonsterCatalog, load_field_monsters
from .protocol import TCP_SERVPORT
from .storage import GameStorage
from .world import load_world_catalog

DEFAULT_CONFIG = (
    Path(__file__).resolve().parent.parent / "[project]" / "dist" / "server" / "server.ini"
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m server",
        description="Clean Priston Tale offline/DataServer-compatible server",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
        help=f"server.ini path (default: {DEFAULT_CONFIG})",
    )
    parser.add_argument(
        "--data-root",
        type=Path,
        default=None,
        help="DataServer directory (default: DataServer next to server.ini)",
    )
    parser.add_argument(
        "--name-list",
        type=Path,
        default=None,
        help="CharacterNameList directory (default: ./CharacterNameList)",
    )
    parser.add_argument(
        "--world",
        type=Path,
        default=None,
        help=(
            "world catalog JSON with npcs/monsters and spawn offsets "
            "(default: DataServer/world.json if it exists)"
        ),
    )
    parser.add_argument(
        "--field",
        type=Path,
        default=None,
        help=(
            "fixed-NPC field (.spc) to spawn at absolute positions; "
            "combines with --world"
        ),
    )
    parser.add_argument(
        "--area",
        default=None,
        help=(
            "field area code or map name (field.cpp): loads "
            "GameServer/Field/<map>.spc NPCs and <map>.spm spawns"
        ),
    )
    parser.add_argument(
        "--game-server",
        type=Path,
        default=None,
        help=(
            "GameServer root used to resolve .npc scripts "
            "(default: the field's parent directory)"
        ),
    )
    parser.add_argument(
        "--spawn-field",
        type=Path,
        default=None,
        help=(
            "monster spawn field (.spm) to add to the world; monster stats "
            "come from the GameServer Monster/*.inf"
        ),
    )
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=TCP_SERVPORT)
    parser.add_argument(
        "--ws-port",
        type=int,
        default=None,
        help="WebSocket bridge port (default: game port + 10)",
    )
    parser.add_argument(
        "--no-ws-bridge",
        action="store_true",
        help="disable the built-in WebSocket bridge",
    )
    parser.add_argument(
        "--api-host",
        default="127.0.0.1",
        help="host for the local HTTP JSON API (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--api-port",
        type=int,
        default=None,
        help=(
            "enable the local HTTP JSON API on this port (0 = ephemeral; "
            "default: disabled)"
        ),
    )
    parser.add_argument(
        "--api-token",
        default=None,
        help=(
            "bearer token for the HTTP API (default: PT_API_TOKEN or "
            "DataServer/api_token)"
        ),
    )
    parser.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
    )
    return parser


def resolve_api_token(
    data_root: Path,
    explicit: str | None = None,
    env: Mapping[str, str] | None = None,
) -> str:
    if explicit:
        return explicit
    env = os.environ if env is None else env
    env_token = (env.get("PT_API_TOKEN") or "").strip()
    if env_token:
        return env_token
    path = data_root / "api_token"
    try:
        existing = path.read_text(encoding="ascii").strip()
    except OSError:
        existing = ""
    if existing:
        return existing
    token = secrets.token_urlsafe(32)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(token + "\n", encoding="ascii")
        os.chmod(path, 0o600)
    except OSError as error:
        logging.getLogger("priston.server").warning(
            "could not persist API token %s: %s", path, error
        )
    return token


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    if args.config.is_file():
        config = load_config(args.config)
    else:
        logging.getLogger("priston.server").warning(
            "config %s not found, using defaults", args.config
        )
        config = ServerConfig()
    data_root = args.data_root
    if data_root is None:
        data_root = args.config.resolve().parent / "DataServer"
    name_list = args.name_list
    if name_list is None:
        name_list = Path.cwd() / "CharacterNameList"
    world_path = args.world
    if world_path is None:
        candidate = data_root / "world.json"
        world_path = candidate if candidate.is_file() else None
    world_catalog = None
    world_spawner = None
    if world_path is not None:
        try:
            world_catalog = load_world_catalog(world_path)
        except (OSError, ValueError) as error:
            logging.getLogger("priston.server").error(
                "invalid world catalog %s: %s", world_path, error
            )
            return 2
        logging.getLogger("priston.server").info(
            "world catalog %s loaded (%d entities)",
            world_path,
            len(world_catalog),
        )
    if args.area is not None:
        area = field_area(args.area)
        if area is None:
            logging.getLogger("priston.server").error(
                "unknown field area %s", args.area
            )
            return 2
        root = args.game_server
        if root is None and args.field is not None:
            root = args.field.resolve().parent.parent
        if root is None:
            logging.getLogger("priston.server").error(
                "--area needs --game-server (or --field)"
            )
            return 2
        files = field_files(root, area)
        if not files:
            logging.getLogger("priston.server").error(
                "area %d (%s): no field files in %s",
                area,
                field_name(area),
                root / "Field",
            )
            return 2
        if args.field is None and "spc" in files:
            args.field = files["spc"]
        if args.spawn_field is None and "spm" in files:
            args.spawn_field = files["spm"]
        logging.getLogger("priston.server").info(
            "area %d (%s): field=%s spawn=%s",
            area,
            field_name(area),
            args.field or "-",
            args.spawn_field or "-",
        )
    if args.field is not None:
        game_server = (
            args.game_server
            if args.game_server is not None
            else args.field.resolve().parent.parent
        )
        try:
            placed = load_field_npcs(args.field, game_server)
        except (OSError, ValueError) as error:
            logging.getLogger("priston.server").error(
                "invalid field %s: %s", args.field, error
            )
            return 2
        area = field_area(args.field.name)
        world_catalog = tuple(world_catalog or ()) + placed_definitions(
            placed,
            area=0 if area is None else area,
        )
        logging.getLogger("priston.server").info(
            "field %s loaded (%d npcs, area %s)",
            args.field,
            len(placed),
            field_name(area) if area is not None else "-",
        )
    if args.spawn_field is not None:
        game_server = (
            args.game_server
            if args.game_server is not None
            else args.spawn_field.resolve().parent.parent
        )
        try:
            catalog = MonsterCatalog.from_directory(
                game_server / "Monster"
            )
            plan = load_field_monsters(args.spawn_field, catalog)
        except (OSError, ValueError) as error:
            logging.getLogger("priston.server").error(
                "invalid spawn field %s: %s", args.spawn_field, error
            )
            return 2
        world_spawner = plan.to_spawner()
        logging.getLogger("priston.server").info(
            "spawn field %s loaded (%d kinds, limit %d, interval %d-%d, "
            "batch %d, missing: %s)",
            args.spawn_field,
            len(plan.monsters),
            plan.spawn.limit_max,
            plan.spawn.interval_min,
            plan.spawn.interval_max,
            plan.spawn.spawn_count,
            ", ".join(plan.missing) or "none",
        )
    storage = GameStorage(
        data_root,
        character_name_list_dir=name_list if name_list.exists() else None,
    )
    if args.no_ws_bridge:
        bridge_port = None
    elif args.ws_port is not None:
        bridge_port = args.ws_port
    else:
        bridge_port = args.port + 10 if args.port else 0
    server_kwargs: dict[str, object] = {}
    if args.api_port is not None:
        if not 0 <= args.api_port <= 65535:
            logging.getLogger("priston.server").error(
                "--api-port must be 0..65535"
            )
            return 2
        api_token = resolve_api_token(
            data_root, args.api_token, os.environ
        )
        server_kwargs.update(
            api_host=args.api_host,
            api_port=args.api_port,
            api_token=api_token,
        )
    server = PristonServer(
        config,
        storage,
        host=args.host,
        port=args.port,
        bridge_port=bridge_port,
        world_catalog=world_catalog,
        world_spawner=world_spawner,
        **server_kwargs,
    )
    try:
        asyncio.run(server.serve())
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
