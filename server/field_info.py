"""Leitura dos arquivos de campo do servidor legado.

Formatos já decodificados (os mesmos do SrcServer):

- ``.spp``: ``STG_START_POINT[200]`` = ``{int state; int x; int z}``
  (pontos de nascimento de jogadores).
- ``.spm``: texto CP949 com a lista de monstros do campo:
  ``*최대동시출현수``, ``*출현간격``, ``*출현수``, ``*출연자 "nome" freq`` e
  ``*출연자두목 "chefe" "acompanhante" qtd horas...``.
- ``.spc``: ``smTRNAS_PLAYERINFO[100]`` (registros de 504 bytes) com os NPCs
  fixos do campo: nome, modelo, script, serial, posição, ângulo e estado.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

from .npc_info import decode_inf, tokenize_inf_line

START_POINT_MAX = 200
START_POINT_SIZE = 12
FIXED_NPC_MAX = 100
FIXED_NPC_SIZE = 504
FIXED_NPC_CHAR_INFO_SIZE = 464

MAX_MONSTER_KEY = "최대동시출현수"
INTERVAL_KEY = "출현간격"
SPAWN_COUNT_KEY = "출현수"
RESPAWN_TIME_KEYS = (
    "리스폰시간",
    "리젠시간",
    "RespawnTime",
    "RespawnSeconds",
)
MONSTER_KEY = "출연자"
LEADER_KEY = "출연자두목"


@dataclass(frozen=True)
class StartPoint:
    state: int
    x: int
    z: int


@dataclass(frozen=True)
class FixedNpc:
    name: str
    model_name: str
    script: str
    serial: int
    position: tuple[int, int, int]
    angle: tuple[int, int, int]
    state: int
    char_info: bytes = b""


@dataclass(frozen=True)
class MonsterSpawnEntry:
    name: str
    frequency: int


@dataclass(frozen=True)
class MonsterLeaderEntry:
    name: str
    escort: str
    escort_count: int
    hours: tuple[int, ...]


@dataclass(frozen=True)
class MonsterSpawnConfig:
    limit_max: int = 0
    interval_min: int = 0
    interval_max: int = 0
    spawn_count: int = 0
    respawn_seconds: int = 0
    monsters: tuple[MonsterSpawnEntry, ...] = ()
    leaders: tuple[MonsterLeaderEntry, ...] = ()


def _int(token: str | None, default: int = 0) -> int:
    if token is None:
        return default
    try:
        return int(token)
    except ValueError:
        return default


def parse_start_points(data: bytes) -> tuple[StartPoint, ...]:
    """Decodifica o ``.spp`` e devolve só os pontos ativos (state != 0).

    O servidor legado lê o arquivo em um bloco de 200 registros mas trata
    arquivos menores (ex.: ``village-1`` com 50 registros) como os registros
    presentes seguidos de zeros; por isso só exigimos um registro inteiro.
    """
    if len(data) < START_POINT_SIZE:
        raise ValueError(
            f"start point file too short: {len(data)} < {START_POINT_SIZE}"
        )
    available = min(len(data) // START_POINT_SIZE, START_POINT_MAX)
    points: list[StartPoint] = []
    for index in range(available):
        state, x, z = struct.unpack_from(
            "<3i", data, index * START_POINT_SIZE
        )
        if state:
            points.append(StartPoint(state=state, x=x, z=z))
    return tuple(points)


def load_start_points(path: str | Path) -> tuple[StartPoint, ...]:
    return parse_start_points(Path(path).read_bytes())


def _cstring(data: bytes, offset: int, size: int) -> str:
    raw = data[offset : offset + size].split(b"\x00")[0]
    return raw.decode("cp949", errors="replace").strip()


def parse_fixed_npcs(data: bytes) -> tuple[FixedNpc, ...]:
    """Decodifica o ``.spc`` (NPCs fixos) ignorando registros vazios."""
    minimum = FIXED_NPC_MAX * FIXED_NPC_SIZE
    if len(data) < minimum:
        raise ValueError(f"fixed npc file too short: {len(data)} < {minimum}")
    npcs: list[FixedNpc] = []
    for index in range(FIXED_NPC_MAX):
        record = data[
            index * FIXED_NPC_SIZE : (index + 1) * FIXED_NPC_SIZE
        ]
        code = struct.unpack_from("<i", record, 4)[0]
        if not code:
            continue
        position = struct.unpack_from("<3i", record, 476)
        angle = struct.unpack_from("<3i", record, 488)
        npcs.append(
            FixedNpc(
                name=_cstring(record, 8, 32),
                model_name=_cstring(record, 40, 64),
                script=_cstring(record, 104, 60),
                serial=struct.unpack_from("<I", record, 472)[0],
                position=position,
                angle=angle,
                state=struct.unpack_from("<i", record, 500)[0],
                char_info=record[8 : 8 + FIXED_NPC_CHAR_INFO_SIZE],
            )
        )
    return tuple(npcs)


def load_fixed_npcs(path: str | Path) -> tuple[FixedNpc, ...]:
    return parse_fixed_npcs(Path(path).read_bytes())


def parse_monster_spawn_text(text: str) -> MonsterSpawnConfig:
    """Decodifica o texto do ``.spm``."""
    limit_max = 0
    interval: list[int] = []
    spawn_count = 0
    respawn_seconds = 0
    monsters: list[MonsterSpawnEntry] = []
    leaders: list[MonsterLeaderEntry] = []
    for raw in text.splitlines():
        tokens = tokenize_inf_line(raw)
        if not tokens or not tokens[0].startswith("*"):
            continue
        key = tokens[0][1:]
        values = tokens[1:]
        if key == MAX_MONSTER_KEY:
            limit_max = _int(values[0] if values else None)
        elif key == INTERVAL_KEY:
            interval = [_int(value) for value in values[:2]]
        elif key == SPAWN_COUNT_KEY:
            spawn_count = _int(values[0] if values else None)
        elif key in RESPAWN_TIME_KEYS:
            respawn_seconds = max(
                0, _int(values[0] if values else None)
            )
        elif key == MONSTER_KEY and len(values) >= 2:
            monsters.append(
                MonsterSpawnEntry(
                    name=" ".join(values[:-1]),
                    frequency=_int(values[-1]),
                )
            )
        elif key == LEADER_KEY and len(values) >= 3:
            leaders.append(
                MonsterLeaderEntry(
                    name=values[0],
                    escort=values[1],
                    escort_count=_int(values[2]),
                    hours=tuple(_int(value) for value in values[3:]),
                )
            )
    interval_min = interval[0] if interval else 0
    interval_max = interval[1] if len(interval) > 1 else interval_min
    return MonsterSpawnConfig(
        limit_max=limit_max,
        interval_min=interval_min,
        interval_max=interval_max,
        spawn_count=spawn_count,
        respawn_seconds=respawn_seconds,
        monsters=tuple(monsters),
        leaders=tuple(leaders),
    )


def load_monster_spawn_config(
    path: str | Path, *, encoding: str | None = None
) -> MonsterSpawnConfig:
    return parse_monster_spawn_text(
        decode_inf(Path(path).read_bytes(), encoding)
    )
