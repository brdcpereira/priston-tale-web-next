"""Código de área do cliente -> mapa do campo.

O cliente envia em ``POSITION`` o ``FieldCode`` do campo atual, que é o
índice de ``sField`` em ``field.cpp`` (``FieldCode = cnt``, a ordem das
chamadas ``SetName``). A tabela abaixo é a lista dos mapas ativos nessa
ordem e é validada contra o ``field.cpp`` real nos testes.
"""

from __future__ import annotations

import re
from pathlib import Path

FIELD_NAMES = (
    "fore-3", "fore-2", "fore-1", "village-2", "ruin-4", "ruin-3",
    "ruin-2", "ruin-1", "De-1", "village-1", "De-2", "De-3",
    "De-4", "dun-1", "dun-2", "dun-3", "office", "forever-fall-04",
    "forever-fall-03", "forever-fall-02", "forever-fall-01", "pilai",
    "dun-4", "dun-5", "Tcave", "Mcave", "Dcave", "iron-1", "iron-2",
    "ice_ura", "sod-1", "ice1", "quest_IV", "castle", "Greedy", "ice_2",
    "Boss", "lostisland", "lost_temple", "fall_game", "dun-7", "dun-8",
    "Dun-6a", "dun-9", "o_fore-3", "o_fore-2", "o_fore-1",
    "o_village-2", "o_ruin-4", "o_ruin-3", "o_ruin-2", "o_ruin-1",
    "o_De-1", "o_village-1", "o_De-2", "o_De-3", "o_De-4", "o_dun-1",
    "o_dun-2", "o_dun-3", "o_office", "o_forever-fall-04",
    "o_forever-fall-03", "o_forever-fall-02", "o_forever-fall-01",
    "o_pilai", "o_ice_ura", "o_castle", "o_SeaA", "o_Stemple",
    "o_village-2f", "ancientW", "mine-1", "sod-2", "Slab", "swamp",
    "SeaA", "HeartOfFire", "CrystalNest", "LandofNurwn", "Oblivion",
    "Stemple", "endless_4", "R_Ground", "SpritsIsland", "SpritsIsland2",
    "WindForest", "WindForest2", "SpritsValley", "WindVillage",
    "LLDungeon1", "LLDungeon2", "LLCave1", "LLCave2",
)

FIELD_EXTENSIONS = ("spc", "spm", "spp")

_KNOWN_EXTENSIONS = FIELD_EXTENSIONS + ("ase", "smd", "tga")

_SETNAME = re.compile(r'sField\[cnt\]\.SetName\(\s*"([^"]+)"')


def map_name(value: str | Path) -> str:
    """Nome do mapa a partir de ``mine-1``, ``Mine\\mine-1.ASE.spm`` etc."""
    text = str(value).replace("\\", "/").rstrip("/")
    name = text.rsplit("/", 1)[-1].strip()
    while True:
        base, dot, extension = name.rpartition(".")
        if (
            not dot
            or not base
            or extension.casefold() not in _KNOWN_EXTENSIONS
        ):
            return name
        name = base


def field_area(value: int | str) -> int | None:
    """Índice do campo para um número, nome de mapa ou caminho."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 0 <= value < len(FIELD_NAMES) else None
    text = str(value).strip()
    if text.isdigit():
        return field_area(int(text))
    wanted = map_name(text).casefold()
    for index, name in enumerate(FIELD_NAMES):
        if name.casefold() == wanted:
            return index
    return None


def field_name(area: int) -> str | None:
    """Nome do mapa de um código de área."""
    if 0 <= area < len(FIELD_NAMES):
        return FIELD_NAMES[area]
    return None


def field_files(root: str | Path, area: int) -> dict[str, Path]:
    """Arquivos ``spc``/``spm``/``spp`` do mapa em ``<root>/Field``."""
    name = field_name(area)
    if name is None:
        return {}
    directory = Path(root) / "Field"
    if not directory.is_dir():
        return {}
    prefix = name.casefold() + "."
    found: dict[str, Path] = {}
    for entry in sorted(directory.iterdir()):
        if not entry.is_file():
            continue
        lower = entry.name.casefold()
        if not lower.startswith(prefix):
            continue
        extension = lower.rsplit(".", 1)[-1]
        if extension in FIELD_EXTENSIONS and extension not in found:
            found[extension] = entry
    return found


def read_field_names(path: str | Path) -> tuple[str, ...]:
    """Extrai os mapas ativos do ``field.cpp`` na ordem de ``SetName``."""
    text = Path(path).read_text(encoding="cp949", errors="replace")
    names = []
    for line in text.splitlines():
        if line.strip().startswith("//"):
            continue
        match = _SETNAME.search(line)
        if match:
            names.append(map_name(match.group(1)))
    return tuple(names)
