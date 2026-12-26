"""Catálogo de NPCs de um campo: posições do ``.spc`` + scripts ``.npc``.

O ``.spc`` guarda onde cada NPC fixo fica; o script aponta para o ``.npc`` com
nome, loja, armazém e nível. Este módulo junta os dois e resolve o caminho do
script sem diferenciar maiúsculas/minúsculas (os arquivos legados misturam
``.npc``/``.NPC`` e pastas com caixa variada).
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from .field_info import FixedNpc, load_fixed_npcs
from .npc_info import load_npc_script
from .world import NpcDefinition


@dataclass(frozen=True)
class PlacedNpc:
    definition: NpcDefinition
    position: tuple[int, int, int]
    angle: tuple[int, int, int] = (0, 0, 0)


def resolve_script(root: str | Path, script: str) -> Path | None:
    """Resolve ``GameServer\\npc\\X.npc`` dentro de ``root`` (case-insensitive)."""
    parts = [
        part
        for part in script.replace("\\", "/").strip().split("/")
        if part
    ]
    if parts and parts[0].lower() == "gameserver":
        parts = parts[1:]
    if not parts or any(part in (".", "..") for part in parts):
        return None
    current = Path(root)
    for part in parts:
        if not current.is_dir():
            return None
        match = None
        for child in current.iterdir():
            if child.name.lower() == part.lower():
                match = child
                break
        if match is None:
            return None
        current = match
    return current if current.is_file() else None


def merge_fixed_npc(
    fixed: FixedNpc, script: NpcDefinition | None
) -> NpcDefinition:
    """Combina a posição do ``.spc`` com os dados do script ``.npc``."""
    if script is None:
        return NpcDefinition(
            name=fixed.name or "NPC",
            model_name=fixed.model_name,
            char_info=fixed.char_info,
        )
    name = (
        script.name
        if script.name != "NPC"
        else (fixed.name or script.name)
    )
    return replace(
        script,
        name=name,
        model_name=script.model_name or fixed.model_name,
        char_info=fixed.char_info,
    )


def placed_definitions(
    npcs: tuple[PlacedNpc, ...] | list[PlacedNpc],
    area: int = 0,
) -> tuple[NpcDefinition, ...]:
    """Converte NPCs posicionados em definições com posição absoluta."""
    return tuple(
        replace(
            npc.definition,
            fixed_position=True,
            spawn_offset=npc.position,
            angle=npc.angle,
            area=area,
            global_scope=False,
        )
        for npc in npcs
    )


def load_field_npcs(
    spc_path: str | Path, game_server_root: str | Path
) -> tuple[PlacedNpc, ...]:
    """Carrega todos os NPCs fixos de um campo com seus scripts."""
    root = Path(game_server_root)
    placed: list[PlacedNpc] = []
    for fixed in load_fixed_npcs(spc_path):
        script = None
        if fixed.script:
            path = resolve_script(root, fixed.script)
            if path is not None:
                try:
                    script = load_npc_script(path)
                except (OSError, ValueError):
                    script = None
        placed.append(
            PlacedNpc(
                definition=merge_fixed_npc(fixed, script),
                position=fixed.position,
                angle=fixed.angle,
            )
        )
    return tuple(placed)
