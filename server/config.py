"""Parser for the legacy ``server.ini`` subset used by the offline server."""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable

from .protocol import TCP_SERVPORT, TRANS_SERVER_MAX, ServerEndpoint

DEFAULT_CLAN_SERVER_NAME = "Clan"


def _tokenize(line: str) -> list[str]:
    lexer = shlex.shlex(line, posix=True)
    lexer.whitespace_split = True
    lexer.commenters = "//"
    try:
        return list(lexer)
    except ValueError:
        return []


def _enum_number(tokens: list[str], default: int) -> int:
    if not tokens:
        return default
    try:
        return int(tokens[0], 10)
    except ValueError:
        return default


@dataclass
class ServerConfig:
    server_mode: str = ""
    event_hardcore: int = 0
    offline_mode: bool = False
    offline_passwords: bool = False
    server_code: int = 0
    server_name: str = ""
    max_users: int = 0
    server_autoplay: bool = False
    server_record_mem: bool = False
    enable_partyitem: bool = False
    gm_cheats: bool = False
    disable_blacklist: bool = False
    enable_christmas: bool = False
    clan_ingame: bool = False
    clan_mark_vice: bool = False
    clan_make_level: int = 40
    clan_make_money: int = 500000
    clan_min_count: int = 6
    clan_remove_days: int = 10
    clan_max_owners: int = 5
    clan_max_vices: int = 5
    clan_max_members: int = 0
    sod_rookie: bool = False
    sod_level: int = 80
    sod_rookie_level: int = 40
    sod_fee_per_level: int = 300
    sod_rookie_fee_per_level: int = 300
    sod_season_day: int = 0
    sod_season_hour: int = 21
    sod_announce: int = 1
    game_servers: list[ServerEndpoint] = field(default_factory=list)
    clan_servers: list[ServerEndpoint] = field(default_factory=list)
    options: dict[str, list[str]] = field(default_factory=dict)
    client_checksums: list[int] = field(default_factory=list)

    def option(self, key: str) -> list[str]:
        normal = key.upper()
        if not normal.startswith("*"):
            normal = "*" + normal
        return self.options.get(normal, [])


def _apply_option(config: ServerConfig, key: str, args: list[str]) -> None:
    normal = key.upper()
    config.options.setdefault(normal, [])

    if normal == "*MODE":
        if args:
            config.server_mode = args[0].upper()
    elif normal == "*EVENT_HARDCORE":
        config.event_hardcore = max(
            0, _enum_number(args, 1) if args else 1
        )
    elif normal == "*OFFLINE_MODE":
        config.offline_mode = True
    elif normal == "*OFFLINE_PASSWORDS":
        config.offline_passwords = True
    elif normal == "*SERVER_CODE":
        config.server_code = _enum_number(args, config.server_code)
    elif normal == "*SERVER_NAME":
        if args:
            config.server_name = args[0]
    elif normal == "*MAX_USERS":
        config.max_users = _enum_number(args, config.max_users)
    elif normal == "*SERVER_AUTOPLAY":
        config.server_autoplay = True
    elif normal == "*SERVER_RECORD_MEM":
        config.server_record_mem = True
    elif normal == "*ENABLE_PARTYITEM":
        config.enable_partyitem = True
    elif normal == "*GM_CHEATS":
        config.gm_cheats = True
    elif normal == "*DISABLE_BLACKLIST":
        config.disable_blacklist = True
    elif normal == "*ENABLE_CHRISTMAS":
        config.enable_christmas = (
            _enum_number(args, 1) != 0 if args else True
        )
    elif normal == "*CLAN_INGAME":
        config.clan_ingame = True
    elif normal == "*CLAN_MARK_VICE":
        config.clan_mark_vice = True
    elif normal == "*CLAN_MAKE_LEVEL":
        config.clan_make_level = max(
            1, _enum_number(args, config.clan_make_level)
        )
    elif normal == "*CLAN_MAKE_MONEY":
        config.clan_make_money = max(
            0, _enum_number(args, config.clan_make_money)
        )
    elif normal == "*CLAN_MIN_COUNT":
        config.clan_min_count = max(
            0, _enum_number(args, config.clan_min_count)
        )
    elif normal == "*CLAN_REMOVE_DAYS":
        config.clan_remove_days = max(
            1, _enum_number(args, config.clan_remove_days)
        )
    elif normal == "*CLAN_MAX_OWNERS":
        config.clan_max_owners = max(
            1, _enum_number(args, config.clan_max_owners)
        )
    elif normal == "*CLAN_MAX_VICES":
        config.clan_max_vices = max(
            0, _enum_number(args, config.clan_max_vices)
        )
    elif normal == "*CLAN_MAX_MEMBERS":
        config.clan_max_members = max(
            0, _enum_number(args, config.clan_max_members)
        )
    elif normal == "*SOD_ROOKIE":
        config.sod_rookie = _enum_number(args, 1) != 0 if args else True
    elif normal == "*SOD_LEVEL":
        config.sod_level = max(1, _enum_number(args, config.sod_level))
    elif normal == "*SOD_ROOKIE_LEVEL":
        config.sod_rookie_level = max(
            1, _enum_number(args, config.sod_rookie_level)
        )
    elif normal == "*SOD_FEE_PER_LEVEL":
        config.sod_fee_per_level = max(
            0, _enum_number(args, config.sod_fee_per_level)
        )
    elif normal == "*SOD_ROOKIE_FEE_PER_LEVEL":
        config.sod_rookie_fee_per_level = max(
            0, _enum_number(args, config.sod_rookie_fee_per_level)
        )
    elif normal == "*SOD_SEASON_END":
        if args and args[0].lower() == "off":
            config.sod_season_day = -1
            config.sod_season_hour = 0
        elif len(args) >= 2:
            day = _enum_number([args[0]], config.sod_season_day)
            hour = _enum_number([args[1]], config.sod_season_hour)
            if 0 <= day <= 6 and 0 <= hour <= 23:
                config.sod_season_day = day
                config.sod_season_hour = hour
    elif normal == "*SOD_ANNOUNCE":
        config.sod_announce = max(0, _enum_number(args, config.sod_announce))
    elif normal == "*GAME_SERVER":
        _add_game_server(config, args)
    elif normal == "*CLAN_SERVER":
        _add_clan_server(config, args)


def _add_game_server(config: ServerConfig, args: list[str]) -> None:
    if len(config.game_servers) + len(config.clan_servers) >= TRANS_SERVER_MAX:
        return
    if not args or not args[0]:
        return
    name = args[0]
    ips = (args[1:] + ["", "", ""])[:3]
    config.game_servers.append(
        ServerEndpoint(
            name=name,
            ip1=ips[0],
            ip2=ips[1],
            ip3=ips[2],
            port1=TCP_SERVPORT if ips[0] else 0,
            port2=TCP_SERVPORT if ips[1] else 0,
            port3=TCP_SERVPORT if ips[2] else 0,
        )
    )


def _add_clan_server(config: ServerConfig, args: list[str]) -> None:
    if len(config.game_servers) + len(config.clan_servers) >= TRANS_SERVER_MAX:
        return

    def value(index: int) -> str:
        return args[index] if index < len(args) else ""

    ip1, port1 = value(0), value(1)
    ip2, port2 = value(2), value(3)
    ip3, port3 = value(4), value(5)
    config.clan_servers.append(
        ServerEndpoint(
            name=DEFAULT_CLAN_SERVER_NAME,
            ip1=ip1,
            ip2=ip2,
            ip3=ip3,
            port1=_enum_number([port1], 0),
            port2=_enum_number([port2], 0),
            port3=_enum_number([port3], 0),
        )
    )


def parse_config(text: str) -> ServerConfig:
    config = ServerConfig()
    for raw_line in text.splitlines():
        tokens = _tokenize(raw_line)
        if not tokens:
            continue
        key = tokens[0]
        if not key.startswith("*"):
            continue
        args = tokens[1:]
        config.options.setdefault(key.upper(), []).extend(args)
        _apply_option(config, key, args)

    if (
        config.clan_ingame
        and not config.clan_servers
        and len(config.game_servers) < TRANS_SERVER_MAX
    ):
        config.clan_servers.append(
            ServerEndpoint(
                name=DEFAULT_CLAN_SERVER_NAME,
                ip1="ingame",
                ip2="ingame",
                ip3="ingame",
                port1=80,
                port2=80,
                port3=80,
            )
        )
    return config


def load_config(path: str | Path) -> ServerConfig:
    return parse_config(Path(path).read_text(encoding="utf-8", errors="replace"))


__all__ = [
    "DEFAULT_CLAN_SERVER_NAME",
    "ServerConfig",
    "load_config",
    "parse_config",
]
